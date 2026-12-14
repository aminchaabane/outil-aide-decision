# -*- coding: utf-8 -*-
"""ANALYZE › Résultats du plan de base : tout ce que le modèle produit sans perturbation, au même endroit.

Synthèse (T, C, faisabilité, graines), coûts, sites et échéances, ordonnancement (Gantt), usine et transport,
ressources, courbe en S du budget, comparaison des plans de base de plusieurs exécutions, export Excel.
"""
import io
import json
import os
import pickle

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from i18n import tr, langue

GRIS = "#e6e6e6"
C_BASE = "#257de0"
POSTES = [("Cout_assemblage", "AssemblyCost", "Montage"), ("Cout_transport", "TransportCost", "Transport"),
          ("Cout_stock_site", "SiteStockCost", "Stock site"), ("Cout_stock_usine", "FactoryStockCost", "Stock usine"),
          ("Cout_retard", "DelayCost", "Pénalités de retard")]
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]


def _esp(txt):
    return txt if langue() == "en" else txt.replace(",", " ")


def _m(v):
    return _esp("{:,.0f}".format(v)) if v is not None and not pd.isna(v) else "—"


def _d(txt):
    return txt if langue() == "en" else txt.replace(".", ",")


def _df(plan, k):
    return pd.DataFrame((plan or {}).get(k) or [])


def _tri(x):
    return sorted(x, key=lambda s: (len(str(s)), str(s)))


def _serie(d, T):
    out = np.zeros(T)
    for k, v in (d or {}).items():
        k = int(k)
        if 1 <= k <= T:
            out[k - 1] = float(v)
    return out


def _ic95(x):
    import lancement as LC
    return LC.ic95(pd.Series(x).dropna())


def _excel(feuilles):
    b = io.BytesIO()
    with pd.ExcelWriter(b, engine="openpyxl") as w:
        for n, d in feuilles.items():
            d.to_excel(w, sheet_name=str(n)[:31], index=False)
    return b.getvalue()


def _executions(D_RES):
    if not os.path.isdir(D_RES):
        return []
    runs = [d for d in os.listdir(D_RES) if os.path.exists(os.path.join(D_RES, d, "resultats.xlsx"))
            and os.path.exists(os.path.join(D_RES, d, "plans.pkl"))]
    return sorted(runs, key=lambda d: os.path.getmtime(os.path.join(D_RES, d)), reverse=True)


@st.cache_data(show_spinner=False)
def _charger(dos, mtime):
    X = pd.read_excel(os.path.join(dos, "resultats.xlsx"), sheet_name=None)
    plans = pickle.load(open(os.path.join(dos, "plans.pkl"), "rb"))
    base = {k: v for k, v in plans.items() if k[0] == "BASE" and k[2] == "base"}
    return X, base


def _sp(cfg, D_DONNEES):
    try:
        ich = cfg.get("instance") or ""
        if not os.path.exists(ich):
            ich = os.path.join(D_DONNEES, os.path.basename(ich))
        return pd.read_excel(ich, sheet_name="site_parameters").set_index("site")
    except Exception:  # noqa: BLE001
        return pd.DataFrame()


