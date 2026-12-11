# -*- coding: utf-8 -*-
"""Page « Tableau de bord » : indicateurs et analyses du mémoire de Y. Hamouda
(chapitres 5 à 7), recalculés à partir des plans produits par le modèle.

Correspondance avec le mémoire :
  Indicateurs clés ............. tableaux 6.4 et 7.4
  Décomposition des coûts ...... tableau 6.5, figure 6.9
  Production ................... figures 6.10 et 6.11, section 7.3
  Transport .................... figure 6.12, section 7.4
  Assemblage ................... figure 6.13, section 7.5
  Ressources critiques ......... sections 5.3.4, 7.3.2, 7.6.3 et 7.6.4
  Espace durée–coût ............ figures 6.14 et 7.12, section 5.4 (front de Pareto)
  Enseignements ................ section 7.6.5
"""
import json
import os
import pickle

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from i18n import tr, langue

C_A, C_B, GRIS, TXT2 = "#257de0", "#f47230", "#e6e6e6", "#6b6b6b"
POSTES = [("AssemblyCost", "Assemblage"), ("FactoryStockCost", "Stock usine"),
          ("TransportCost", "Transport"), ("SiteStockCost", "Stock sur site"), ("DelayCost", "Pénalités de retard")]
NOM_OBJ = {"min_time": "Min-durée", "min_cost": "Min-coût"}
L_PLAN_FR = {"base": "plan de base", "sans_replanif": "sans replanification", "avec_replanif": "avec replanification"}


def _lp(k):
    return tr(L_PLAN_FR.get(k, k))


def _esp(txt):
    """Séparateur de milliers : espace en français, virgule en anglais."""
    return txt if langue() == "en" else txt.replace(",", " ")


def _money(v):
    return f"${v:,.0f}" if langue() == "en" else f"{v:,.0f} $".replace(",", " ")


def _ind(cle):
    """Libellé affiché d'un indicateur (clés internes en français)."""
    if cle.startswith("Utilisation moyenne ") and cle.endswith(" (%)"):
        return tr("Utilisation moyenne {r} (%)", r=cle[len("Utilisation moyenne "):-4])
    return tr(cle)


# ----------------------------------------------------------------------------
# Chargement
# ----------------------------------------------------------------------------
def _executions(d_res):
    out = []
    for d in os.listdir(d_res):
        p = os.path.join(d_res, d)
        if os.path.exists(os.path.join(p, "plans.pkl")):
            out.append(d)
    return sorted(out, key=lambda d: os.path.getmtime(os.path.join(d_res, d)), reverse=True)


@st.cache_data(show_spinner=False)
def _charger(d_res, run, mtime):
    plans = pickle.load(open(os.path.join(d_res, run, "plans.pkl"), "rb"))
    cfg = json.load(open(os.path.join(d_res, run, "config.json"), encoding="utf-8"))
    return plans, cfg


def _objectif(plan, cfg):
    if plan.get("objectif"):
        return plan["objectif"]
    return "min_cost" if "min_cost" in os.path.basename(cfg.get("modele", "")) else "min_time"


def _choisir(d_res, runs, cle, defaut_obj=None, optionnel=False):
    opts = (["(aucun)"] if optionnel else []) + runs
    idx = 0
    if defaut_obj:
        for i, r in enumerate(runs):
            plans, cfg = _charger(d_res, r, os.path.getmtime(os.path.join(d_res, r, "plans.pkl")))
            p0 = next(iter(plans.values()))
            if _objectif(p0, cfg) == defaut_obj:
                idx = i + (1 if optionnel else 0)
                break
    c0, c1, c2, c3 = st.columns([3, 2, 1, 2])
    run = c0.selectbox(tr("Exécution"), opts, index=idx, key=cle + "_run", format_func=tr)
    if run == "(aucun)":
        return None
    plans, cfg = _charger(d_res, run, os.path.getmtime(os.path.join(d_res, run, "plans.pkl")))
    cles = list(plans)
    sc = c1.selectbox(tr("Scénario"), list(dict.fromkeys(k[0] for k in cles)), key=cle + "_sc")
    gr = c2.selectbox(tr("Graine"), sorted({k[1] for k in cles if k[0] == sc}), key=cle + "_gr")
    pl = c3.selectbox("Plan", [k[2] for k in cles if k[0] == sc and k[1] == gr], key=cle + "_pl",
                      format_func=_lp)
    p = dict(plans[(sc, gr, pl)])
    p["_cfg"], p["_run"], p["_nom"] = cfg, run, f"{tr(NOM_OBJ.get(_objectif(p, cfg), '?'))} · {sc} · {_lp(pl)}"
    p["_objectif"] = _objectif(p, cfg)
    return p


