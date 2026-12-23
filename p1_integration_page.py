# -*- coding: utf-8 -*-
"""ANALYZE › Intégration (P1) : résultats de l'expérience P1 (planification intégrée vs découplée).

P1 (QR1) : les capacités de planification intégrée et de coordination améliorent l'intégration de la chaîne
d'approvisionnement hors site par la synchronisation des flux et la visibilité des interdépendances.
Calculs : integration_p1.py ; exécutions lancées depuis EXPLORE › Launch Pad (« Expérience P1 »).
"""
import io
import json
import os
import pickle

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import integration_p1 as P1
from i18n import tr, langue, choix_memo

C_TYPE = {"integre": "#257de0", "projet": "#f2a600", "sequentiel": "#ec4647", "hierarchique": "#6a4ce2",
          "hierarchique_jat": "#00b894"}
SITUATION = ["base", "sans_replanif"]  # plans comparés : plan de base et plan existant sous perturbation
VERD = [("non appuyée", "🔴"), ("non calculable", "⚪"), ("indicative", "⚪"), ("appuyée", "🟢"), ("nuancée", "🟡")]


def _np(k):
    return tr(P1.NOMS_PLANS.get(k, k))


def _num(v, d=1):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    s = f"{v:,.{d}f}".replace(",", " ")
    return s if langue() == "en" else s.replace(".", ",")


def executions_p1(d_res):
    out = []
    if not os.path.isdir(d_res):
        return out
    for d in os.listdir(d_res):
        if os.path.exists(os.path.join(d_res, d, "plans_p1.pkl")):
            out.append(d)
    return sorted(out, key=lambda d: os.path.getmtime(os.path.join(d_res, d)), reverse=True)


@st.cache_data(show_spinner=False)
def _lire(d_res, run, mtime):
    x = pd.read_excel(os.path.join(d_res, run, "resultats.xlsx"), sheet_name=["P1_Resultats", "P1_Parametres"])
    with open(os.path.join(d_res, run, "plans_p1.pkl"), "rb") as fo:
        pl = pickle.load(fo)
    courbes = {k: v.get("courbes") or {} for k, v in pl.items()}
    cfg = json.load(open(os.path.join(d_res, run, "config.json"), encoding="utf-8"))
    return x["P1_Resultats"], x["P1_Parametres"], courbes, cfg


def _badge(v):
    pastille = next((p for k, p in VERD if (v or "").startswith(k)), "⚪")
    return f"{pastille} **{tr(v)}**"


def _tableau_ic(t, col_m, lib):
    t = t.copy()
    t["Indicateur"] = t["Indicateur"].map(lambda c: tr(lib.get(c, c)))
    t[tr("Écart moyen (découplé − intégré)")] = t[col_m].map(_num)
    t["IC 95 %"] = [f"[{_num(a)} ; {_num(b)}]" for a, b in zip(t["IC_bas"], t["IC_haut"])]
    return t[["Indicateur", tr("Écart moyen (découplé − intégré)"), "IC 95 %", "n"]]


def _schema_mediation(med, m_lab, y_lab):
    """Triangle plan → synchronisation → performance avec a, b, c, c' (SVG)."""
    f = lambda v: _num(v, 2)
    return f"""<svg viewBox="0 0 640 210" style="width:100%;max-width:640px" font-family="sans-serif" font-size="13">
<defs><marker id="m1" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
<path d="M0 0L10 5L0 10z" fill="#888"/></marker></defs>
<rect x="10" y="140" width="170" height="50" rx="8" fill="none" stroke="#888"/>
<text x="95" y="162" text-anchor="middle" font-weight="600">{tr("Planification")}</text>
<text x="95" y="180" text-anchor="middle" font-size="11" fill="#777">{tr("découplée = 1, intégrée = 0")}</text>
<rect x="225" y="10" width="190" height="50" rx="8" fill="none" stroke="#257de0" stroke-width="2"/>
<text x="320" y="32" text-anchor="middle" font-weight="600">{tr("Synchronisation (M)")}</text>
<text x="320" y="50" text-anchor="middle" font-size="11" fill="#777">{m_lab[:34]}</text>
<rect x="460" y="140" width="170" height="50" rx="8" fill="none" stroke="#888"/>
<text x="545" y="162" text-anchor="middle" font-weight="600">{tr("Performance (Y)")}</text>
<text x="545" y="180" text-anchor="middle" font-size="11" fill="#777">{y_lab[:30]}</text>
<path d="M120 140L250 62" stroke="#888" fill="none" marker-end="url(#m1)"/>
<path d="M390 62L520 140" stroke="#888" fill="none" marker-end="url(#m1)"/>
<path d="M180 165H458" stroke="#888" fill="none" marker-end="url(#m1)"/>
<text x="150" y="92" text-anchor="end">a = {f(med['a'])}</text>
<text x="490" y="92">b = {f(med['b'])}</text>
<text x="320" y="158" text-anchor="middle">c = {f(med['c'])} · c' = {f(med['c_prime'])}</text>
</svg>"""