# ----------------------------------------------------------------------------------------------------------
def _synthese(res_b, plan, gr, PLEIN):
    c = st.columns(5)
    T, C = float(plan.get("raw_time") or 0), float(plan.get("raw_cost") or 0)
    c[0].metric(tr("Durée totale T (périodes)"), "%.0f" % T, help=tr("Makespan : fin du dernier chantier."))
    c[1].metric(tr("Coût total C"), _m(C))
    c[2].metric(tr("Faisable"), tr("oui") if float(plan.get("penalty") or 0) <= 1e-6 else tr("non"),
                help=tr("Aucune contrainte violée (ressources, stocks, précédences, horizon)."))
    c[3].metric(tr("Voyages"), len(plan.get("transport") or []))
    c[4].metric(tr("Activités de montage"), len(plan.get("assembly") or []))

    costs = plan.get("costs") or {}
    vals = [(tr(l), float(costs.get(k2) or 0)) for _, k2, l in POSTES]
    tot = sum(v for _, v in vals) or 1.0
    fig = go.Figure()
    for i, (l, v) in enumerate(vals):
        fig.add_bar(y=[""], x=[v], name=l, orientation="h", marker_color=CAT[i],
                    marker_line=dict(color="white", width=2),
                    text=[_d("%.0f %%" % (100 * v / tot)) if v / tot > 0.04 else ""], textposition="inside",
                    hovertemplate=l + " : %{x:,.0f}<extra></extra>")
    fig.update_layout(barmode="stack", height=170, title=tr("Décomposition du coût du plan de base (graine {g})", g=gr),
                      margin=dict(t=40, b=10, l=10, r=10), plot_bgcolor="white", separators=", " if langue() != "en"
                      else ".,", legend=dict(orientation="h", y=-0.05, yanchor="top", traceorder="normal"))
    fig.update_xaxes(visible=False)
    st.plotly_chart(fig, **PLEIN)

    st.markdown("**" + tr("Plan de base par graine (réplications du GA)") + "**")
    cols = ["Graine", "Faisable", "T_global_max", "C_total"] + [p[0] for p in POSTES] + ["Nb_voyages"]
    t = res_b[[c_ for c_ in cols if c_ in res_b]].copy()
    noms = {"Graine": tr("Graine"), "Faisable": tr("Faisable"), "T_global_max": "T", "C_total": "C",
            "Nb_voyages": tr("Voyages")}
    noms.update({p[0]: tr(p[2]) for p in POSTES})
    t = t.rename(columns=noms)
    st.dataframe(t, hide_index=True, **PLEIN,
                 column_config={n: st.column_config.NumberColumn(format="%.0f") for n in t.columns
                                if n not in (tr("Graine"), tr("Faisable"))})
    if len(res_b) > 1:
        icT, icC = _ic95(res_b["T_global_max"]), _ic95(res_b["C_total"])
        st.caption(tr("Moyenne sur {n} graines : T = {t} ± {it} · C = {c} ± {ic} (IC 95 %, loi de Student). "
                      "L'écart entre graines mesure la variabilité du GA, pas une incertitude des données.",
                      n=len(res_b), t=_d("%.1f" % res_b["T_global_max"].mean()), it=_d("%.1f" % icT),
                      c=_m(res_b["C_total"].mean()), ic=_m(icC)))


