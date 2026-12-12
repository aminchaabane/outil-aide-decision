# -*- coding: utf-8 -*-
"""BUILD › Changements de design : adapter le design du projet à la disponibilité des modules.

1. Disponibilité des modules : pour chaque module du catalogue (feuille prod_capacity), la quantité requise
   (req_modules), le stock initial, la capacité de production, une durée de production estimée et les
   matières consommées ; l'utilisateur déclare si le module est disponible et en quelle quantité maximale.
2. Règles de changement de design : substituer une part d'un module par un ou deux autres (ex. Bedroom_std →
   Bedroom_fam, ou un module volumétrique → panneaux de mur + plancher), ou modifier une quantité ; par site
   et par activité ; avec un facteur sur la durée de montage de l'activité touchée.
3. Impact : quantités avant / après, matières requises contre disponibles, contrôles (véhicules, stockage).
4. Création d'une variante : nouveau fichier Excel (l'original n'est jamais modifié) contenant req_modules
   et assembly_params modifiés, et une feuille « design_changes » qui trace les règles appliquées.
   Les modèles de Yassine lisent les feuilles par leur nom : la feuille supplémentaire est ignorée par eux.

Hypothèses (à valider) : prod_capacity est lue comme un nombre d'unités par période ; les ratios de
conversion (ex. 1 module volumétrique = 4 panneaux de mur + 1 panneau de plancher) et le facteur de durée
de montage sont saisis par l'utilisateur, le fichier d'entrée ne les définit pas ; la disponibilité d'un
module est déclarée par l'utilisateur, ou lue dans la feuille facultative module_availability du fichier
d'entrée (module, available, max_quantity, available_from, available_to).
Les règles sont enregistrées dans donnees/design/<modèle>.json et suivent le modèle dans la bibliothèque.
"""
import json
import math
import os
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st

from i18n import tr, langue

TOUS = "*"
TYPES = ["Substituer", "Modifier la quantité"]
COLS = ["actif", "type", "site", "activite", "module", "part", "cible1", "ratio1", "cible2", "ratio2",
        "facteur_montage", "motif"]
CAT_FR = {"volume": "volumétrique", "cellule": "cellule (salle de bain)", "mur": "panneau de mur",
          "plancher": "panneau de plancher", "toit": "toit"}


def _categorie(m):
    from bim import _categorie as c
    return c(m)


def _ch(d_donnees, nom):
    return os.path.join(d_donnees, "design", os.path.splitext(nom)[0] + ".json")


def lire_config(d_donnees, nom):
    try:
        with open(_ch(d_donnees, nom), encoding="utf-8") as fo:
            return json.load(fo)
    except Exception:  # noqa: BLE001
        return {}


def ecrire_config(d_donnees, nom, cfg):
    ch = _ch(d_donnees, nom)
    os.makedirs(os.path.dirname(ch), exist_ok=True)
    with open(ch, "w", encoding="utf-8") as fo:
        json.dump(cfg, fo, ensure_ascii=False, indent=1)


# --------------------------------------------------------------------------------------------
# Calculs (sans Streamlit)
# --------------------------------------------------------------------------------------------
def catalogue(f):
    mods = []
    for s in ("prod_capacity", "initial_stock", "module_times"):
        if s in f and "module" in f[s]:
            mods += [str(m) for m in f[s]["module"].dropna()]
    if "req_modules" in f:
        mods += [str(m) for m in f["req_modules"]["module"].dropna()]
    return list(dict.fromkeys(mods))


def _par_module(f, feuille, col, agg="sum"):
    if feuille not in f or col not in f[feuille]:
        return {}
    d = f[feuille].copy()
    d["module"] = d["module"].astype(str)
    return pd.to_numeric(d[col], errors="coerce").groupby(d["module"]).agg(agg).to_dict()


def matieres_unitaires(f):
    """{module: {matière: quantité par unité}} (somme sur les opérations)."""
    if "nonrenewable_resource_usage" not in f:
        return {}
    d = f["nonrenewable_resource_usage"].copy()
    d["module"] = d["module"].astype(str)
    d["usage"] = pd.to_numeric(d["usage"], errors="coerce").fillna(0)
    out = {}
    for (m, r), v in d.groupby(["module", "resource"])["usage"].sum().items():
        out.setdefault(m, {})[str(r)] = float(v)
    return out


def requis(f):
    if "req_modules" not in f:
        return {}
    d = f["req_modules"].copy()
    d["module"] = d["module"].astype(str)
    return pd.to_numeric(d["quantity"], errors="coerce").fillna(0).groupby(d["module"]).sum().to_dict()


FEUILLE_DISPO = "module_availability"
COLS_DISPO = ["module", "available", "max_quantity", "available_from", "available_to"]


