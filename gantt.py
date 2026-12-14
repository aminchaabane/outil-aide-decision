# -*- coding: utf-8 -*-
"""Diagrammes de Gantt interactifs (composant vis-timeline, composants/gantt) pour un plan calculé.

Un onglet par niveau de la chaîne, plus une vue d'ensemble :
  Vue d'ensemble : une ligne par niveau (usine, transport, montage) avec sa durée, dépliable en modules,
                   destinations et sites ; échéances des sites et fin du projet.
  Usine          : lots de production par module.
  Transport      : voyages par véhicule (regroupés par type), retour à vide hachuré, filtre par destination.
  Montage        : activités par site (tous les sites, dépliables) ou d'un site (une ligne par activité),
                   échéance, retard par rapport au plan de base.
Zoom (boutons ou Ctrl + molette), déplacement (glisser), info-bulles, sélection d'une barre pour sa fiche,
plan de base en fantôme pour comparer un plan perturbé.
"""
import hashlib
import json
import os

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from i18n import tr, langue, choix_memo

try:
    _VST = tuple(int(x) for x in st.__version__.split(".")[:2])
except Exception:  # noqa: BLE001
    _VST = (1, 40)
PLEIN = {"width": "stretch"} if _VST >= (1, 50) else {"use_container_width": True}

ICI = os.path.dirname(os.path.abspath(__file__))
_gantt = components.declare_component("gantt", path=os.path.join(ICI, "composants", "gantt"))

CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
C_MODE = {"MO1": "#1757ac", "MO2": "#3d86d8", "MO3": "#8cb9ec"}
C_NIV = {"usine": "#00a37a", "transport": "#f2a600", "montage": "#1757ac"}


def _tri(x):
    return sorted(x, key=lambda s: (len(str(s)), str(s)))


def _f(v):
    return ("%g" % v) if isinstance(v, (int, float)) else str(v)


def _textes():
    return {"tout": tr("Tout afficher"), "ouvrir": tr("Tout déplier"), "fermer": tr("Tout replier"),
            "aide": tr("Glisser pour se déplacer · Ctrl + molette pour zoomer · cliquer une barre pour sa fiche · "
                       "▸ devant une ligne pour la déplier.")}


def gantt(args, key):
    args = dict(args)
    args.setdefault("textes", _textes())
    args["cle"] = hashlib.md5(json.dumps(args, sort_keys=True, default=str).encode()).hexdigest()
    return _gantt(**args, key=key, default=None)


def _df(plan, k):
    return pd.DataFrame((plan or {}).get(k) or [])


def couleurs_modules(*plans):
    mods = set()
    for p in plans:
        for k in ("production", "transport"):
            d = _df(p, k)
            if "Module" in d:
                mods |= set(d["Module"].astype(str))
    return {m: CAT[i % len(CAT)] for i, m in enumerate(sorted(mods))}


# ----------------------------------------------------------------------------
# Construction des éléments
# ----------------------------------------------------------------------------
def _prod_items(P, grp, mcol, cls=""):
    """Lots de production ; les lots identiques (même module, début et fin) sont regroupés en une barre."""
    out = []
    if not P.empty:
        P = (P.groupby(["Module", "Start", "Finish"], as_index=False)
             .agg(Qty=("Qty", "sum"), n=("Qty", "size")))
    for i, r in P.reset_index(drop=True).iterrows():
        out.append({"id": "%sp%d" % (cls, i), "group": grp(r), "start": float(r.Start), "end": float(r.Finish),
                    "content": "" if cls else _f(r.Qty), "couleur": None if cls else mcol.get(str(r.Module)),
                    "classe": cls,
                    "title": ("<b>%s</b><br>%s : %s → %s<br>%s : %s (%s %s)" % (
                        r.Module, tr("Production"), _f(r.Start), _f(r.Finish), tr("quantité"), _f(r.Qty),
                        int(r.n), tr("lot(s)")))
                    + ("<br><i>%s</i>" % tr("plan de base") if cls else "")})
    return out