def _sites(plan, sp, PLEIN):
    A, Tr = _df(plan, "assembly"), _df(plan, "transport")
    sc = plan.get("site_completion") or {}
    sites = _tri(sc)
    rows = []
    for s in sites:
        a = A[A["Site"] == s] if not A.empty else A
        t_ = Tr[Tr["Site"] == s] if not Tr.empty else Tr
        r = {tr("Site"): s, tr("Début du montage"): float(a["Start"].min()) if not a.empty else None,
             tr("Fin du montage"): float(sc[s]), tr("Activités"): len(a),
             tr("Coût de montage"): float(a["AssemblyCost"].sum()) if not a.empty else 0.0,
             tr("Voyages"): len(t_), tr("Modules livrés"): float(t_["Qty"].sum()) if not t_.empty else 0.0,
             tr("Coût de transport"): float(t_["TransportCost"].sum()) if not t_.empty else 0.0}
        if not sp.empty and s in sp.index:
            dl = float(sp.loc[s, "deadline"])
            r[tr("Échéance")] = dl
            r[tr("Marge (échéance − fin)")] = dl - float(sc[s])
        rows.append(r)
    tab = pd.DataFrame(rows)
    fig = go.Figure()
    deb = tab[tr("Début du montage")].fillna(0)
    fig.add_bar(y=tab[tr("Site")], x=tab[tr("Fin du montage")] - deb, base=deb, orientation="h",
                marker_color=C_BASE, name=tr("Montage (début → fin)"),
                hovertemplate="%{y} : %{base} → %{x}<extra></extra>")
    if tr("Échéance") in tab:
        fig.add_scatter(y=tab[tr("Site")], x=tab[tr("Échéance")], mode="markers", name=tr("Échéance"),
                        marker=dict(symbol="line-ns-open", size=18, color="#252423", line=dict(width=2)))
    fig.update_layout(title=tr("Fenêtre de montage par site et échéance"), height=140 + 32 * len(tab),
                      plot_bgcolor="white", margin=dict(t=50, b=30, l=10, r=10), barmode="overlay",
                      legend=dict(orientation="h", y=-0.12, yanchor="top"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(gridcolor=GRIS, title=tr("période"))
    st.plotly_chart(fig, **PLEIN)
    cfg = {c_: st.column_config.NumberColumn(format="%.0f") for c_ in tab.columns if c_ != tr("Site")}
    if tr("Marge (échéance − fin)") in tab:
        cfg[tr("Marge (échéance − fin)")] = st.column_config.NumberColumn(format="%+.0f")
        n_ret = int((tab[tr("Marge (échéance − fin)")] < 0).sum())
        st.caption(tr("{n} site(s) sur {s} finissent après leur échéance ; marge négative = retard pénalisé.",
                      n=n_ret, s=len(tab)))
    st.dataframe(tab, hide_index=True, column_config=cfg, **PLEIN)
    return tab


def _usine_transport(plan, PLEIN):
    P, Tr = _df(plan, "production"), _df(plan, "transport")
    c1, c2 = st.columns(2)
    if not P.empty:
        g = P.groupby("Module").agg(Qte=("Qty", "sum"), Lots=("Qty", "size"), Debut=("Start", "min"),
                                    Fin=("Finish", "max")).reset_index()
        g.columns = [tr("Module"), tr("Quantité"), tr("Lots"), tr("Début"), tr("Fin")]
        c1.markdown("**" + tr("Production en usine par module") + "**")
        c1.dataframe(g, hide_index=True, **PLEIN)
        c1.caption(tr("Fin de la production en usine : période {f}.", f=_d("%g" % float(P["Finish"].max()))))
    if not Tr.empty:
        Tr = Tr.copy()
        Tr["Type"] = Tr["Vehicle"].astype(str).str.replace(r"\d+$", "", regex=True).str.rstrip("_")
        g = Tr.groupby("Type").agg(V=("Vehicle", "nunique"), N=("Trip", "size"), Q=("Qty", "sum"),
                                   C=("TransportCost", "sum"),
                                   D=("Arrive", lambda s: float((s - Tr.loc[s.index, "Depart"]).mean()))).reset_index()
        g.columns = [tr("Type de véhicule"), tr("Véhicules utilisés"), tr("Voyages"), tr("Modules transportés"),
                     tr("Coût de transport"), tr("Durée moyenne d'un trajet")]
        c2.markdown("**" + tr("Transport par type de véhicule") + "**")
        c2.dataframe(g, hide_index=True, **PLEIN,
                     column_config={tr("Coût de transport"): st.column_config.NumberColumn(format="%.0f"),
                                    tr("Durée moyenne d'un trajet"): st.column_config.NumberColumn(format="%.1f")})
        T = int(max(Tr["Arrive"].max(), 1))
        t = np.arange(1, T + 1)
        fig = go.Figure()
        for i, (s, d) in enumerate(sorted(Tr.groupby("Site"), key=lambda x: (len(x[0]), x[0]))):
            cum = np.array([d.loc[d["Arrive"] <= k, "Qty"].sum() for k in t])
            fig.add_scatter(x=t, y=cum, mode="lines", name=s, line=dict(width=2, color=CAT[i % 8]),
                            hovertemplate=s + " · t=%{x} : %{y:.0f}<extra></extra>")
        fig.update_layout(title=tr("Modules livrés cumulés par site"), height=340, plot_bgcolor="white",
                          margin=dict(t=50, b=30, l=10, r=10))
        fig.update_xaxes(gridcolor=GRIS, title=tr("période"))
        fig.update_yaxes(gridcolor=GRIS)
        st.plotly_chart(fig, **PLEIN)


def _ressources(plan, PLEIN):
    T = int(np.ceil(float(plan.get("raw_time") or 1)))
    rows = []
    cap = plan.get("cap_renouv") or {}
    for r, u in (plan.get("prod_renew_used") or {}).items():
        uu, cp = _serie(u, T), _serie(cap.get(r, {}), T)
        rows.append((tr("Usine"), r, uu, cp))
    capm = plan.get("cap_montage") or {}
    for key, u in (plan.get("assembly_renew_used") or {}).items():
        site, r = key if isinstance(key, tuple) else (str(key), "")
        rows.append((site, r, _serie(u, T), np.full(T, float(capm.get(key, 0.0)))))
    lignes = []
    for lieu, r, uu, cp in rows:
        ok = cp > 0
        taux = np.where(ok, uu / np.where(ok, cp, 1), 0)
        act = uu > 0
        lignes.append({tr("Lieu"): lieu, tr("Ressource"): r, tr("Capacité"): float(cp.max()) if len(cp) else 0,
                       tr("Utilisation max (%)"): 100 * float(taux.max()) if len(taux) else 0,
                       tr("Utilisation moyenne quand active (%)"): 100 * float(taux[act].mean()) if act.any() else 0,
                       tr("Périodes saturées"): int((taux >= 1 - 1e-9).sum()),
                       tr("Périodes actives"): int(act.sum())})
    if lignes:
        t = pd.DataFrame(lignes).sort_values([tr("Périodes saturées"), tr("Utilisation max (%)")], ascending=False)
        pc = [tr("Utilisation max (%)"), tr("Utilisation moyenne quand active (%)")]
        st.markdown("**" + tr("Ressources renouvelables (usine et sites), les plus sollicitées d'abord") + "**")
        st.dataframe(t, hide_index=True, **PLEIN,
                     column_config={c_: st.column_config.ProgressColumn(c_, format="%d %%", min_value=0,
                                                                        max_value=100) for c_ in pc})
    nr = plan.get("prod_nonrenew_consumption") or {}
    if nr:
        ini, liv = plan.get("appro_initial") or {}, plan.get("appro_livraisons") or {}
        lnr = []
        for r, u in nr.items():
            conso = float(sum(u.values()))
            dispo = float(ini.get(r, 0)) + float(sum((liv.get(r) or {}).values()))
            lnr.append({tr("Matière"): r, tr("Consommée"): conso, tr("Disponible (stock initial + livraisons)"): dispo,
                        tr("Marge"): dispo - conso})
        st.markdown("**" + tr("Ressources non renouvelables (matières)") + "**")
        st.dataframe(pd.DataFrame(lnr), hide_index=True, **PLEIN,
                     column_config={c_: st.column_config.NumberColumn(format="%.0f")
                                    for c_ in (tr("Consommée"), tr("Disponible (stock initial + livraisons)"),
                                               tr("Marge"))})


def _courbe_s(plan, PLEIN):
    import evm
    R = evm.calculer(plan, plan, stock=True)
    t = R["t"]
    A = _df(plan, "assembly")
    fig = go.Figure()
    fig.add_scatter(x=t, y=R["VP"]["TOTAL"], mode="lines", name=tr("Coût cumulé prévu (VP)"),
                    line=dict(color=C_BASE, width=2), hovertemplate="t=%{x} : %{y:,.0f}<extra></extra>")
    fig.update_layout(title=tr("Courbe en S du budget du plan de base (montage + transport + stockage)"),
                      height=340, plot_bgcolor="white", margin=dict(t=50, b=30, l=10, r=10),
                      separators=", " if langue() != "en" else ".,")
    fig.update_xaxes(gridcolor=GRIS, title=tr("période"))
    fig.update_yaxes(gridcolor=GRIS, tickformat=",.0f")
    st.plotly_chart(fig, **PLEIN)
    if not A.empty:
        fin = np.array([(A["Finish"] <= k).mean() * 100 for k in t])
        fig = go.Figure(go.Scatter(x=t, y=fin, mode="lines", line=dict(color=C_BASE, width=2),
                                   hovertemplate="t=%{x} : %{y:.0f} %<extra></extra>"))
        fig.update_layout(title=tr("Activités de montage terminées (%)"), height=280, plot_bgcolor="white",
                          margin=dict(t=50, b=30, l=10, r=10))
        fig.update_xaxes(gridcolor=GRIS, title=tr("période"))
        fig.update_yaxes(gridcolor=GRIS, range=[0, 105])
        st.plotly_chart(fig, **PLEIN)
    st.caption(tr("Cette courbe sert de valeur planifiée (VP) pour l'analyse de la valeur acquise des scénarios "
                  "(Tables de résultats › Gantt › 💰 Valeur acquise). Le stockage, connu seulement en total, "
                  "est réparti selon un stock reconstitué (hypothèse)."))


def _comparer(runs, D_RES, PLEIN):
    st.caption(tr("Compare les plans de base de plusieurs exécutions (ex. min durée vs min coût, "
                  "instance d'origine vs variante de design, modes libres ou imposés)."))
    sel = st.multiselect(tr("Exécutions"), runs, default=runs[:2], key="pb_cmp")
    lignes = []
    for d in sel:
        try:
            Y = pd.read_excel(os.path.join(D_RES, d, "resultats.xlsx"), sheet_name=None)
        except Exception:  # noqa: BLE001
            continue
        pa, rb = Y["Parametres"].iloc[0], Y["Resultats"]
        rb = rb[rb["Plan"] == "base"]
        l_ = {tr("Exécution"): d, tr("Objectif"): pa.get("Objectif"), "Instance": pa.get("Instance"),
              tr("Graines"): len(rb), "T": rb["T_global_max"].mean(), "C": rb["C_total"].mean(),
              tr("Faisable"): 100 * rb["Faisable"].mean()}
        l_.update({tr(p[2]): rb[p[0]].mean() for p in POSTES if p[0] in rb})
        lignes.append(l_)
    if not lignes:
        return
    cmp_ = pd.DataFrame(lignes)
    st.dataframe(cmp_, hide_index=True, **PLEIN,
                 column_config={**{c_: st.column_config.NumberColumn(format="%.0f") for c_ in
                                   ["C"] + [tr(p[2]) for p in POSTES]},
                                "T": st.column_config.NumberColumn(format="%.1f"),
                                tr("Faisable"): st.column_config.NumberColumn(format="%.0f %%")})
    if len(cmp_) > 1:
        fig = go.Figure()
        for i, r in cmp_.iterrows():
            fig.add_scatter(x=[r["T"]], y=[r["C"]], mode="markers+text", text=[r[tr("Exécution")]],
                            textposition="top center", marker=dict(size=13, color=CAT[i % 8],
                                                                    line=dict(color="white", width=2)),
                            showlegend=False, hovertemplate="T=%{x:.1f} · C=%{y:,.0f}<extra></extra>")
        fig.update_layout(title=tr("Plans de base dans l'espace durée–coût"), height=380, plot_bgcolor="white",
                          margin=dict(t=50, b=30, l=10, r=10))
        fig.update_xaxes(gridcolor=GRIS, title="T")
        fig.update_yaxes(gridcolor=GRIS, title="C")
        st.plotly_chart(fig, **PLEIN)


# ----------------------------------------------------------------------------------------------------------
def page_base(ctx):
    D_RES, D_DONNEES, PLEIN, L_PLAN = ctx["D_RES"], ctx["D_DONNEES"], ctx["PLEIN"], ctx["L_PLAN"]
    st.header(tr("Résultats du plan de base"))
    st.caption(tr("Tout ce que le modèle produit sans perturbation : le plan optimisé sur les données nominales, "
                  "qui sert de référence aux scénarios."))
    runs = _executions(D_RES)
    if not runs:
        st.info(tr("Aucun résultat pour l'instant. Lancez le modèle dans EXPLORE › « Lancer le modèle »."))
        return
    defaut = st.session_state.get("execution")
    c1, c2 = st.columns([3, 1])
    run = c1.selectbox(tr("Exécution"), runs, index=runs.index(defaut) if defaut in runs else 0, key="pb_run")
    dos = os.path.join(D_RES, run)
    X, base = _charger(dos, os.path.getmtime(os.path.join(dos, "plans.pkl")))
    if not base:
        st.warning(tr("Cette exécution ne contient pas de plan de base."))
        return
    graines = sorted({k[1] for k in base})
    gr = c2.selectbox(tr("Graine"), graines, key="pb_gr")
    plan = base[("BASE", gr, "base")]
    try:
        cfg = json.load(open(os.path.join(dos, "config.json"), encoding="utf-8"))
    except Exception:  # noqa: BLE001
        cfg = {}
    sp = _sp(cfg, D_DONNEES)
    par = X["Parametres"].iloc[0] if "Parametres" in X else {}
    st.caption(tr("Instance {i} · objectif {o} · population {p}, {g} générations",
                  i=par.get("Instance", "?"), o=par.get("Objectif", "?"), p=par.get("Population", "?"),
                  g=par.get("Generations", "?")))
    res = X["Resultats"]
    res_b = res[res["Plan"] == "base"]

    o = st.tabs(["📋 " + tr("Synthèse"), "🏗️ " + tr("Sites et échéances"), "📅 " + tr("Ordonnancement (Gantt)"),
                 "🏭 " + tr("Usine et transport"), "⚙️ " + tr("Ressources"), "📈 " + tr("Courbe en S"),
                 "⚖️ " + tr("Comparer des plans de base"), "⬇️ " + tr("Exporter")])
    with o[0]:
        _synthese(res_b, plan, gr, PLEIN)
    with o[1]:
        tab_sites = _sites(plan, sp, PLEIN)
    with o[2]:
        from gantt import onglet_gantt
        onglet_gantt(base, sp, ("BASE", gr, "base"), L_PLAN)
    with o[3]:
        _usine_transport(plan, PLEIN)
    with o[4]:
        _ressources(plan, PLEIN)
    with o[5]:
        _courbe_s(plan, PLEIN)
    with o[6]:
        _comparer(runs, D_RES, PLEIN)
    with o[7]:
        costs = pd.DataFrame([{tr("Poste"): tr(l), tr("Coût"): float((plan.get("costs") or {}).get(k2) or 0)}
                              for _, k2, l in POSTES])
        feuilles = {tr("Synthèse"): res_b, tr("Coûts"): costs, tr("Sites"): tab_sites,
                    "Production": _df(plan, "production"), "Transport": _df(plan, "transport"),
                    tr("Montage"): _df(plan, "assembly")}
        st.download_button(tr("Télécharger les résultats du plan de base (Excel)"), _excel(feuilles),
                           file_name="plan_de_base_%s_g%s.xlsx" % (run, gr), key="pb_dl")
        st.caption(tr("Feuilles : synthèse par graine, coûts par poste, sites, production, transport, montage."))