def _opt(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def dispo_fichier(f):
    """Disponibilité déclarée dans la feuille module_availability du fichier d'entrée (ou {})."""
    if FEUILLE_DISPO not in f:
        return {}
    out = {}
    for _, r in f[FEUILLE_DISPO].iterrows():
        if pd.isna(r.get("module")):
            continue
        av = r.get("available", 1)
        out[str(r["module"])] = {"disponible": not (str(av).strip().lower() in ("0", "0.0", "false", "non", "no")),
                                 "max": _opt(r.get("max_quantity")), "de": _opt(r.get("available_from")),
                                 "a": _opt(r.get("available_to"))}
    return out


def feuille_dispo(dispo):
    """dict de disponibilité -> feuille module_availability."""
    return pd.DataFrame([{"module": m, "available": int(bool(d.get("disponible", True))),
                          "max_quantity": d.get("max"), "available_from": d.get("de"), "available_to": d.get("a")}
                         for m, d in dispo.items()], columns=COLS_DISPO)


def disponibilite(f, dispo, horizon):
    """Tableau de diagnostic par module. dispo = {module: {"disponible": bool, "max": float|None}}."""
    req, stk = requis(f), _par_module(f, "initial_stock", "stock")
    cap, cyc = _par_module(f, "prod_capacity", "capacity"), _par_module(f, "operation_time", "time")
    mat = matieres_unitaires(f)
    veh = f["vehicle_module_mapping"]["module"].astype(str).value_counts().to_dict() \
        if "vehicle_module_mapping" in f else {}
    lignes = []
    for m in catalogue(f):
        r, s, c = float(req.get(m, 0)), float(stk.get(m, 0) or 0), cap.get(m)
        d = dispo.get(m, {})
        ok = bool(d.get("disponible", True))
        mx = d.get("max")
        mx = None if mx is None or (isinstance(mx, float) and math.isnan(mx)) else float(mx)
        de, a = d.get("de"), d.get("a")
        de = None if de is None or (isinstance(de, float) and math.isnan(de)) else float(de)
        a = None if a is None or (isinstance(a, float) and math.isnan(a)) else float(a)
        fenetre = max(0.0, min(float(horizon), a if a is not None else float(horizon)) - (de or 1.0) + 1.0)
        a_prod = max(0.0, r - s)
        per = (a_prod / c) if c and c > 0 else (float("inf") if a_prod > 0 else 0.0)
        per_eff = per + ((de or 1.0) - 1.0)  # fin de production estimée si l'usine ne peut commencer qu'à « de »
        limite = mx if mx is not None else float("inf")
        if c and c > 0:
            limite = min(limite, s + c * fenetre)
        if not ok:
            limite = 0.0
        if r > 0 and (not ok or (mx is not None and r > mx)):
            etat = "⛔"
        elif r > 0 and (per_eff > horizon or (a is not None and per_eff > a)):
            etat = "⚠️"
        else:
            etat = "✅"
        lignes.append({"module": m, "categorie": _categorie(m), "requis": r, "stock": s,
                       "capacite": c if c is not None else np.nan, "cycle": cyc.get(m, np.nan),
                       "periodes": per, "disponible": ok, "max": mx if mx is not None else np.nan,
                       "de": de if de is not None else np.nan, "a": a if a is not None else np.nan,
                       "limite": limite, "excedent": max(0.0, r - limite) if r > 0 else 0.0,
                       "acier_u": mat.get(m, {}).get("acier", 0.0), "beton_u": mat.get(m, {}).get("beton", 0.0),
                       "vehicules": int(veh.get(m, 0)), "etat": etat})
    return pd.DataFrame(lignes)


def _num(v, defaut):
    try:
        v = float(v)
        return defaut if math.isnan(v) else v
    except (TypeError, ValueError):
        return defaut


def _txt(v):
    return "" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v).strip()