def _transport_items(T, grp, mcol, retour=True, cls=""):
    out = []
    for i, r in T.reset_index(drop=True).iterrows():
        g = grp(r)
        tip = "<b>%s → %s</b><br>%s × %s<br>%s %s · %s %s · %s %s" % (
            r.Vehicle, r.Site, r.Module, _f(r.Qty), tr("départ"), _f(r.Depart), tr("arrivée"), _f(r.Arrive),
            tr("retour"), _f(r.ReturnAvailable))
        if "TransportCost" in r:
            tip += "<br>%s : %s" % (tr("coût"), _f(round(r.TransportCost, 1)))
        out.append({"id": "%st%d" % (cls, i), "group": g, "start": float(r.Depart), "end": float(r.Arrive),
                    "content": "" if cls else "→ %s" % r.Site, "couleur": None if cls else mcol.get(str(r.Module)),
                    "classe": cls, "title": tip})
        if retour and not cls and r.ReturnAvailable > r.Arrive:
            out.append({"id": "r%d" % i, "group": g, "start": float(r.Arrive), "end": float(r.ReturnAvailable),
                        "classe": "retour", "title": "%s : %s → %s" % (tr("retour à vide"), _f(r.Arrive),
                                                                      _f(r.ReturnAvailable))})
    return out


def _resume(gid, deb, fin, couleur, titre, n=None):
    return {"id": "s_" + gid, "group": gid, "start": float(deb), "end": float(fin), "classe": "resume",
            "couleur": couleur, "title": "<b>%s</b><br>%s → %s (%s %s)%s" % (
                titre, _f(deb), _f(fin), _f(fin - deb), tr("périodes"),
                "" if n is None else "<br>%s : %d" % (tr("éléments"), n))}


def _echeance_item(gid, t, site):
    """Échéance d'un site : trait rouge vertical limité à la ligne du site (élément d'arrière-plan)."""
    return {"id": "e_" + gid, "group": gid, "start": float(t) - 0.6, "end": float(t) + 0.6, "type": "background",
            "classe": "echeance", "couleur": "#e0452b",
            "title": "<b>%s</b> : %s %s" % (site, tr("échéance"), _f(t))}


# ----------------------------------------------------------------------------
# Onglets
# ----------------------------------------------------------------------------
def vue_ensemble(plan, sp, mcol, key, base=None, mode="jumelle"):
    P, T, A = _df(plan, "production"), _df(plan, "transport"), _df(plan, "assembly")
    groupes, items = [], []
    niveaux = [("usine", "🏭 " + tr("Usine"), P, "Start", "Finish"),
               ("transport", "🚚 " + tr("Transport"), T, "Depart", "ReturnAvailable"),
               ("montage", "🏗️ " + tr("Montage sur site"), A, "Start", "Finish")]
    o = 0
    for nid, lab, D, a, b in niveaux:
        if D.empty:
            continue
        o += 1
        enf = []
        if nid == "usine":
            for m in sorted(D["Module"].astype(str).unique()):
                g = "u_" + m
                d = D[D["Module"].astype(str) == m]
                groupes.append({"id": g, "content": m, "ordre": o * 1000 + len(enf), "niveau": 2})
                items.append(_resume(g, d[a].min(), d[b].max(), mcol.get(m), m, len(d)))
                enf.append(g)
        elif nid == "transport":
            for s in _tri(D["Site"].astype(str).unique()):
                g = "t_" + s
                d = D[D["Site"].astype(str) == s]
                groupes.append({"id": g, "content": "→ " + s, "ordre": o * 1000 + len(enf), "niveau": 2})
                items.append(_resume(g, d["Depart"].min(), d["Arrive"].max(), C_NIV["transport"],
                                     tr("Livraisons vers {s}", s=s), len(d)))
                enf.append(g)
        else:
            for s in _tri(D["Site"].astype(str).unique()):
                g = "m_" + s
                d = D[D["Site"].astype(str) == s]
                fin = (plan.get("site_completion") or {}).get(s, d[b].max())
                groupes.append({"id": g, "content": s, "ordre": o * 1000 + len(enf), "niveau": 2})
                it = _resume(g, d[a].min(), fin, C_NIV["montage"], tr("Montage {s}", s=s), len(d))
                if s in sp.index and fin > sp.loc[s, "deadline"]:
                    it["classe"] += " retard"
                    it["title"] += "<br><span style='color:#ff9b8a'>%s</span>" % tr(
                        "retard de {r} pér. sur l'échéance", r=_f(fin - sp.loc[s, "deadline"]))
                items.append(it)
                if s in sp.index:
                    items.append(_echeance_item(g, sp.loc[s, "deadline"], s))
                enf.append(g)
        groupes.append({"id": nid, "content": lab, "classe": "niveau", "ordre": o * 1000 - 1, "enfants": enf,
                        "ouvert": nid == "montage"})
        items.append(_resume(nid, D[a].min(), D[b].max(), C_NIV[nid], lab, len(D)))
    T_ = float(plan.get("raw_time") or 0)
    reperes = [{"t": T_, "label": tr("fin T = {t}", t=_f(T_)), "couleur": "#5f6368"}]
    leg_b = []
    if base is not None and mode != "masque":
        PB, TB, AB = _df(base, "production"), _df(base, "transport"), _df(base, "assembly")
        cur = {g["id"]: g for g in groupes}
        bi, fins = [], {}

        def ajout(gid, D, a, b, fin=None, cle=None, val=None, titre=""):
            if D.empty or gid not in cur:
                return
            d = D if cle is None else D[D[cle].astype(str) == val]
            if d.empty:
                return
            fb = float(d[b].max()) if fin is None else float(fin)
            bi.append(dict(_resume(gid, d[a].min(), fb, "#aab0b8", tr("Plan de base") + " · " + titre, len(d)),
                           id="b_" + gid))
            fs = [it["end"] for it in items if it.get("id") == "s_" + gid]
            if fs:
                fins[gid] = (fb, fs[0])

        ajout("usine", PB, "Start", "Finish", titre=tr("Usine"))
        ajout("transport", TB, "Depart", "ReturnAvailable", titre=tr("Transport"))
        ajout("montage", AB, "Start", "Finish", titre=tr("Montage sur site"))
        for g in list(cur):
            if g.startswith("u_"):
                ajout(g, PB, "Start", "Finish", cle="Module", val=g[2:], titre=g[2:])
            elif g.startswith("t_"):
                ajout(g, TB, "Depart", "Arrive", cle="Site", val=g[2:], titre="→ " + g[2:])
            elif g.startswith("m_"):
                s_ = g[2:]
                ajout(g, AB, "Start", "Finish", fin=(base.get("site_completion") or {}).get(s_), cle="Site", val=s_,
                      titre=s_)
        groupes, items = appliquer_base(groupes, items, bi, fins, mode)
        TB_ = float(base.get("raw_time") or 0)
        if TB_ and abs(TB_ - T_) > 1e-9:
            reperes.append({"t": TB_, "label": tr("plan de base T = {t}", t=_f(TB_)), "couleur": "#8c8c8c"})
        leg_b = legende_base(mode)
        T_ = max(T_, TB_)
    gantt({"titre": tr("Vue d'ensemble du plan"), "groupes": groupes, "items": items, "tmax": T_ or 10,
           "empiler": False, "hauteur": 560,
           "reperes": reperes,
           "legende": [{"couleur": C_NIV["usine"], "texte": tr("Usine")},
                       {"couleur": C_NIV["transport"], "texte": tr("Transport")},
                       {"couleur": C_NIV["montage"], "texte": tr("Montage sur site")},
                       {"couleur": "#e0452b", "texte": tr("échéance d'un site (trait rouge) ; barre soulignée de rouge = site en retard")}]
           + leg_b},
          key=key)