@st.cache_data(show_spinner=False)
def _instance(chemin, mtime):
    return pd.read_excel(chemin, sheet_name=None)


def _inst(p, d_donnees):
    ch = p["_cfg"]["instance"]
    if not os.path.exists(ch):
        ch = os.path.join(d_donnees, os.path.basename(ch))
    return _instance(ch, os.path.getmtime(ch)) if os.path.exists(ch) else {}


# ----------------------------------------------------------------------------
# Indicateurs
# ----------------------------------------------------------------------------
def _series(d, T):
    """dict {t: v} -> np.array indexé 1..T"""
    a = np.zeros(int(T) + 1)
    for t, v in (d or {}).items():
        if 1 <= int(t) <= T:
            a[int(t)] = v
    return a[1:]


def indicateurs(p, f):
    P, Tr, A = (pd.DataFrame(p.get(k) or []) for k in ("production", "transport", "assembly"))
    T = float(p["raw_time"])
    ok = p.get("penalty", 0) <= 1e-6
    c = p.get("costs") or {}
    k = {
        "Coût total C": p["raw_cost"],
        "Durée totale T (périodes)": T,
        "Lots de production": len(P),
        "Voyages (chargements par module)": len(Tr),
        "Départs de véhicules": Tr[["Vehicle", "Depart"]].drop_duplicates().shape[0] if not Tr.empty else 0,
        "Fin de la production": P["Finish"].max() if not P.empty else np.nan,
        "Dernière livraison sur site": Tr["Arrive"].max() if not Tr.empty else np.nan,
    }
    for cle, lab in POSTES:
        k[lab] = c.get(cle, 0.0)
    # taux d'utilisation moyens des ressources renouvelables de production sur [1, T]
    cap = p.get("cap_renouv")
    if not cap and "available_renewable" in f:
        cap = {str(r): {t: float(v) for t in range(1, int(T) + 1)}
               for r, v in f["available_renewable"].set_index("resource")["availability"].items()}
    for r, u in (p.get("prod_renew_used") or {}).items():
        cp = _series(cap.get(r, {}), T) if cap else None
        if cp is not None and cp.sum() > 0:
            k[f"Utilisation moyenne {r} (%)"] = 100 * _series(u, T).sum() / cp.sum()
    if not A.empty and "Mode" in A:
        vc = A["Mode"].value_counts()
        k["Modes d'assemblage"] = " · ".join(f"{m} {n}" for m, n in sorted(vc.items()))
    sp = f.get("site_parameters")
    if sp is not None and p.get("site_completion"):
        dl = sp.assign(site=sp["site"].astype(str)).set_index("site")["deadline"]
        marges = {s_: dl.get(s_) - v for s_, v in p["site_completion"].items() if s_ in dl.index}
        if marges:
            s_min = min(marges, key=marges.get)
            k["Marge minimale sur échéance"] = f"{marges[s_min]:+.0f} ({s_min})"
            k["Sites en retard"] = sum(1 for v in marges.values() if v < 0)
    arch = p.get("archive")
    if arch:
        fa = [a for a in arch if a[2] <= 1e-6]
        k["Solutions faisables dans l'archive"] = f"{len(fa)} / {len(arch)}"
        if fa:
            if p["_objectif"] == "min_cost":
                cs = [a[1] for a in fa]
                k["Amplitude de l'archive"] = tr("{x:.2f} % du coût", x=100 * (max(cs) - min(cs)) / min(cs))
            else:
                ts = sorted({round(a[0]) for a in fa})
                k["Amplitude de l'archive"] = "T ∈ {" + ", ".join(str(t) for t in ts[:6]) + \
                                              (", …" if len(ts) > 6 else "") + "}"
    k["Plan faisable"] = tr("oui") if ok else tr("non")
    return k