def appliquer(f, regles):
    """Applique les règles actives dans l'ordre. Retourne (feuilles modifiées, journal, avertissements)."""
    f2 = {k: v.copy() for k, v in f.items()}
    rq = f2["req_modules"].copy()
    rq["module"], rq["site"], rq["activity"] = rq["module"].astype(str), rq["site"].astype(str), \
        rq["activity"].astype(str)
    rq["quantity"] = pd.to_numeric(rq["quantity"], errors="coerce").fillna(0)
    ap = f2.get("assembly_params")
    cat = set(catalogue(f))
    journal, avert, touchees = [], [], {}
    for i, r in enumerate(regles, 1):
        if not r.get("actif", True):
            continue
        typ, m = _txt(r.get("type")) or TYPES[0], _txt(r.get("module"))
        site, act = _txt(r.get("site")) or TOUS, _txt(r.get("activite")) or TOUS
        part = min(1.0, max(0.0, _num(r.get("part"), 100.0) / 100.0))
        cibles = [(_txt(r.get("cible1")), _num(r.get("ratio1"), 1.0)), (_txt(r.get("cible2")), _num(r.get("ratio2"), 1.0))]
        cibles = [(c, q) for c, q in cibles if c]
        fm = _num(r.get("facteur_montage"), 1.0)
        if not m:
            continue
        if typ == TYPES[0] and not cibles:
            avert.append(("⛔", tr("Règle {i} : aucun module cible.", i=i)))
            continue
        for c, _ in cibles:
            if c not in cat:
                avert.append(("⛔", tr("Règle {i} : le module cible {c} n'est pas dans le catalogue du fichier "
                                       "(prod_capacity, operation_time…).", i=i, c=c)))
        cibles = [(c, q) for c, q in cibles if c in cat]
        sel = rq["module"].eq(m)
        if site != TOUS:
            sel &= rq["site"].eq(site)
        if act != TOUS:
            sel &= rq["activity"].eq(act)
        if not sel.any():
            avert.append(("⚠️", tr("Règle {i} : aucune ligne de req_modules ne correspond ({m}, {s}, {a}).",
                                   i=i, m=m, s=tr("(tous)") if site == TOUS else site,
                                   a=tr("(toutes)") if act == TOUS else act)))
            continue
        nouv, n_dep, n_aj = [], 0, {}
        idxs = list(rq.index[sel])
        qs = np.array([float(rq.at[k, "quantity"]) for k in idxs])
        total = int(round(qs.sum() * part))
        brut = qs * part
        deps = np.floor(brut).astype(int)
        for k in np.argsort(-(brut - deps))[:max(0, total - int(deps.sum()))]:
            deps[k] += 1
        for idx, q, dep in zip(idxs, qs, deps):
            dep = int(min(dep, q))
            if dep <= 0:
                continue
            if typ == TYPES[0]:
                rq.at[idx, "quantity"] = q - dep
                for c, ratio in cibles:
                    k = int(round(dep * ratio))
                    if k > 0:
                        nouv.append({"activity": rq.at[idx, "activity"], "site": rq.at[idx, "site"], "module": c,
                                     "quantity": k})
                        n_aj[c] = n_aj.get(c, 0) + k
            else:
                ratio = cibles[0][1] if cibles else _num(r.get("ratio1"), 1.0)
                rq.at[idx, "quantity"] = q - dep + int(round(dep * ratio))
                n_aj[m] = n_aj.get(m, 0) + int(round(dep * ratio)) - dep
            n_dep += dep
            if fm != 1.0:
                touchees[(rq.at[idx, "site"], rq.at[idx, "activity"])] = \
                    max(touchees.get((rq.at[idx, "site"], rq.at[idx, "activity"]), 1.0), fm)
        if nouv:
            rq = pd.concat([rq, pd.DataFrame(nouv)], ignore_index=True)
        ajout = ", ".join(f"{'+' if v >= 0 else ''}{v} {c}" for c, v in n_aj.items()) or "0"
        journal.append({"regle": i, "type": typ, "module": m, "perimetre_site": "(tous)" if site == TOUS else site,
                        "perimetre_activite": "(toutes)" if act == TOUS else act,
                        "part_pct": round(part * 100, 1), "unites_deplacees": n_dep, "ajouts": ajout,
                        "facteur_montage": fm, "motif": _txt(r.get("motif"))})
    rq = rq[rq["quantity"] > 0]
    rq = rq.groupby(["activity", "site", "module"], as_index=False, sort=False)["quantity"].sum()
    rq["quantity"] = rq["quantity"].astype(int)
    cols = [c for c in f["req_modules"].columns if c in rq.columns] + [c for c in rq.columns
                                                                      if c not in f["req_modules"].columns]
    f2["req_modules"] = rq[cols]
    if touchees and ap is not None and "time" in ap:
        ap = ap.copy()
        t = pd.to_numeric(ap["time"], errors="coerce")
        for (s, a), fm in touchees.items():
            k = ap["site"].astype(str).eq(s) & ap["activity"].astype(str).eq(a)
            ap.loc[k, "time"] = np.ceil(t[k] * fm).astype(int)
        f2["assembly_params"] = ap
    # tables par site × module : compléter les lignes manquantes en copiant celles du module source
    for feuille in ("site_module_stock_capacity", "site_module_stock_cost"):
        if feuille not in f2:
            continue
        d = f2[feuille].copy()
        d["site"], d["module"] = d["site"].astype(str), d["module"].astype(str)
        exist = set(zip(d["site"], d["module"]))
        ajout = []
        for _, x in f2["req_modules"][["site", "module"]].drop_duplicates().iterrows():
            if (x["site"], x["module"]) not in exist:
                src = d[d["site"].eq(x["site"])]
                if len(src):
                    ligne = src.iloc[0].to_dict()
                    ligne["module"] = x["module"]
                    ajout.append(ligne)
                    avert.append(("⚠️", tr("{fe} : ligne ({s}, {m}) ajoutée par copie — à vérifier.",
                                           fe=feuille, s=x["site"], m=x["module"])))
        if ajout:
            f2[feuille] = pd.concat([d, pd.DataFrame(ajout)], ignore_index=True)
    if "vehicle_module_mapping" in f2:
        vm = set(f2["vehicle_module_mapping"]["module"].astype(str))
        for m in sorted(set(f2["req_modules"]["module"])):
            if m not in vm:
                avert.append(("⛔", tr("Aucun véhicule ne peut transporter {m} (vehicle_module_mapping).", m=m)))
    return f2, journal, avert