# ----------------------------------------------------------------------------
# Présentation du plan de base dans un plan perturbé
# ----------------------------------------------------------------------------
MODES_BASE = ["jumelle", "fantome", "ecart", "masque"]


def libelle_mode_base(m):
    return tr({"jumelle": "Ligne jumelle sous chaque ligne (base en gris + écart)",
               "fantome": "Fantôme superposé (pointillés)",
               "ecart": "Écarts seulement (bandes de glissement)",
               "masque": "Masqué"}[m])


def _ecart_item(gid, fin_b, fin_s, idx):
    """Bande d'arrière-plan entre la fin du plan de base et la fin du scénario, étiquetée « +12 » / « −5 »."""
    dl = float(fin_s) - float(fin_b)
    if abs(dl) < 1e-9:
        return None
    a, b = sorted([float(fin_b), float(fin_s)])
    lab = ("+%g" % dl) if dl > 0 else ("−%g" % abs(dl))
    return {"id": "ec%s_%s" % (idx, gid), "group": gid, "start": a, "end": max(b, a + 0.3),
            "classe": "ecart_plus" if dl > 0 else "ecart_moins", "content": lab,
            "title": "%s : %s → %s (%s %s)" % (tr("fin plan de base → scénario"), _f(fin_b), _f(fin_s), lab,
                                               tr("périodes"))}