def page_p1(ctx):
    D_RES = ctx["D_RES"]
    st.header(tr("Intégration de la chaîne (P1)"))
    st.caption(tr("P1 (QR1) : les capacités de planification intégrée et de coordination améliorent l'intégration "
                  "de la chaîne d'approvisionnement hors site par la synchronisation des flux et la visibilité des "
                  "interdépendances. Le plan intégré multi-projets du modèle est comparé à une planification "
                  "projet par projet et à une planification hiérarchique (production → transport → montage)."))
    runs = executions_p1(D_RES)
    if not runs:
        st.info(tr("Aucune expérience P1. Lancez-en une dans EXPLORE › Launch Pad : cochez « Expérience P1 : "
                   "comparer les façons de planifier »."))
        return
    run = choix_memo(st.selectbox, tr("Expérience"), runs, "p1_run")
    df, par, courbes, cfg = _lire(D_RES, run, os.path.getmtime(os.path.join(D_RES, run, "resultats.xlsx")))
    sit = df[df["Plan"].isin(SITUATION)].copy()
    types = [t for t in P1.PLANS_P1 if t in set(sit["Planification"])]
    contrastes = [t for t in types if t != "integre"]
    n_sit = sit[["Scenario", "Graine"]].drop_duplicates().shape[0]
    st.caption(tr("Instance : {i} · {n} situations (plan de base et scénarios de perturbation × graines) · "
                  "budget : même population et mêmes générations pour chaque décideur.",
                  i=os.path.basename(cfg.get("instance", "?")), n=n_sit))
    if not contrastes:
        st.warning(tr("Cette expérience ne contient que le plan intégré."))
        return

    o = st.tabs(["✅ " + tr("Verdict"), "🔄 " + tr("Synchronisation"), "👁️ " + tr("Visibilité"),
                 "🧮 " + tr("Médiation"), "🗺️ " + tr("Conditions"), "📄 " + tr("Données")])

    # ---------------------------------------------------------------- Verdict
    with o[0]:
        st.markdown(tr("Chaque sous-hypothèse compare un plan découplé au plan intégré, situation par situation "
                       "(même scénario, même graine). Un écart positif signifie que le plan découplé fait moins "
                       "bien. Le verdict exige un IC 95 % qui exclut 0."))
        m_def, y_def = "Delai_usine_pose", "T_global_max"
        for ct in contrastes:
            st.subheader(_np(ct) + " " + tr("vs intégré"))
            va, ta = P1.verdict_h1a(sit, ct)
            vb, tb = P1.verdict_h1b(sit, ct)
            med = P1.mediation(sit, ct, m_def, y_def)
            med_c = P1.mediation(sit, ct, m_def, "C_total")
            vc = P1.verdict_h1c(med)
            vcc = P1.verdict_h1c(med_c)
            k1, k2, k3 = st.columns(3)
            k1.markdown(f"**H1a** · {tr('effet total')}<br>{_badge(va)}", unsafe_allow_html=True)
            k2.markdown(f"**H1b** · {tr('vers la synchronisation')}<br>{_badge(vb)}", unsafe_allow_html=True)
            k3.markdown(f"**H1c** · {tr('médiation')}<br>T : {_badge(vc)}<br>C : {_badge(vcc)}", unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            c1.caption(tr("H1a : performance (découplé − intégré)"))
            c1.dataframe(_tableau_ic(ta, "Ecart_moyen", P1.INDICATEURS_Y), hide_index=True, use_container_width=True)
            c2.caption(tr("H1b : désynchronisation (découplé − intégré ; taux JAT inversé)"))
            c2.dataframe(_tableau_ic(tb, "Desynchronisation_moyenne", P1.INDICATEURS_M), hide_index=True,
                         use_container_width=True)
            for m_, lab_ in ((med, "durée T"), (med_c, "coût C")):
                if m_:
                    st.caption(tr("H1c (délai usine → pose → {y}) : effet indirect a × b = {i} "
                                  "[{lo} ; {hi}], part médiée {p}.", y=tr(lab_),
                                  i=_num(m_["indirect"], 2), lo=_num(m_["ic_bas"], 2), hi=_num(m_["ic_haut"], 2),
                                  p=_num(100 * m_["part_mediee"], 0) + " %" if not pd.isna(m_["part_mediee"]) else "—"))
            st.caption(tr("Autres médiateurs et résultats : onglet Médiation."))
        st.info(tr("Portée : le modèle teste le mécanisme de P1 (une décision intégrée synchronise mieux les flux), "
                   "pas l'existence des capacités dans les organisations. Le plan intégré suppose une information "
                   "parfaite et un seul décideur : l'écart mesuré est un plafond."))

    # ---------------------------------------------------------- Synchronisation
    with o[1]:
        sc_list = list(dict.fromkeys(sit["Scenario"]))
        c1, c2 = st.columns(2)
        sc_ch = c1.selectbox(tr("Situation"), sc_list, key="p1_sync_sc")
        gr = c2.selectbox(tr("Graine"), sorted(sit["Graine"].unique()), key="p1_sync_g")
        plan_k = "base" if sc_ch == "BASE" else "sans_replanif"
        fig = go.Figure()
        for tp in types + (["hierarchique_jat"] if "hierarchique_jat" in set(sit["Planification"]) else []):
            cb = courbes.get((tp, sc_ch, gr, plan_k)) or {}
            if not cb:
                continue
            for k, dash, lab in (("usine", "dot", tr("disponibles à l'usine")), ("livre", "dash", tr("livrés")),
                                 ("pose", "solid", tr("posés"))):
                fig.add_scatter(x=cb["t"], y=cb[k], mode="lines", line=dict(color=C_TYPE[tp], dash=dash, width=2),
                                name=f"{_np(tp)} · {lab}", legendgroup=tp)
        fig.update_layout(height=430, margin=dict(l=10, r=10, t=30, b=10), xaxis_title=tr("Période"),
                          yaxis_title=tr("Modules cumulés"), legend=dict(font=dict(size=10)),
                          title=tr("Courbes cumulées : plus elles sont serrées, plus les flux sont synchronisés"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption(tr("L'écart horizontal entre « disponibles à l'usine » et « posés » est le délai usine → pose ; "
                      "l'aire entre « livrés » et « posés » est le stock sur les sites."))
        cols = [c for c in P1.INDICATEURS_M if c in sit]
        moy = sit.groupby("Planification")[cols].mean().reindex([t for t in C_TYPE if t in set(sit["Planification"])])
        moy.index = [_np(i) for i in moy.index]
        moy.columns = [tr(P1.INDICATEURS_M[c]) for c in cols]
        st.caption(tr("Moyennes sur toutes les situations"))
        st.dataframe(moy.round(2), use_container_width=True)

    # ---------------------------------------------------------------- Visibilité
    with o[2]:
        c1, c2 = st.columns(2)
        vis = sit.groupby("Planification")[["Interdependances_vues_%", "Conflits_sites_decales",
                                             "Conflits_glissement_total"]].mean()
        vis = vis.reindex([t for t in C_TYPE if t in vis.index])
        fig = go.Figure(go.Bar(x=[_np(i) for i in vis.index], y=vis["Interdependances_vues_%"],
                               marker_color=[C_TYPE[i] for i in vis.index],
                               text=[f"{v:.0f} %" for v in vis["Interdependances_vues_%"]], textposition="outside"))
        fig.update_layout(height=330, margin=dict(l=10, r=10, t=40, b=10), yaxis_range=[0, 110],
                          title=tr("Part des interdépendances prises en compte au moment du plan"))
        c1.plotly_chart(fig, use_container_width=True)
        r0 = sit.iloc[0]
        c1.caption(tr("Familles : production ↔ montage ({a}), transport ↔ montage ({b}) — un lien par couple site × "
                      "module ; partage de l'usine et des véhicules entre sites ({c} paires). Indicateur structurel, "
                      "fixé par la façon de planifier.", a=int(r0.get("Interd_production_montage", 0)),
                      b=int(r0.get("Interd_transport_montage", 0)), c=int(r0.get("Interd_partage_sites", 0))))
        c2.markdown("**" + tr("Conflits non anticipés") + "**")
        c2.markdown(tr("En projet par projet, chaque site croyait disposer seul de l'usine et des véhicules. En "
                       "moyenne, **{n}** sites finissent plus tard que leur plan local, pour un glissement cumulé "
                       "de **{g}** périodes.",
                       n=_num(vis["Conflits_sites_decales"].get("projet", np.nan), 1),
                       g=_num(vis["Conflits_glissement_total"].get("projet", np.nan), 0)))
        iso = sit[(sit["Planification"] == "projet") & (sit["Scenario"] == "BASE")]
        if "Isoles_T_successif" in iso and not iso.empty:
            c2.markdown("**" + tr("Plans isolés additionnés (comme le modèle exact de Y. Hamouda)") + "**")
            c2.dataframe(pd.DataFrame({
                tr("Indicateur"): [tr("Fin si les projets sont exécutés l'un après l'autre"),
                                   tr("Fin si exécutés en parallèle sans conflit"),
                                   tr("Fin réelle des plans locaux décodés ensemble"),
                                   tr("Somme des coûts des plans isolés"), tr("Coût réel décodé ensemble")],
                tr("Valeur (plan de base)"): [_num(iso["Isoles_T_successif"].mean(), 0),
                                               _num(iso["Isoles_T_parallele_sans_conflit"].mean(), 0),
                                               _num(iso["T_global_max"].mean(), 0),
                                               _num(iso["Isoles_C_somme"].mean(), 0), _num(iso["C_total"].mean(), 0)]}),
                hide_index=True, use_container_width=True)
            c2.caption(tr("Les plans isolés supposent l'usine et la flotte réservées à chaque site ; le décodage "
                          "conjoint montre ce qui arrive quand ils les partagent."))
        av = df[(df["Planification"] == "integre") & (df["Plan"] == "avec_replanif")]
        if not av.empty and "Delai_detection" in av:
            st.markdown("**" + tr("Délai de détection d'une perturbation (plan intégré)") + "**")
            b = df[(df["Planification"] == "integre") & (df["Plan"] == "base")].set_index("Graine")["T_global_max"]
            sans = df[(df["Planification"] == "integre") & (df["Plan"] == "sans_replanif")]
            pts = [av.assign(cle=av["Delai_detection"].astype(int).astype(str)),
                   sans.assign(cle=tr("jamais"))]
            d = pd.concat(pts)
            d["perte"] = 100 * (d["T_global_max"] - d["Graine"].map(b)) / d["Graine"].map(b)
            ordre = [str(x) for x in sorted(av["Delai_detection"].astype(int).unique())] + [tr("jamais")]
            g = d.groupby(["Scenario", "cle"])["perte"].mean().reset_index()
            fig = go.Figure()
            for s_ in g["Scenario"].unique():
                gs = g[g["Scenario"] == s_].set_index("cle").reindex(ordre)
                fig.add_scatter(x=ordre, y=gs["perte"], mode="lines+markers", name=str(s_))
            fig.update_layout(height=360, margin=dict(l=10, r=10, t=30, b=10),
                              xaxis_title=tr("Périodes entre le début de la perturbation et sa détection"),
                              yaxis_title=tr("Perte de durée vs plan de base (%)"))
            st.plotly_chart(fig, use_container_width=True)
            st.caption(tr("« jamais » = aucune replanification (le plan existant absorbe la perturbation). Une "
                          "courbe qui monte avec le délai montre la valeur de la visibilité."))

    # ---------------------------------------------------------------- Médiation
    with o[3]:
        c1, c2, c3 = st.columns(3)
        ct = c1.selectbox(tr("Contraste"), contrastes, format_func=lambda k: _np(k) + " " + tr("vs intégré"),
                          key="p1_med_ct")
        mc = c2.selectbox(tr("Médiateur M"), [c for c in P1.INDICATEURS_M if c in sit],
                          format_func=lambda c: tr(P1.INDICATEURS_M[c]), key="p1_med_m")
        yc = c3.selectbox(tr("Résultat Y"), [c for c in P1.INDICATEURS_Y if c in sit],
                          format_func=lambda c: tr(P1.INDICATEURS_Y[c]), key="p1_med_y")
        med = P1.mediation(sit, ct, mc, yc)
        if med is None:
            st.info(tr("Médiation non calculable (données manquantes ou plans infaisables)."))
        else:
            st.markdown(_schema_mediation(med, tr(P1.INDICATEURS_M[mc]), tr(P1.INDICATEURS_Y[yc])),
                        unsafe_allow_html=True)
            st.markdown(tr("Effet indirect a × b = **{i}** (IC bootstrap 95 % [{lo} ; {hi}], {n} situations) · "
                           "verdict H1c : {v}", i=_num(med["indirect"], 2), lo=_num(med["ic_bas"], 2),
                           hi=_num(med["ic_haut"], 2), n=med["n_situations"], v=_badge(P1.verdict_h1c(med))))
            st.caption(tr("a : effet de la planification découplée sur M ; b : effet de M sur Y à planification "
                          "égale ; c : effet total ; c' : effet direct (hors M). Effets fixes de situation. Dans un "
                          "modèle déterministe, cette médiation décompose le gain ; elle ne prouve pas une causalité "
                          "statistique."))
        tm = P1.test_mecanisme(sit, yc)
        if tm:
            st.markdown("**" + tr("Test de mécanisme") + "**")
            st.markdown(tr("Le plan hiérarchique avec seulement des livraisons juste-à-temps comble **{p}** de "
                           "l'écart avec le plan intégré sur « {y} » (écart moyen {e}, gain du JAT {g}, {n} "
                           "situations). Une part proche de 100 % désigne la synchronisation des livraisons comme le "
                           "canal ; une part faible ou négative indique que l'avantage vient d'ailleurs (production "
                           "tirée par les besoins, partage de l'usine entre sites).",
                           p=_num(100 * tm["part_comblee"], 0) + " %", y=tr(P1.INDICATEURS_Y[yc]),
                           e=_num(tm["ecart_moyen"], 1), g=_num(tm["gain_jat_moyen"], 1), n=tm["n"]))

    # ---------------------------------------------------------------- Conditions
    with o[4]:
        yc2 = st.radio(tr("Indicateur"), ["T_global_max", "C_total"], horizontal=True, key="p1_cond_y",
                       format_func=lambda c: tr(P1.INDICATEURS_Y[c]))
        fig = go.Figure()
        for ct in contrastes:
            a = sit[sit["Planification"] == ct].set_index(["Scenario", "Graine"])[yc2]
            b = sit[sit["Planification"] == "integre"].set_index(["Scenario", "Graine"])[yc2]
            g = (100 * (a - b) / b).groupby(level=0).mean()
            fig.add_bar(x=list(g.index), y=g.values, name=_np(ct), marker_color=C_TYPE[ct])
        fig.update_layout(barmode="group", height=400, margin=dict(l=10, r=10, t=30, b=10),
                          yaxis_title=tr("Surcroît vs plan intégré (%)"),
                          title=tr("Gain de l'intégration selon la situation"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption(tr("Une barre haute = l'intégration compte beaucoup dans cette situation. Comparez les "
                      "perturbations qui touchent le goulot (transport, montage) et les autres."))

    # ---------------------------------------------------------------- Données
    with o[5]:
        st.dataframe(df, use_container_width=True, height=360)
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            df.to_excel(w, sheet_name="P1_Resultats", index=False)
            par.to_excel(w, sheet_name="P1_Parametres", index=False)
            for ct in contrastes:
                P1.verdict_h1a(sit, ct)[1].to_excel(w, sheet_name=f"H1a_{ct}"[:31], index=False)
                P1.verdict_h1b(sit, ct)[1].to_excel(w, sheet_name=f"H1b_{ct}"[:31], index=False)
        st.download_button("⬇ " + tr("Exporter (Excel)"), buf.getvalue(), file_name=f"P1_{run}.xlsx",
                           key="p1_dl")
        st.caption(tr("Paramètres de l'expérience : ") + "; ".join(f"{k} = {v}" for k, v in par.iloc[0].items()))