def proposer(diag, horizon):
    """Propose des substitutions pour les modules ⛔ / ⚠️ vers un module de même famille ou catégorie."""
    d = diag.set_index("module")
    marge = {m: max(0.0, d.at[m, "limite"] - d.at[m, "requis"]) for m in d.index}
    regles = []
    for m in d.index:
        exc = d.at[m, "excedent"]
        if d.at[m, "etat"] == "✅" or exc <= 0:
            continue
        fam = m.split("_")[0].lower()
        # même famille (préfixe du nom : Bedroom_std → Bedroom_fam) ; pour une cellule ou un panneau, même catégorie
        cand = [c for c in d.index if c != m and d.at[c, "etat"] != "⛔" and d.at[c, "disponible"]
                and d.at[c, "categorie"] == d.at[m, "categorie"]
                and (c.split("_")[0].lower() == fam or d.at[m, "categorie"] != "volume")]
        cand.sort(key=lambda c: -marge[c])
        if cand and marge[cand[0]] > 0:
            c = cand[0]
            n = min(exc, marge[c])
            marge[c] -= n
            regles.append({"actif": True, "type": TYPES[0], "site": TOUS, "activite": TOUS, "module": m,
                           "part": round(100.0 * n / d.at[m, "requis"], 2), "cible1": c, "ratio1": 1.0,
                           "cible2": None, "ratio2": np.nan, "facteur_montage": 1.0,
                           "motif": tr("Proposition : {m} insuffisant ({e:.0f} u.), {c} de même famille/catégorie.",
                                       m=m, e=exc, c=c)})
        elif d.at[m, "categorie"] == "volume":
            mur = [c for c in d.index if d.at[c, "categorie"] == "mur" and d.at[c, "disponible"]]
            pl = [c for c in d.index if d.at[c, "categorie"] == "plancher" and d.at[c, "disponible"]]
            if mur:
                regles.append({"actif": True, "type": TYPES[0], "site": TOUS, "activite": TOUS, "module": m,
                               "part": round(100.0 * exc / d.at[m, "requis"], 2), "cible1": mur[0], "ratio1": 4.0,
                               "cible2": pl[0] if pl else None, "ratio2": 1.0 if pl else np.nan,
                               "facteur_montage": 1.5,
                               "motif": tr("Proposition : passer {m} en panneaux (ratios et facteur de montage = "
                                           "HYPOTHÈSES à ajuster).", m=m)})
    return regles


# --------------------------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------------------------
def _vers_affichage(df):
    df = df.copy()
    df["type"] = df["type"].map(lambda t: tr(t) if t in TYPES else t)
    df["site"] = df["site"].map(lambda s: tr("(tous)") if _txt(s) in ("", TOUS) else s)
    df["activite"] = df["activite"].map(lambda s: tr("(toutes)") if _txt(s) in ("", TOUS) else s)
    return df


def _vers_interne(df):
    df = df.copy()
    inv = {tr(t): t for t in TYPES}
    inv.update({t: t for t in TYPES})
    df["type"] = df["type"].map(lambda t: inv.get(_txt(t), TYPES[0]))
    df["site"] = df["site"].map(lambda s: TOUS if _txt(s) in ("", tr("(tous)"), "(tous)", "(all)") else _txt(s))
    df["activite"] = df["activite"].map(
        lambda s: TOUS if _txt(s) in ("", tr("(toutes)"), "(toutes)", "(all)") else _txt(s))
    df["actif"] = df["actif"].fillna(True).astype(bool)
    return df