def appliquer_base(groupes, items, base_items, fins, mode):
    """Ajoute le plan de base au Gantt selon le mode choisi.

    base_items : éléments du plan de base, rattachés à la ligne du scénario qu'ils comparent.
    fins       : {ligne: (fin plan de base, fin scénario)} pour les bandes d'écart.
    jumelle    : une ligne « ↳ plan de base » sous chaque ligne comparée (barres grises + bande d'écart) ;
    fantome    : barres en pointillés dans la ligne du scénario ;
    ecart      : seulement les bandes d'écart, dans la ligne du scénario.
    """
    if mode == "masque" or (not base_items and not fins):
        return groupes, items
    ids = {g["id"] for g in groupes}
    if mode == "jumelle":
        cibles = [g for g in groupes if g["id"] in ({b["group"] for b in base_items} | set(fins))]
        jum = {}
        for g in cibles:
            j = {"id": g["id"] + "§b", "content": "↳ " + tr("plan de base"), "classe": "jumelle",
                 "ordre": (g.get("ordre") or 0) + 0.5, "title": tr("Plan de base de : {g}", g=g["content"])}
            if g.get("niveau"):
                j["niveau"] = g["niveau"]
            jum[g["id"]] = j
        for g in groupes:  # la ligne jumelle suit sa ligne dans le groupe parent
            if g.get("enfants"):
                enf = []
                for e in g["enfants"]:
                    enf.append(e)
                    if e in jum:
                        enf.append(jum[e]["id"])
                g["enfants"] = enf
        groupes = groupes + list(jum.values())
        for b in base_items:
            if b["group"] in jum:
                cl = (b.get("classe", "").replace("base", "") + " base2").strip()
                items.append(dict(b, group=b["group"] + "§b", classe=cl, couleur=None))
        for i, (gid, (fb, fs)) in enumerate(fins.items()):
            if gid in jum:
                e = _ecart_item(gid + "§b", fb, fs, i)
                if e:
                    items.append(e)
    elif mode == "fantome":
        for b in base_items:
            if b["group"] in ids:
                items.append(dict(b, classe="base", couleur=None, content=""))
    elif mode == "ecart":
        for i, (gid, (fb, fs)) in enumerate(fins.items()):
            if gid in ids:
                e = _ecart_item(gid, fb, fs, i)
                if e:
                    items.append(e)
    return groupes, items


def legende_base(mode):
    if mode == "jumelle":
        return [{"couleur": "#c3c8cf", "bord": "#aab0b8", "texte": tr("plan de base (ligne ↳)")},
                {"couleur": "rgba(224,69,43,.30)", "texte": tr("fin plus tardive que le plan de base (+)")},
                {"couleur": "rgba(0,138,23,.25)", "texte": tr("fin plus précoce (−)")}]
    if mode == "fantome":
        return [{"couleur": "rgba(140,140,140,.25)", "bord": "#8c8c8c", "texte": tr("plan de base (fantôme)")}]
    if mode == "ecart":
        return [{"couleur": "rgba(224,69,43,.30)", "texte": tr("glissement de la fin par rapport au plan de base (+)")},
                {"couleur": "rgba(0,138,23,.25)", "texte": tr("fin plus précoce (−)")}]
    return []


def vue_usine(plan, base, mcol, key, mode="jumelle"):
    P = _df(plan, "production")
    if P.empty:
        st.info(tr("Aucune production dans ce plan."))
        return
    mods = sorted(P["Module"].astype(str).unique())
    groupes = [{"id": m, "content": m, "ordre": i} for i, m in enumerate(mods)]
    items = _prod_items(P, lambda r: str(r.Module), mcol)
    tm = float(P["Finish"].max())
    leg = [{"couleur": mcol[m], "texte": m} for m in mods]
    if base is not None:
        PB = _df(base, "production")
        PB = PB[PB["Module"].astype(str).isin(mods)] if not PB.empty else PB
        bi = _prod_items(PB, lambda r: str(r.Module), mcol, cls="base")
        fins = {m: (float(PB.loc[PB["Module"].astype(str) == m, "Finish"].max()),
                    float(P.loc[P["Module"].astype(str) == m, "Finish"].max()))
                for m in mods if not PB.empty and (PB["Module"].astype(str) == m).any()}
        groupes, items = appliquer_base(groupes, items, bi, fins, mode)
        leg += legende_base(mode)
        if not PB.empty:
            tm = max(tm, float(PB["Finish"].max()))
    gantt({"titre": tr("Usine : lots de production par module (étiquette = quantité)"), "groupes": groupes,
           "items": items, "tmax": tm, "hauteur": 520, "legende": leg,
           "empiler": base is None or mode not in ("jumelle", "ecart")}, key=key)