def _fmt(v, cle):
    if isinstance(v, str):
        return v
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    if "(%)" in cle:
        return f"{v:.0f} %"
    if cle.startswith("Coût") or cle in dict(POSTES).values():
        return _money(v)
    return _esp(f"{v:,.0f}")


def _ecart(a, b, cle):
    if isinstance(a, str) or isinstance(b, str) or a is None or b is None:
        return ""
    if "(%)" in cle:
        d = round(b - a)
        return tr("{d:+d} points", d=d) if d else "="
    if a == 0:
        return "—" if b == 0 else tr("nouveau")
    return f"{100 * (b - a) / abs(a):+.1f} %"


# ----------------------------------------------------------------------------
# Graphiques
# ----------------------------------------------------------------------------
def _barres(cats, series, titre, hauteur=None, fmt=",.0f"):
    fig = go.Figure()
    for nom, vals, col in series:
        fig.add_bar(y=cats, x=vals, name=nom, orientation="h", marker_color=col,
                    hovertemplate="%{y} : %{x:" + fmt + "}<extra>" + nom + "</extra>")
    fig.update_layout(barmode="group", title=titre, plot_bgcolor="white", bargap=0.3, bargroupgap=0.08,
                      height=hauteur or (110 + 34 * len(cats) * max(1, len(series))),
                      margin=dict(t=70, b=30, l=10, r=10),
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(gridcolor=GRIS)
    return fig


def _plans(pa, pb):
    return [(pa, C_A)] + ([(pb, C_B)] if pb else [])


def page_tableau(ctx):
    D_RES, D_DONNEES, PLEIN = ctx["D_RES"], ctx["D_DONNEES"], ctx["PLEIN"]
    st.header(tr("Tableau de bord"))
    st.caption(tr("Indicateurs et analyses du mémoire de Y. Hamouda (chapitres 5 à 7 : tableaux 6.4, 6.5 et 7.4, "
                  "figures 6.9 à 6.14, 7.11 et 7.12), recalculés à partir des plans produits par le modèle. "
                  "Comparez deux plans, par exemple Min-coût et Min-durée comme dans le mémoire."))
    runs = _executions(D_RES)
    if not runs:
        st.info(tr("Aucun plan calculé. Lancez le modèle dans EXPLORE › « Lancer le modèle » (idéalement une fois en Min-coût et une "
                   "fois en Min-durée)."))
        return
    st.markdown("**Plan A**")
    pa = _choisir(D_RES, runs, "tbA", defaut_obj="min_cost")
    st.markdown(tr("**Plan B** (comparaison, facultatif)"))
    pb = _choisir(D_RES, runs, "tbB", defaut_obj="min_time", optionnel=True)
    if pb and pb["_run"] == pa["_run"] and pb["_nom"] == pa["_nom"]:
        pb = None
    fa = _inst(pa, D_DONNEES)
    ka = indicateurs(pa, fa)
    kb = indicateurs(pb, _inst(pb, D_DONNEES)) if pb else None

    onglets = st.tabs([tr(x) for x in ["Indicateurs clés", "Coûts", "Production", "Transport", "Assemblage",
                                       "Ressources critiques", "Espace durée–coût", "Enseignements"]])

    # 1. Indicateurs clés -------------------------------------------------------
    with onglets[0]:
        c = st.columns(4)
        for col, cle in zip(c, ["Coût total C", "Durée totale T (périodes)", "Lots de production",
                                "Voyages (chargements par module)"]):
            delta = None
            if kb:
                d = kb[cle] - ka[cle]
                delta = _esp(f"{d:+,.0f}") + " (B − A)"
            col.metric(_ind(cle) + " · A", _fmt(ka[cle], cle), delta=delta, delta_color="off")
        lignes = []
        for cle in ka:
            if cle in dict(POSTES).values():
                continue
            r = {tr("Indicateur"): _ind(cle), f"A · {pa['_nom']}": _fmt(ka[cle], cle)}
            if kb:
                r[f"B · {pb['_nom']}"] = _fmt(kb.get(cle), cle)
                r[tr("Écart B vs A")] = _ecart(ka[cle], kb.get(cle), cle)
            lignes.append(r)
        st.dataframe(pd.DataFrame(lignes), hide_index=True, height=36 * (len(lignes) + 1) + 4, **PLEIN)
        st.caption(tr("Comme les tableaux 6.4 et 7.4 du mémoire. Les « voyages » comptent un chargement par type de "
                      "module (même convention que le mémoire) ; les « départs » comptent les départs de véhicules. "
                      "Utilisation moyenne = ressource consommée / capacité sur [1, T]."))
        if not pa.get("archive"):
            st.caption("ℹ️ " + tr("Archive du GA et profils de ressources non disponibles pour cette exécution "
                                  "(exécution antérieure à cette version) : relancez-la pour les obtenir."))

    # 2. Coûts ------------------------------------------------------------------
    with onglets[1]:
        labs = [tr(l) for _, l in POSTES]
        rows = []
        for cle, lab in POSTES:
            r = {tr("Poste de coût"): tr(lab), "A": ka[lab], "A %": 100 * ka[lab] / ka["Coût total C"] if ka["Coût total C"] else 0}
            if kb:
                r.update({"B": kb[lab], "B %": 100 * kb[lab] / kb["Coût total C"] if kb["Coût total C"] else 0})
            rows.append(r)
        tab = pd.DataFrame(rows)
        st.plotly_chart(_barres(labs, [("A · " + pa["_nom"], tab["A"], C_A)] +
                                ([("B · " + pb["_nom"], tab["B"], C_B)] if kb else []),
                                tr("Décomposition du coût total par poste")), **PLEIN)
        aff = tab.copy()
        for col in [c_ for c_ in aff.columns if c_ in ("A", "B")]:
            aff[col] = aff[col].map(lambda v: _money(v))
        for col in [c_ for c_ in aff.columns if c_.endswith("%")]:
            aff[col] = aff[col].map(lambda v: f"{v:.1f} %")
        st.dataframe(aff, hide_index=True, **PLEIN)
        if kb and ka["Coût total C"]:
            st.markdown(tr("Rapport des coûts B / A : **{x:.2f}** (1,86 dans le mémoire pour Min-durée / Min-coût "
                           "sur l'instance 10 sites).", x=kb['Coût total C'] / ka['Coût total C']))

    # 3. Production -------------------------------------------------------------
    with onglets[2]:
        mods = sorted({m for p, _ in _plans(pa, pb) for m in pd.DataFrame(p["production"] or []).get("Module", [])})
        ser = []
        for p, col in _plans(pa, pb):
            P = pd.DataFrame(p["production"] or [])
            vc = P["Module"].value_counts() if not P.empty else pd.Series(dtype=int)
            ser.append((("A · " if col == C_A else "B · ") + p["_nom"], [vc.get(m, 0) for m in mods], col))
        st.plotly_chart(_barres(mods, ser, tr("Nombre de lots de production par type de module")), **PLEIN)
        # horizons des phases (figure 6.11)
        fig = go.Figure()
        for p, col in _plans(pa, pb):
            P, Tr, A = (pd.DataFrame(p.get(k) or []) for k in ("production", "transport", "assembly"))
            lab = ("A" if col == C_A else "B")
            for ph, d0, d1 in (("Production", P["Start"].min() if not P.empty else None, P["Finish"].max() if not P.empty else None),
                               ("Transport", Tr["Depart"].min() if not Tr.empty else None, Tr["Arrive"].max() if not Tr.empty else None),
                               ("Assemblage", A["Start"].min() if not A.empty else None, p["raw_time"])):
                if d0 is None:
                    continue
                fig.add_bar(y=[f"{tr(ph)} · {lab}"], x=[d1 - d0], base=[d0], orientation="h", marker_color=col,
                            showlegend=False, hovertemplate=f"{tr(ph)} ({lab}) : t = {d0:.0f} → {d1:.0f}<extra></extra>")
        fig.update_layout(title=tr("Horizon de chaque phase (début → fin)"), plot_bgcolor="white",
                          height=120 + 45 * len(fig.data), margin=dict(t=50, b=30, l=10, r=10),
                          xaxis_title=tr("Période"))
        fig.update_yaxes(autorange="reversed")
        fig.update_xaxes(gridcolor=GRIS)
        st.plotly_chart(fig, **PLEIN)
        st.caption(tr("Comme les figures 6.10 et 6.11 : Min-coût étale la production au rythme des chantiers (JIT), "
                      "Min-durée la concentre en début d'horizon et constitue un stock."))

    # 4. Transport --------------------------------------------------------------
    with onglets[3]:
        mods = sorted({m for p, _ in _plans(pa, pb) for m in pd.DataFrame(p["transport"] or []).get("Module", [])})
        ser, ser_v, vehs = [], [], sorted({v for p, _ in _plans(pa, pb)
                                           for v in pd.DataFrame(p["transport"] or []).get("Vehicle", [])},
                                          key=lambda v: (v.rstrip("0123456789"), v))
        for p, col in _plans(pa, pb):
            Tr = pd.DataFrame(p["transport"] or [])
            nom = ("A · " if col == C_A else "B · ") + p["_nom"]
            vc = Tr["Module"].value_counts() if not Tr.empty else pd.Series(dtype=int)
            ser.append((nom, [vc.get(m, 0) for m in mods], col))
            dep = Tr[["Vehicle", "Depart"]].drop_duplicates()["Vehicle"].value_counts() if not Tr.empty else pd.Series(dtype=int)
            ser_v.append((nom, [dep.get(v, 0) for v in vehs], col))
        c1, c2 = st.columns(2)
        c1.plotly_chart(_barres(mods, ser, tr("Voyages par type de module")), **PLEIN)
        c2.plotly_chart(_barres(vehs, ser_v, tr("Départs par véhicule (affectation de la flotte)")), **PLEIN)
        for p, col in _plans(pa, pb):
            Tr = pd.DataFrame(p["transport"] or [])
            if not Tr.empty:
                dur = max(1.0, Tr["Arrive"].max() - Tr["Depart"].min())
                st.markdown(_esp(tr("{p} : {n} voyages entre t = {a:.0f} et t = {b:.0f}, soit **{r:.2f} "
                                    "voyage/période** ; coût transport {c:,.0f} $", p="A" if col == C_A else "B",
                                    n=len(Tr), a=Tr["Depart"].min(), b=Tr["Arrive"].max(), r=len(Tr) / dur,
                                    c=Tr["TransportCost"].sum())))

    # 5. Assemblage -------------------------------------------------------------
    with onglets[4]:
        sp = fa.get("site_parameters")
        dl = sp.assign(site=sp["site"].astype(str)).set_index("site")["deadline"] if sp is not None else pd.Series(dtype=float)
        sites = sorted(set(pa["site_completion"]) | (set(pb["site_completion"]) if pb else set()),
                       key=lambda x: (len(x), x))
        fig = go.Figure()
        for p, col in _plans(pa, pb):
            fig.add_scatter(x=[p["site_completion"].get(s_) for s_ in sites], y=sites, mode="markers",
                            name=("A · " if col == C_A else "B · ") + p["_nom"],
                            marker=dict(size=11, color=col, line=dict(color="white", width=2)),
                            hovertemplate="%{y} : " + tr("fin") + " %{x:.0f}<extra></extra>")
        if len(dl):
            fig.add_scatter(x=[dl.get(s_) for s_ in sites], y=sites, mode="markers", name=tr("Échéance contractuelle"),
                            marker=dict(symbol="line-ns", size=18, line=dict(width=2, color="#1f1f1f")))
        fig.update_layout(title=tr("Fin du montage par site et échéance"), plot_bgcolor="white",
                          height=130 + 34 * len(sites), margin=dict(t=70, b=30, l=10, r=10),
                          xaxis_title=tr("Période"), legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
        fig.update_yaxes(autorange="reversed")
        fig.update_xaxes(gridcolor=GRIS)
        st.plotly_chart(fig, **PLEIN)
        tab = pd.DataFrame(index=sites)
        cEch = tr("Échéance")
        tab[cEch] = [dl.get(s_) for s_ in sites]
        for p, col in _plans(pa, pb):
            lab = "A" if col == C_A else "B"
            cFin = tr("Fin") + " " + lab
            tab[cFin] = [p["site_completion"].get(s_) for s_ in sites]
            tab[tr("Marge") + " " + lab] = tab[cEch] - tab[cFin]
        st.dataframe(tab, **PLEIN)
        # modes
        modes = sorted({m for p, _ in _plans(pa, pb) for m in pd.DataFrame(p["assembly"] or []).get("Mode", [])})
        ser = []
        for p, col in _plans(pa, pb):
            A = pd.DataFrame(p["assembly"] or [])
            vc = A["Mode"].value_counts() if not A.empty else pd.Series(dtype=int)
            ser.append((("A · " if col == C_A else "B · ") + p["_nom"], [vc.get(m, 0) for m in modes], col))
        st.plotly_chart(_barres(modes, ser, tr("Modes d'exécution des activités de montage")), **PLEIN)
        st.caption(tr("Comme la figure 6.13 et la section 7.5 : Min-durée bascule vers les modes rapides, "
                      "Min-coût vers les modes économiques et consomme les marges sur échéance."))

    # 6. Ressources critiques ---------------------------------------------------
    with onglets[5]:
        choix = st.radio(tr("Plan analysé"), ["A"] + (["B"] if pb else []), horizontal=True, key="tb_res")
        p = pa if choix == "A" else pb
        T = int(np.ceil(p["raw_time"]))
        if not p.get("prod_renew_used"):
            st.info(tr("Profils de ressources non enregistrés pour cette exécution (antérieure à cette version). "
                       "Relancez-la pour obtenir cette analyse."))
        else:
            x = np.arange(1, T + 1)
            cap = p.get("cap_renouv") or {}
            fig = go.Figure()
            for i, (r, u) in enumerate(p["prod_renew_used"].items()):
                cp = _series(cap.get(r, {}), T)
                taux = np.where(cp > 0, 100 * _series(u, T) / np.where(cp > 0, cp, 1), 0)
                fig.add_scatter(x=x, y=taux, mode="lines", name=r, line=dict(width=2, color=[C_A, C_B, "#00b894"][i % 3]),
                                hovertemplate="t = %{x}<br>%{y:.0f} %<extra>" + r + "</extra>")
            fig.update_layout(title=tr("Utilisation des ressources renouvelables de l'usine (% de la capacité)"),
                              plot_bgcolor="white", height=300, margin=dict(t=60, b=30, l=10, r=10),
                              xaxis_title=tr("Période"), yaxis_title="%", legend=dict(orientation="h", y=1.0,
                                                                                    yanchor="bottom", x=0))
            fig.update_xaxes(gridcolor=GRIS)
            fig.update_yaxes(gridcolor=GRIS, rangemode="tozero")
            st.plotly_chart(fig, **PLEIN)

            # stocks de matières (approvisionnements échelonnés, section 7.6.4)
            ini, liv = p.get("appro_initial") or {}, p.get("appro_livraisons") or {}
            cons = p.get("prod_nonrenew_consumption") or {}
            fig = go.Figure()
            lignes_nr = []
            for i, r in enumerate(sorted(cons)):
                entree = _series(liv.get(r, {}), T)
                entree[0] += ini.get(r, 0.0) if not liv.get(r, {}).get(1) else 0.0
                stock = np.cumsum(entree) - np.cumsum(_series(cons[r], T))
                tot_in = entree.sum()
                ref = max(tot_in, 1e-9)
                fig.add_scatter(x=x, y=100 * stock / ref, mode="lines", name=r,
                                line=dict(width=2, color=[C_A, C_B, "#00b894"][i % 3]),
                                hovertemplate="t = %{x}<br>" + tr("stock") + " %{customdata:,.0f}<extra>" + r + "</extra>",
                                customdata=stock)
                lignes_nr.append({tr("Matière"): r, tr("Approvisionnée sur [1, T]"): tot_in,
                                  tr("Consommée"): _series(cons[r], T).sum(),
                                  tr("Part consommée (%)"): 100 * _series(cons[r], T).sum() / ref,
                                  tr("Stock minimal"): stock.min(),
                                  tr("Rupture"): tr("oui") if stock.min() < -1e-6 else tr("non")})
            fig.update_layout(title=tr("Stock de matières à l'usine (% des quantités approvisionnées)"),
                              plot_bgcolor="white", height=300, margin=dict(t=60, b=30, l=10, r=10),
                              xaxis_title=tr("Période"), legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
            fig.update_xaxes(gridcolor=GRIS)
            fig.update_yaxes(gridcolor=GRIS, rangemode="tozero")
            st.plotly_chart(fig, **PLEIN)
            if lignes_nr:
                st.dataframe(pd.DataFrame(lignes_nr), hide_index=True, **PLEIN)

            # tableau des ressources critiques (section 7.6.3)
            crit = []
            for r, u in p["prod_renew_used"].items():
                cp, uu = _series(cap.get(r, {}), T), _series(u, T)
                crit.append(_ligne_crit(tr("Usine"), r, uu, cp))
            capm = p.get("cap_montage") or {}
            for key, u in (p.get("assembly_renew_used") or {}).items():
                site, r = key if isinstance(key, tuple) else (str(key), "")
                cp = np.full(T, float(capm.get(key, 0.0)))
                crit.append(_ligne_crit(site, r, _series(u, T), cp))
            crit = pd.DataFrame([c_ for c_ in crit if c_]).sort_values(
                ["Périodes saturées", "Utilisation max (%)"], ascending=False)
            crit.columns = [tr(c_) for c_ in crit.columns]
            st.markdown(tr("**Ressources critiques** (classées par nombre de périodes à pleine capacité)"))
            st.dataframe(crit.head(15), hide_index=True, **PLEIN)
            st.caption(tr("Comme les sections 5.3.4, 7.3.2 et 7.6.3 : une ressource saturée sur de nombreuses "
                          "périodes limite le parallélisme ; elle ne détermine la durée que si elle se trouve sur le "
                          "chemin critique (comparer la fin de la production à T)."))

    # 7. Espace durée–coût --------------------------------------------------------
    with onglets[6]:
        fig = go.Figure()
        for p, col in _plans(pa, pb):
            arch = [a for a in (p.get("archive") or []) if a[2] <= 1e-6]
            if arch:
                fig.add_scatter(x=[a[0] for a in arch], y=[a[1] for a in arch], mode="markers",
                                name=tr("Archive") + (" A · " if col == C_A else " B · ") + p["_nom"],
                                marker=dict(size=9, color=col, opacity=0.6, line=dict(color="white", width=1)),
                                hovertemplate="T = %{x:.0f}<br>C = %{y:,.0f}<extra></extra>")
        # plans de base de toutes les exécutions (points de Pareto)
        pts = []
        for r in runs:
            plans, cfg = _charger(D_RES, r, os.path.getmtime(os.path.join(D_RES, r, "plans.pkl")))
            for (sc, g, pl), q in plans.items():
                if sc == "BASE" and q.get("penalty", 0) <= 1e-6:
                    pts.append((float(q["raw_time"]), float(q["raw_cost"]), f"{r} · {tr('graine')} {g}"))
        if pts:
            nd = [a for a in pts if not any((b[0] <= a[0] and b[1] <= a[1]) and (b[0] < a[0] or b[1] < a[1])
                                           for b in pts)]
            fig.add_scatter(x=[a[0] for a in pts], y=[a[1] for a in pts], mode="markers", name=tr("Plans de base (toutes exécutions)"),
                            marker=dict(size=8, color="#9e9e9e", symbol="diamond"), text=[a[2] for a in pts],
                            hovertemplate="%{text}<br>T = %{x:.0f}<br>C = %{y:,.0f}<extra></extra>")
            nd = sorted(nd)
            fig.add_scatter(x=[a[0] for a in nd], y=[a[1] for a in nd], mode="lines+markers",
                            name=tr("Plans non dominés"), line=dict(color="#1f1f1f", width=1.5, dash="dot"),
                            marker=dict(size=9, color="#1f1f1f", symbol="diamond"), text=[a[2] for a in nd],
                            hovertemplate="%{text}<br>T = %{x:.0f}<br>C = %{y:,.0f}<extra></extra>")
        fig.update_layout(title=tr("Espace durée–coût : archives du GA et plans de base"), plot_bgcolor="white",
                          height=480, margin=dict(t=70, b=40, l=10, r=10),
                          xaxis_title=tr("Durée totale T (périodes)"), yaxis_title=tr("Coût total C ($)"), legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
        fig.update_xaxes(gridcolor=GRIS)
        fig.update_yaxes(gridcolor=GRIS)
        st.plotly_chart(fig, **PLEIN)
        st.caption(tr("Comme les figures 6.14 et 7.12. Pour tracer un front de Pareto (section 5.4), lancez dans "
                      "EXPLORE › « Lancer le modèle » les variantes « sous contrainte » avec plusieurs valeurs de ε entre les deux "
                      "extrêmes : chaque plan de base s'ajoute à ce graphique et la ligne relie les plans non dominés."))

    # 8. Enseignements ------------------------------------------------------------
    with onglets[7]:
        st.markdown(_enseignements(pa, ka, pb, kb))
        st.caption(tr("Texte généré automatiquement à partir des indicateurs, sur le modèle de la section 7.6.5 du "
                      "mémoire. À vérifier et à nuancer avant toute citation."))


def _ligne_crit(lieu, r, u, cp):
    if cp.max() <= 0:
        return None
    sat = int(np.sum(u >= cp - 1e-6) - np.sum(cp <= 0))
    taux = np.where(cp > 0, u / np.where(cp > 0, cp, 1), 0)
    actif = u > 0
    return {"Lieu": lieu, "Ressource": r, "Capacité": cp.max(), "Utilisation max (%)": round(100 * taux.max()),
            "Utilisation moyenne en activité (%)": round(100 * taux[actif].mean()) if actif.any() else 0,
            "Périodes saturées": max(0, sat)}


def _enseignements(pa, ka, pb, kb):
    KT, KC = "Durée totale T (périodes)", "Coût total C"

    def phrase(p, k):
        s = _esp(tr("- **{n}** : T = {t:.0f} périodes, C = {c:,.0f} $", n=p["_nom"], t=k[KT], c=k[KC]))
        fp = k.get("Fin de la production")
        if fp is not None and not np.isnan(fp):
            ratio = fp / max(1.0, k[KT])
            s += (tr(". La production se termine à t = {fp:.0f} ({r:.0f} % de T)", fp=fp, r=100 * ratio)
                  + (tr(" : l'usine n'est pas le goulot, la durée dépend surtout de la coordination "
                        "transport–montage.") if ratio < 0.5 else tr(" : la production pèse sur la durée totale.")))
        if "Marge minimale sur échéance" in k:
            s += tr(" Marge la plus faible sur une échéance : {m} périodes.", m=k["Marge minimale sur échéance"])
        return s

    lignes = [phrase(pa, ka)]
    if pb:
        lignes.append(phrase(pb, kb))
        dT = kb[KT] - ka[KT]
        dC = kb[KC] - ka[KC]
        rapide, lent = (pb, pa) if dT < 0 else (pa, pb)
        k_r, k_l = (kb, ka) if dT < 0 else (ka, kb)
        lignes.append("")
        if (dT < 0 < dC) or (dT > 0 > dC):
            lignes.append(_esp(tr(
                "- Les deux plans encadrent l'espace de décision : **{r}** est le scénario d'urgence "
                "({dt:.0f} périodes de moins), **{l}** le scénario économique ({dc:,.0f} $ de moins, soit "
                "{p:.1f} % du plus cher).", r=rapide["_nom"], dt=abs(dT), l=lent["_nom"], dc=abs(dC),
                p=100 * abs(dC) / max(k_r[KC], 1))))
            lignes.append(_esp(tr(
                "- L'écart de {dt:.0f} périodes délimite la **zone de négociation** du délai avec le client. "
                "Un plan intermédiaire s'obtient avec les variantes sous contrainte : « Min-coût sous délai » avec "
                "ε entre {t1:.0f} et {t2:.0f} périodes, ou « Min-durée sous budget » avec ε entre {c1:,.0f} et "
                "{c2:,.0f} $.", dt=abs(dT), t1=k_r[KT], t2=k_l[KT], c1=k_l[KC], c2=k_r[KC])))
        else:
            dom = pa if (dT >= 0 and dC >= 0) else pb
            lignes.append(tr("- Un des plans domine l'autre (plus court et moins cher) : **{n}**. "
                             "Vérifier les paramètres (graines, générations) avant de comparer.", n=dom["_nom"]))
        for lab in ("Stock sur site", "Stock usine", "Assemblage"):
            d = kb[lab] - ka[lab]
            if abs(d) > 0.05 * max(abs(dC), 1):
                lignes.append(_esp(tr("- Poste « {lab} » : {d:+,.0f} $ (B − A).", lab=tr(lab), d=d)))
    return "\n".join(lignes)