def _regles_df(liste):
    df = pd.DataFrame(liste, columns=COLS)
    if df.empty:
        df = pd.DataFrame({c: pd.Series(dtype=t) for c, t in zip(
            COLS, ["bool", "object", "object", "object", "object", "float", "object", "float", "object", "float",
                   "float", "object"])})
    for c in ("part", "ratio1", "ratio2", "facteur_montage"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    for c in ("type", "site", "activite", "module", "cible1", "cible2", "motif"):
        df[c] = df[c].astype(object).where(df[c].notna(), None)
    df["actif"] = df["actif"].fillna(True).astype(bool)
    return df[COLS]


def _json_regles(df):
    out = []
    for r in df.to_dict("records"):
        if not _txt(r.get("module")):
            continue
        out.append({k: (None if (isinstance(v, float) and math.isnan(v)) or v == "" else
                        (bool(v) if k == "actif" else v)) for k, v in r.items()})
    return out


def page_build_design(ctx):
    nom, f, D, PLEIN = ctx["instance"], ctx["feuilles"], ctx["D_DONNEES"], ctx["PLEIN"]
    entete = ctx["entete_table"]
    st.header(tr("Changements de design"))
    st.caption(tr("Adapter le design du projet à la disponibilité des modules : déclarez ce qui est disponible, "
                  "définissez des substitutions (autre type de module, passage du volumétrique aux panneaux, "
                  "quantités), vérifiez l'impact, puis créez une variante du fichier d'entrée à lancer et "
                  "comparer. Le fichier d'origine n'est jamais modifié."))
    if not f or "req_modules" not in f:
        st.info(tr("Ouvrez un modèle qui contient la feuille req_modules."))
        return
    if st.session_state.get("modifie"):
        st.warning(tr("Des modifications non enregistrées des tables d'entrée sont prises en compte ici."))

    lang = langue()
    cfg_key = "_dz_cfg_" + nom
    if cfg_key not in st.session_state:
        st.session_state[cfg_key] = lire_config(D, nom)
        st.session_state["dz_ver"] = st.session_state.get("dz_ver", 0) + 1
    cfg = st.session_state[cfg_key]
    ver = st.session_state.get("dz_ver", 0)
    mods = catalogue(f)
    sites = sorted(f["req_modules"]["site"].dropna().astype(str).unique())
    acts = sorted(f["req_modules"]["activity"].dropna().astype(str).unique(),
                  key=lambda a: (len(a), a))

    # ---------------------------------------------------------------- 1. disponibilité
    entete("module_availability", tr("1. Disponibilité des modules"),
           tr("Requis = somme de req_modules ; production estimée = (requis − stock initial) ÷ capacité de "
              "production. HYPOTHÈSE : prod_capacity est lue en unités par période. Cochez « Disponible » et "
              "saisissez une quantité maximale si un fournisseur ou l'usine ne peut livrer qu'une partie."))
    horizon = st.number_input(tr("Horizon de production visé (périodes)"), 1, 10000,
                              int(cfg.get("horizon", 30)), key=f"dz_h_{ver}")
    dispo = cfg.get("dispo", {})
    dfic = dispo_fichier(f)
    if dfic:
        dispo = {**dispo, **dfic}
        st.caption("📄 " + tr("Disponibilités lues dans la feuille module_availability du fichier d'entrée (elles "
                             "remplacent les valeurs saisies ici auparavant)."))
    diag = disponibilite(f, dispo, horizon)
    base = pd.DataFrame({
        "module": diag["module"],
        "categorie": diag["categorie"].map(lambda c: tr(CAT_FR.get(c, c))),
        "requis": diag["requis"], "stock": diag["stock"], "capacite": diag["capacite"],
        "periodes": diag["periodes"].replace(np.inf, np.nan).round(1),
        "disponible": diag["disponible"].astype(bool), "max": pd.to_numeric(diag["max"], errors="coerce").astype(float),
        "de": pd.to_numeric(diag["de"], errors="coerce").astype(float),
        "a": pd.to_numeric(diag["a"], errors="coerce").astype(float)})
    ed = st.data_editor(
        base, key=f"dz_dispo_{ver}_{lang}", hide_index=True, disabled=["module", "categorie", "requis", "stock",
                                                                        "capacite", "periodes"],
        column_config={
            "module": st.column_config.TextColumn(tr("Module")),
            "categorie": st.column_config.TextColumn(tr("Catégorie")),
            "requis": st.column_config.NumberColumn(tr("Requis"), format="%d"),
            "stock": st.column_config.NumberColumn(tr("Stock initial"), format="%d"),
            "capacite": st.column_config.NumberColumn(tr("Capacité / période"), format="%g"),
            "periodes": st.column_config.NumberColumn(tr("Périodes de production estimées"), format="%.1f"),
            "disponible": st.column_config.CheckboxColumn(tr("Disponible")),
            "max": st.column_config.NumberColumn(tr("Quantité disponible (max)"), min_value=0, step=1,
                                                 help=tr("Vide = pas de limite déclarée")),
            "de": st.column_config.NumberColumn(tr("Disponible à partir de (période)"), min_value=1, step=1,
                                                help=tr("Première période où l'usine ou le fournisseur peut fournir "
                                                        "ce module. Vide = dès la période 1.")),
            "a": st.column_config.NumberColumn(tr("Jusqu'à (période)"), min_value=1, step=1,
                                               help=tr("Dernière période de disponibilité. Vide = tout l'horizon."))},
        **PLEIN)
    dispo = {r["module"]: {"disponible": bool(r["disponible"]),
                           "max": None if pd.isna(r["max"]) else float(r["max"]),
                           "de": None if pd.isna(r["de"]) else float(r["de"]),
                           "a": None if pd.isna(r["a"]) else float(r["a"])} for _, r in ed.iterrows()}
    if st.button("📄 " + tr("Écrire ces disponibilités dans le fichier d'entrée (feuille module_availability)"),
                 key=f"dz_ecrire_{ver}",
                 help=tr("La feuille est ajoutée aux tables d'entrée ; enregistrez ensuite l'instance sous un nouveau "
                         "nom (BUILD › « Tables d'entrée »). Le modèle de Y. Hamouda l'ignore : elle sert aux "
                         "changements de design et à la validation.")):
        st.session_state["feuilles"][FEUILLE_DISPO] = feuille_dispo(dispo)
        st.session_state.setdefault("modifie", set()).add(FEUILLE_DISPO)
        st.success(tr("Feuille module_availability ajoutée aux tables d'entrée (non enregistrée)."))
    diag = disponibilite(f, dispo, horizon)
    pb = diag[diag["etat"] != "✅"]
    if len(pb):
        st.markdown(" · ".join(
            f"{r.etat} **{r.module}** : " + (tr("non disponible, {q:.0f} requis", q=r.requis) if not r.disponible
                                             else tr("{q:.0f} requis pour {lim:.0f} possibles", q=r.requis, lim=r.limite)
                                             if r.etat == "⛔" else
                                             tr("{p:.1f} périodes de production > horizon {h}", p=r.periodes, h=horizon))
            for r in pb.itertuples()))
    else:
        st.success(tr("Tous les modules requis sont disponibles dans l'horizon visé."))

    # ---------------------------------------------------------------- 2. règles
    entete("design_rules", tr("2. Règles de changement de design"),
           tr("Une ligne = un changement, appliqué dans l'ordre. « Substituer » remplace « Part % » des unités du "
              "module source par des modules cibles (Ratio = unités cibles par unité remplacée, ex. 4 panneaux de "
              "mur + 1 panneau de plancher pour un module volumétrique). « Modifier la quantité » multiplie la part "
              "choisie par Ratio 1. Le facteur de montage multiplie la durée d'assemblage de l'activité touchée "
              "(assembly_params). Ratios et facteur = HYPOTHÈSES saisies par vous."))
    bkey = "_dz_base_" + nom
    if bkey not in st.session_state:
        st.session_state[bkey] = _regles_df(cfg.get("regles", []))
    b1, b2, b3, _ = st.columns([1.3, 1.5, 1, 1.6])
    if b1.button(tr("✨ Proposer automatiquement"), disabled=pb.empty, **PLEIN,
                 help=tr("Ajoute des substitutions pour les modules ⛔ / ⚠️ vers un module disponible de même "
                         "famille ou catégorie, sinon vers des panneaux.")):
        cur = _vers_interne(st.session_state.get("_dz_cour_" + nom, st.session_state[bkey]))
        prop = proposer(diag, horizon)
        st.session_state[bkey] = _regles_df(_json_regles(cur) + prop)
        st.session_state["dz_ver"] = ver + 1
        if not prop:
            st.session_state["_dz_msg"] = tr("Aucune substitution possible : aucun module disponible n'a de marge.")
        st.rerun()
    if b2.button(tr("➕ Volumétrique → panneaux"), **PLEIN,
                 help=tr("Ajoute un modèle de règle : 1 module volumétrique = 4 panneaux de mur + 1 panneau de "
                         "plancher, montage × 1,5 (HYPOTHÈSES).")):
        cur = _vers_interne(st.session_state.get("_dz_cour_" + nom, st.session_state[bkey]))
        vol = [m for m in mods if _categorie(m) == "volume"]
        mur = [m for m in mods if _categorie(m) == "mur"]
        pl = [m for m in mods if _categorie(m) == "plancher"]
        st.session_state[bkey] = _regles_df(_json_regles(cur) + [{
            "actif": True, "type": TYPES[0], "site": TOUS, "activite": TOUS, "module": vol[0] if vol else None,
            "part": 100.0, "cible1": mur[0] if mur else None, "ratio1": 4.0, "cible2": pl[0] if pl else None,
            "ratio2": 1.0, "facteur_montage": 1.5,
            "motif": tr("Passage en panneaux (ratios et facteur = HYPOTHÈSES)")}])
        st.session_state["dz_ver"] = ver + 1
        st.rerun()
    if b3.button(tr("Tout effacer"), **PLEIN):
        st.session_state[bkey] = _regles_df([])
        st.session_state["dz_ver"] = ver + 1
        st.rerun()
    if "_dz_msg" in st.session_state:
        st.info(st.session_state.pop("_dz_msg"))
    o_sites, o_acts = [tr("(tous)")] + sites, [tr("(toutes)")] + acts
    reg = st.data_editor(
        _vers_affichage(st.session_state[bkey]), key=f"dz_reg_{ver}_{lang}", num_rows="dynamic", hide_index=True,
        column_config={
            "actif": st.column_config.CheckboxColumn(tr("Actif"), default=True),
            "type": st.column_config.SelectboxColumn(tr("Type"), options=[tr(t) for t in TYPES],
                                                     default=tr(TYPES[0]), required=True),
            "site": st.column_config.SelectboxColumn(tr("Site"), options=o_sites, default=o_sites[0]),
            "activite": st.column_config.SelectboxColumn(tr("Activité"), options=o_acts, default=o_acts[0]),
            "module": st.column_config.SelectboxColumn(tr("Module source"), options=mods, required=True),
            "part": st.column_config.NumberColumn(tr("Part %"), min_value=0, max_value=100, default=100.0,
                                                  format="%.2f"),
            "cible1": st.column_config.SelectboxColumn(tr("Cible 1"), options=mods),
            "ratio1": st.column_config.NumberColumn(tr("Ratio 1"), min_value=0.0, default=1.0, format="%.2f"),
            "cible2": st.column_config.SelectboxColumn(tr("Cible 2"), options=mods),
            "ratio2": st.column_config.NumberColumn(tr("Ratio 2"), min_value=0.0, format="%.2f"),
            "facteur_montage": st.column_config.NumberColumn(tr("Facteur montage"), min_value=0.1, default=1.0,
                                                             format="%.2f"),
            "motif": st.column_config.TextColumn(tr("Motif"))},
        **PLEIN)
    st.session_state["_dz_cour_" + nom] = reg
    regles = _json_regles(_vers_interne(reg))
    nouv_cfg = {"horizon": int(horizon), "dispo": dispo, "regles": regles}
    if nouv_cfg != {k: cfg.get(k) for k in nouv_cfg}:
        cfg.update(nouv_cfg)
        ecrire_config(D, nom, cfg)
    st.caption(tr("Règles et disponibilités enregistrées automatiquement dans donnees/design/{s}.json.",
                  s=os.path.splitext(nom)[0]))

    # ---------------------------------------------------------------- 3. impact
    entete("design_impact", tr("3. Impact sur le projet"))
    if not any(r.get("actif", True) for r in regles):
        st.info(tr("Aucune règle active : ajoutez une règle ou utilisez « Proposer automatiquement »."))
        return
    f2, journal, avert = appliquer(f, regles)
    diag2 = disponibilite(f2, dispo, horizon)
    av = diag.set_index("module")
    ap = diag2.set_index("module")
    comp = pd.DataFrame({
        tr("Module"): ap.index,
        tr("Requis avant"): av["requis"].reindex(ap.index).fillna(0).astype(int).values,
        tr("Requis après"): ap["requis"].astype(int).values,
        "Δ": (ap["requis"] - av["requis"].reindex(ap.index).fillna(0)).astype(int).values,
        tr("Max disponible"): [("—" if pd.isna(x) else f"{x:.0f}") for x in ap["max"].values],
        tr("Périodes après"): ap["periodes"].replace(np.inf, np.nan).round(1).values,
        tr("État avant"): av["etat"].reindex(ap.index).values,
        tr("État après"): ap["etat"].values})
    st.dataframe(comp, hide_index=True, **PLEIN)
    mat_u = matieres_unitaires(f)
    dispo_mat = {}
    if "available_nonrenewable" in f:
        a = f["available_nonrenewable"]
        dispo_mat = dict(zip(a["resource"].astype(str), pd.to_numeric(a["availability"], errors="coerce")))
    ress = sorted({r for d in mat_u.values() for r in d} | set(dispo_mat))
    lm = []
    for r in ress:
        b = sum(q * mat_u.get(m, {}).get(r, 0) for m, q in requis(f).items())
        n = sum(q * mat_u.get(m, {}).get(r, 0) for m, q in requis(f2).items())
        dm = dispo_mat.get(r, np.nan)
        lm.append({tr("Matière"): r, tr("Besoin avant"): round(b, 1), tr("Besoin après"): round(n, 1),
                   tr("Disponible"): dm, tr("État"): "✅" if not (n > dm) else "⛔"})
    c2, _ = st.columns([1.4, 1])
    c2.dataframe(pd.DataFrame(lm), hide_index=True, **PLEIN)
    manque = [x[tr("Matière")] for x in lm if x[tr("État")] == "⛔"]
    if manque:
        st.warning(tr("Besoin en {m} supérieur au disponible (available_nonrenewable) : le modèle trouvera un plan "
                      "infaisable, sauf si vous ajoutez des livraisons dans les tables d'entrée de la variante.",
                      m=", ".join(manque)))
    if "assembly_params" in f and not f2["assembly_params"].equals(f["assembly_params"]):
        t0 = pd.to_numeric(f["assembly_params"]["time"], errors="coerce").sum()
        t1 = pd.to_numeric(f2["assembly_params"]["time"], errors="coerce").sum()
        st.caption(tr("Durées de montage (assembly_params, tous modes) : {a:.0f} → {b:.0f} périodes cumulées.",
                      a=t0, b=t1))
    for niv, msg in avert:
        (st.error if niv == "⛔" else st.warning)(f"{niv} {msg}")
    with st.expander(tr("Journal des règles appliquées ({n}) et lignes de req_modules modifiées", n=len(journal))):
        st.dataframe(pd.DataFrame(journal), hide_index=True, **PLEIN)
        k = ["activity", "site", "module"]
        a = f["req_modules"].astype({c: str for c in k}).groupby(k)["quantity"].sum()
        b = f2["req_modules"].groupby(k)["quantity"].sum()
        d = pd.concat([a.rename(tr("avant")), b.rename(tr("après"))], axis=1).fillna(0).astype(int)
        d = d[d.iloc[:, 0] != d.iloc[:, 1]].reset_index()
        st.dataframe(d, hide_index=True, **PLEIN)

    # ---------------------------------------------------------------- 4. variante
    entete("design_variant", tr("4. Créer la variante de design"),
           tr("Écrit un nouveau fichier dans donnees/ avec req_modules et assembly_params modifiés et une feuille "
              "« design_changes » (journal). Les coordonnées et tracés du modèle d'origine sont copiés. La "
              "maquette BIM d'exemple est copiée telle quelle : régénérez-la dans BUILD › Maquettes BIM."))
    stem = os.path.splitext(nom)[0]
    n_def = stem + "_design1"
    k = 1
    while os.path.exists(os.path.join(D, n_def + ".xlsx")):
        k += 1
        n_def = f"{stem}_design{k}"
    v1, v2 = st.columns([1, 2])
    nv = v1.text_input(tr("Nom de la variante"), n_def, key=f"dz_nom_{nom}")
    desc = v2.text_input(tr("Description"), tr("Variante de design de {s} : {n} règle(s)", s=stem, n=len(journal)),
                         key=f"dz_desc_{nom}_{len(journal)}_{lang}")
    nf = nv.strip().replace(".xlsx", "") + ".xlsx"
    bloque = any(n == "⛔" for n, _ in avert)
    if bloque:
        st.error(tr("Corrigez les règles marquées ⛔ avant de créer la variante."))
    w1, w2, _ = st.columns([1, 1, 2])
    feuilles = dict(f2)
    jdf = pd.DataFrame(journal)
    jdf.insert(0, "source", nom)
    jdf.insert(1, "cree", datetime.now().isoformat(timespec="minutes"))
    feuilles["design_changes"] = jdf
    if w1.button(tr("Créer la variante"), type="primary", disabled=bloque or not nv.strip(), **PLEIN):
        ch = os.path.join(D, nf)
        if os.path.exists(ch) or nf == nom:
            st.error(tr("Un modèle porte déjà ce nom : choisissez-en un autre."))
        else:
            import bibliotheque as bib
            with open(ch, "wb") as fo:
                fo.write(ctx["excel_bytes"](feuilles))
            bib.copier_annexes(D, nom, nf)
            ecrire_config(D, nf, {"horizon": int(horizon), "dispo": dispo, "regles": [], "origine": nom})
            meta = bib.lire_meta(D)
            meta[nf] = {"description": desc, "cree": datetime.now().isoformat(timespec="minutes"), "origine": nom}
            bib.ecrire_meta(D, meta)
            st.session_state["_dz_cree"] = nf
            st.rerun()
    w2.download_button(tr("Télécharger (.xlsx)"), ctx["excel_bytes"](feuilles), file_name=nf, disabled=bloque,
                       **PLEIN)
    if st.session_state.get("_dz_cree"):
        cree = st.session_state["_dz_cree"]
        st.success(tr("Variante créée : donnees/{n}. Lancez-la dans EXPLORE puis comparez-la au modèle d'origine "
                      "dans ANALYZE.", n=cree))
        if st.button(tr("Ouvrir la variante"), key="dz_ouvrir"):
            import bibliotheque as bib
            st.session_state.pop("_dz_cree", None)
            bib.ouvrir(cree)
            st.session_state["_page"] = "build_design"
            st.rerun()