def vue_transport(plan, base, mcol, key, mode="jumelle"):
    T = _df(plan, "transport")
    if T.empty:
        st.info(tr("Aucun transport dans ce plan."))
        return
    sites = _tri(T["Site"].astype(str).unique())
    c1, c2 = st.columns([3, 1])
    filtre = c1.multiselect(tr("Destinations"), sites, default=[], key=key + "_f",
                            placeholder=tr("Toutes les destinations")) if _ms_placeholder() else \
        c1.multiselect(tr("Destinations (vide = toutes)"), sites, default=[], key=key + "_f")
    retour = c2.checkbox(tr("Retours à vide"), value=True, key=key + "_r")
    if filtre:
        T = T[T["Site"].astype(str).isin(filtre)]
    vehs = sorted(T["Vehicle"].astype(str).unique(), key=lambda v: (v.rstrip("0123456789"), len(v), v))
    types = list(dict.fromkeys(v.rstrip("0123456789").rstrip("_") for v in vehs))
    groupes = []
    for i, ty in enumerate(types):
        enf = [v for v in vehs if v.rstrip("0123456789").rstrip("_") == ty]
        for j, v in enumerate(enf):
            groupes.append({"id": v, "content": v, "ordre": i * 1000 + j + 1, "niveau": 2})
        groupes.append({"id": "ty_" + ty, "content": "%s (%d)" % (ty, len(enf)), "classe": "niveau",
                        "ordre": i * 1000, "enfants": enf, "ouvert": True})
    items = _transport_items(T, lambda r: str(r.Vehicle), mcol, retour=retour)
    for ty in types:
        d = T[T["Vehicle"].astype(str).str.rstrip("0123456789").str.rstrip("_") == ty]
        items.append(_resume("ty_" + ty, d["Depart"].min(), d["ReturnAvailable"].max(), C_NIV["transport"],
                             ty, len(d)))
    mods = sorted(T["Module"].astype(str).unique())
    leg = [{"couleur": mcol[m], "texte": m} for m in mods] + \
          [{"couleur": "#eceff4", "bord": "#cfd6e0", "texte": tr("retour à vide")}]
    tm = float(T["ReturnAvailable"].max())
    if base is not None:
        TB = _df(base, "transport")
        if not TB.empty:
            if filtre:
                TB = TB[TB["Site"].astype(str).isin(filtre)]
            TB = TB[TB["Vehicle"].astype(str).isin(vehs)]
            bi = _transport_items(TB, lambda r: str(r.Vehicle), mcol, retour=False, cls="base")
            fins = {v: (float(TB.loc[TB["Vehicle"].astype(str) == v, "Arrive"].max()),
                        float(T.loc[T["Vehicle"].astype(str) == v, "Arrive"].max()))
                    for v in vehs if (TB["Vehicle"].astype(str) == v).any()}
            groupes, items = appliquer_base(groupes, items, bi, fins, mode)
            leg += legende_base(mode)
            if not TB.empty:
                tm = max(tm, float(TB["ReturnAvailable"].max()))
    gantt({"titre": tr("Transport : voyages par véhicule ({n} voyages)", n=len(T)), "groupes": groupes,
           "items": items, "tmax": tm, "hauteur": 560, "legende": leg,
           "empiler": base is None or mode not in ("jumelle", "ecart")}, key=key)


def _ms_placeholder():
    try:
        import inspect
        return "placeholder" in inspect.signature(st.multiselect).parameters
    except Exception:  # noqa: BLE001
        return False


def vue_montage(plan, base, sp, key, mode="jumelle"):
    A = _df(plan, "assembly")
    if A.empty:
        st.info(tr("Aucune activité de montage dans ce plan."))
        return
    B = _df(base, "assembly") if base is not None else pd.DataFrame()
    fin_b = {(str(r.Site), str(r.Activity)): r for r in B.itertuples()} if not B.empty else {}
    sites = _tri(A["Site"].astype(str).unique())
    TOUS = "__tous__"
    site = choix_memo(st.selectbox, tr("Site"), [TOUS] + sites, key + "_site",
                      format_func=lambda s: tr("Tous les sites") if s == TOUS else s)
    modes = sorted(A["Mode"].astype(str).unique()) if "Mode" in A else []
    cmode = {m: C_MODE.get(m, CAT[i % len(CAT)]) for i, m in enumerate(modes)}

    def item(r, g, i):
        k = (str(r.Site), str(r.Activity))
        tip = "<b>%s · %s</b> (%s)<br>%s → %s (%s %s)" % (r.Site, r.Activity, r.Mode, _f(r.Start), _f(r.Finish),
                                                          _f(r.Finish - r.Start), tr("périodes"))
        if "AssemblyCost" in A:
            tip += "<br>%s : %s" % (tr("coût"), _f(round(r.AssemblyCost, 0)))
        cls = ""
        if k in fin_b:
            gl = r.Finish - fin_b[k].Finish
            tip += "<br>%s : %s → %s · %s %+g" % (tr("plan de base"), _f(fin_b[k].Start), _f(fin_b[k].Finish),
                                                  tr("glissement"), gl)
            if gl > 0 and mode == "fantome":
                cls = "retard"
        return {"id": "a%d" % i, "group": g, "start": float(r.Start), "end": float(r.Finish),
                "content": str(r.Activity), "couleur": cmode.get(str(r.Mode)), "classe": cls, "title": tip}

    groupes, items, reperes, fen = [], [], [], None
    base_items, fins = [], {}

    def comparer(r, g):
        k = (str(r.Site), str(r.Activity))
        if k in fin_b:
            b = fin_b[k]
            base_items.append({"id": "b_%s" % g, "group": g, "start": float(b.Start), "end": float(b.Finish),
                               "classe": "base", "title": "<b>%s · %s</b><br>%s : %s → %s (%s)" % (
                                   k[0], k[1], tr("plan de base"), _f(b.Start), _f(b.Finish), b.Mode)})
            fins[g] = (float(b.Finish), float(r.Finish))

    if site == TOUS:
        for j, s in enumerate(sites):
            d = A[A["Site"].astype(str) == s].sort_values("Start")
            acts = list(dict.fromkeys(d["Activity"].astype(str)))
            enf = ["%s|%s" % (s, a) for a in acts]
            for n, a in enumerate(acts):
                groupes.append({"id": enf[n], "content": a, "ordre": j * 1000 + n + 1, "niveau": 2})
            fin = (plan.get("site_completion") or {}).get(s, d["Finish"].max())
            lab = s
            if s in sp.index and fin > sp.loc[s, "deadline"]:
                lab = "⛔ " + s
            groupes.append({"id": s, "content": lab, "classe": "niveau", "ordre": j * 1000, "enfants": enf,
                            "ouvert": False})
            it = _resume(s, d["Start"].min(), fin, C_NIV["montage"], tr("Montage {s}", s=s), len(d))
            if s in sp.index and fin > sp.loc[s, "deadline"]:
                it["classe"] += " retard"
            items.append(it)
            if s in sp.index:
                items.append(_echeance_item(s, sp.loc[s, "deadline"], s))
            for i, r in enumerate(d.itertuples()):
                items.append(item(r, "%s|%s" % (s, r.Activity), j * 1000 + i))
                comparer(r, "%s|%s" % (s, r.Activity))
            if not B.empty and (B["Site"].astype(str) == s).any():
                db = B[B["Site"].astype(str) == s]
                fb = (base.get("site_completion") or {}).get(s, db["Finish"].max())
                base_items.append(dict(_resume(s, db["Start"].min(), fb, "#aab0b8",
                                              tr("Plan de base · montage {s}", s=s), len(db)), id="bs_" + s))
                fins[s] = (float(fb), float(fin))
        titre = tr("Montage : activités par site (▸ pour déplier un site)")
    else:
        d = A[A["Site"].astype(str) == site].sort_values("Start")
        acts = list(dict.fromkeys(d["Activity"].astype(str)))
        groupes = [{"id": a, "content": a, "ordre": n} for n, a in enumerate(acts)]
        items = [item(r, str(r.Activity), i) for i, r in enumerate(d.itertuples())]
        for r in d.itertuples():
            comparer(r, str(r.Activity))
        if site in sp.index:
            reperes.append({"t": float(sp.loc[site, "deadline"]), "label": tr("échéance {t}", t=_f(sp.loc[site, "deadline"])),
                            "couleur": "#e0452b"})
        fin = (plan.get("site_completion") or {}).get(site, d["Finish"].max())
        reperes.append({"t": float(fin), "label": tr("fin {t}", t=_f(fin)), "couleur": "#5f6368"})
        titre = tr("Montage du site {s} : une ligne par activité", s=site)
        fen = [float(d["Start"].min()) - 5, max(float(fin), float(sp.loc[site, "deadline"]) if site in sp.index else 0) + 8]
    groupes, items = appliquer_base(groupes, items, base_items, fins, mode)
    tm = max([float(A["Finish"].max())] + [float(sp.loc[s, "deadline"]) for s in sites if s in sp.index]
             + [b["end"] for b in base_items])
    if fen and base_items:
        fen = [min(fen[0], min(b["start"] for b in base_items) - 5), max(fen[1], max(b["end"] for b in base_items) + 8)]
    leg = [{"couleur": cmode[m], "texte": tr("mode {m}", m=m)} for m in modes]
    if fin_b:
        leg += legende_base(mode)
        if mode == "fantome":
            leg.append({"couleur": "#1757ac", "bord": "#e0452b", "texte": tr("soulignée en rouge : finit après le plan de base")})
    leg.append({"couleur": "#e0452b", "texte": tr("échéance")})
    gantt({"titre": titre, "groupes": groupes, "items": items, "tmax": tm, "hauteur": 600, "reperes": reperes,
           "empiler": mode not in ("jumelle", "ecart"),
           "legende": leg, "fenetre": fen}, key=key)


def _fin_sites(plan):
    A = _df(plan, "assembly")
    if A.empty:
        return pd.DataFrame(columns=["deb", "fin", "n"])
    g = A.groupby(A["Site"].astype(str)).agg(deb=("Start", "min"), fin=("Finish", "max"), n=("Activity", "size"))
    sc = plan.get("site_completion") or {}
    g["fin"] = [float(sc.get(s, f)) for s, f in g["fin"].items()]
    return g


def ecart_base(plan, base, sp, key):
    """Comparaison directe scénario / plan de base : tuiles, haltères par site et tableau des écarts."""
    import plotly.graph_objects as go
    S, B = _fin_sites(plan), _fin_sites(base)
    sites = _tri(set(S.index) | set(B.index))
    AS, AB = _df(plan, "assembly"), _df(base, "assembly")
    n_gl = 0
    if not AS.empty and not AB.empty:
        m = AS.merge(AB, on=["Site", "Activity"], suffixes=("", "_b"))
        n_gl = int((m["Finish"] - m["Finish_b"] > 1e-9).sum())
    Ts, Tb = float(plan.get("raw_time") or 0), float(base.get("raw_time") or 0)
    Cs, Cb = float(plan.get("raw_cost") or 0), float(base.get("raw_cost") or 0)
    c = st.columns(4)
    c[0].metric(tr("Durée T (scénario)"), _f(Ts), delta=("%+g " % (Ts - Tb)) + tr("pér. vs base"),
                delta_color="inverse", help=tr("Plan de base : T = {t}", t=_f(Tb)))
    c[1].metric(tr("Coût C (scénario)"), "{:,.0f}".format(Cs).replace(",", " "),
                delta="%+.1f %% vs base" % (100 * (Cs - Cb) / Cb) if Cb else None, delta_color="inverse",
                help=tr("Plan de base : C = {c}", c="{:,.0f}".format(Cb).replace(",", " ")))
    plus = [s for s in sites if s in S.index and s in B.index and S.loc[s, "fin"] > B.loc[s, "fin"] + 1e-9]
    c[2].metric(tr("Sites qui finissent plus tard"), "%d / %d" % (len(plus), len(sites)))
    c[3].metric(tr("Activités de montage décalées"), n_gl,
                help=tr("Activités qui finissent après leur fin au plan de base."))

    fig = go.Figure()
    for s in sites:
        if s in S.index and s in B.index:
            fb, fs = B.loc[s, "fin"], S.loc[s, "fin"]
            col = "#e0452b" if fs > fb + 1e-9 else ("#008a17" if fs < fb - 1e-9 else "#605e5c")
            fig.add_trace(go.Scatter(x=[fb, fs], y=[s, s], mode="lines", line=dict(color=col, width=3),
                                     showlegend=False, hoverinfo="skip"))
            dl = fs - fb
            fig.add_annotation(x=max(fb, fs), y=s, text=("+%g" % dl) if dl > 0 else ("−%g" % -dl if dl < 0 else "="),
                               showarrow=False, xanchor="left", xshift=10, font=dict(size=12, color=col))
    yb = [s for s in sites if s in B.index]
    ys = [s for s in sites if s in S.index]
    fig.add_trace(go.Scatter(x=[B.loc[s, "fin"] for s in yb], y=yb, mode="markers", name=tr("Plan de base"),
                             marker=dict(size=12, color="white", line=dict(color="#8c8c8c", width=2.5)),
                             hovertemplate="%{y} · " + tr("plan de base") + " : %{x}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[S.loc[s, "fin"] for s in ys], y=ys, mode="markers", name=tr("Scénario"),
                             marker=dict(size=12, color="#1757ac", line=dict(color="white", width=2)),
                             hovertemplate="%{y} · " + tr("scénario") + " : %{x}<extra></extra>"))
    if sp is not None and not sp.empty and "deadline" in sp:
        yd = [s for s in sites if s in sp.index]
        fig.add_trace(go.Scatter(x=[float(sp.loc[s, "deadline"]) for s in yd], y=yd, mode="markers",
                                 name=tr("Échéance"), marker=dict(symbol="line-ns-open", size=18, color="#252423",
                                                                 line=dict(color="#252423", width=2)),
                                 hovertemplate="%{y} · " + tr("échéance") + " : %{x}<extra></extra>"))
    fig.update_layout(title=tr("Fin du montage par site : plan de base (○) → scénario (●)"),
                      height=170 + 34 * len(sites), plot_bgcolor="white", paper_bgcolor="white",
                      margin=dict(t=50, b=80, l=10, r=40), legend=dict(orientation="h", y=-0.12, yanchor="top",
                                                                         x=0))
    fig.update_yaxes(autorange="reversed", categoryorder="array", categoryarray=sites)
    fig.update_xaxes(title=tr("période"), gridcolor="#edebe9", zeroline=False)
    st.plotly_chart(fig, key=key + "_fig", **PLEIN)
    st.caption(tr("Rouge : le site finit plus tard qu'au plan de base ; vert : plus tôt ; trait noir : échéance."))

    rows = []
    for s in sites:
        r = {tr("Site"): s}
        fb = B.loc[s, "fin"] if s in B.index else None
        fs = S.loc[s, "fin"] if s in S.index else None
        r[tr("Début base")] = B.loc[s, "deb"] if s in B.index else None
        r[tr("Début scénario")] = S.loc[s, "deb"] if s in S.index else None
        r[tr("Fin base")] = fb
        r[tr("Fin scénario")] = fs
        r[tr("Δ fin vs base")] = (fs - fb) if fb is not None and fs is not None else None
        if sp is not None and not sp.empty and s in sp.index:
            dl = float(sp.loc[s, "deadline"])
            r[tr("Échéance")] = dl
            r[tr("Retard base")] = max(0.0, fb - dl) if fb is not None else None
            r[tr("Retard scénario")] = max(0.0, fs - dl) if fs is not None else None
        rows.append(r)
    st.dataframe(pd.DataFrame(rows), hide_index=True, **PLEIN,
                 column_config={tr("Δ fin vs base"): st.column_config.NumberColumn(format="%+g")})


def onglet_gantt(plans, sp, cle_plan, L_PLAN):
    """Sélection du plan puis sous-onglets : écart au plan de base, valeur acquise, vue d'ensemble, usine, transport, montage."""
    sc_, gr, pl = cle_plan
    plan = plans[cle_plan]
    base = plans.get(("BASE", gr, "base")) if (sc_, pl) != ("BASE", "base") else None
    mode = "masque"
    if base is not None:
        mode = choix_memo(st.radio, tr("Plan de base dans le Gantt"), MODES_BASE, "g_mode_base",
                          format_func=libelle_mode_base, horizontal=True,
                          help=tr("Ligne jumelle : chaque ligne du scénario est suivie d'une ligne « ↳ plan de base » "
                                  "avec la bande d'écart de fin (+ rouge, − vert). Fantôme : superposition en "
                                  "pointillés. Écarts seulement : bandes de glissement sans les barres du plan de base."))
    mcol = couleurs_modules(plan, base)
    sp_ = sp if sp is not None else pd.DataFrame()
    noms = [tr("Vue d'ensemble"), "🏭 " + tr("Usine"), "🚚 " + tr("Transport"), "🏗️ " + tr("Montage sur site")]
    if base is not None:
        noms = ["⚖️ " + tr("Écart au plan de base"), "💰 " + tr("Valeur acquise (EVM)")] + noms
    t = st.tabs(noms)
    k = 0
    if base is not None:
        with t[0]:
            ecart_base(plan, base, sp_, "g_ecart")
        with t[1]:
            import evm
            evm.onglet_evm(plan, base, "g_evm")
        k = 2
    with t[k]:
        vue_ensemble(plan, sp_, mcol, "g_ens", base=base, mode=mode)
    with t[k + 1]:
        vue_usine(plan, base, mcol, "g_usi", mode=mode)
    with t[k + 2]:
        vue_transport(plan, base, mcol, "g_tra", mode=mode)
    with t[k + 3]:
        vue_montage(plan, base, sp_, "g_mon", mode=mode)
