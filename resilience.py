# -*- coding: utf-8 -*-
"""ANALYZE › Comparaison et résilience : comparer des exécutions (scénarios, plans, variantes de design) pour
tirer des conclusions sur la résilience de la chaîne d'approvisionnement hors site.

Pour chaque perturbation, trois plans calculés par le moteur :
  plan de base (B), plan existant décodé sous perturbation (S, « absorption ») et plan réoptimisé (A,
  « adaptation »). Indicateurs (sur la durée T, et de même sur le coût C) :
    perte sans replanification   = (T_S − T_B) / T_B
    perte avec replanification   = (T_A − T_B) / T_B
    récupération par replanif.   = (T_S − T_A) / (T_S − T_B)       (si T_S > T_B)
    performance retenue          = T_B / T_S  et  T_B / T_A         (1 = aucune perte)
  Classement : Absorbée (perte S ≤ seuil), Adaptée (récupération ≥ seuil), Partiellement adaptée,
  Vulnérable (aucune récupération ou plan infaisable). Seuils réglables.
Courbe de résilience : part des activités d'assemblage terminées au temps t pour B, S et A ; l'aire entre B
et la courbe perturbée mesure la perte de performance cumulée (triangle de résilience).
"""
import io
import json
import os
import pickle

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from lancement import ic95
from i18n import tr, langue, choix_memo

GRIS, TXT2 = "#e6e6e6", "#6b6b6b"
C_PLAN = {"base": "#8c8c8c", "sans_replanif": "#f47230", "avec_replanif": "#257de0"}
# couleurs des exécutions : distinctes du orange / bleu réservés à « sans » / « avec replanification »
CAT = ["#00b894", "#6a4ce2", "#f2a600", "#ee7fac", "#008a17", "#ec4647", "#5f6368"]
POSTES = [("Cout_assemblage", "Assemblage"), ("Cout_stock_usine", "Stock usine"), ("Cout_transport", "Transport"),
          ("Cout_stock_site", "Stock sur site"), ("Cout_retard", "Pénalités de retard")]
C_POSTE = ["#257de0", "#00b894", "#f2a600", "#6a4ce2", "#ec4647"]
CLASSES = [("Absorbée", "🟢"), ("Adaptée", "🔵"), ("Partiellement adaptée", "🟡"), ("Vulnérable", "🔴")]
NOM_OBJ = {"min_time": "Min-durée", "min_cost": "Min-coût"}


def _lp(k):
    return tr({"base": "Plan de base", "sans_replanif": "Sans replanification (absorption)",
               "avec_replanif": "Avec replanification (adaptation)"}.get(k, k))


def _money(v):
    return f"{v:+,.0f} $".replace(",", " ") if langue() != "en" else f"{'+' if v >= 0 else '-'}${abs(v):,.0f}"


def _pct(v, sig=True):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    s = f"{v:+.1f} %" if sig else f"{v:.0f} %"
    return s if langue() == "en" else s.replace(".", ",")


# ----------------------------------------------------------------------------
# Chargement
# ----------------------------------------------------------------------------
def executions(d_res):
    out = []
    if not os.path.isdir(d_res):
        return out
    for d in os.listdir(d_res):
        p = os.path.join(d_res, d)
        if os.path.exists(os.path.join(p, "resultats.xlsx")) and os.path.exists(os.path.join(p, "config.json")):
            out.append(d)
    return sorted(out, key=lambda d: os.path.getmtime(os.path.join(d_res, d)), reverse=True)


@st.cache_data(show_spinner=False)
def _lire(d_res, run, mtime):
    x = pd.read_excel(os.path.join(d_res, run, "resultats.xlsx"), sheet_name=None)
    cfg = json.load(open(os.path.join(d_res, run, "config.json"), encoding="utf-8"))
    return x, cfg


@st.cache_data(show_spinner=False)
def _plans(d_res, run, mtime):
    try:
        with open(os.path.join(d_res, run, "plans.pkl"), "rb") as fo:
            pl = pickle.load(fo)
        return {k: {"assembly": v.get("assembly") or [], "site_completion": v.get("site_completion") or {}}
                for k, v in pl.items()}
    except Exception:  # noqa: BLE001
        return {}


@st.cache_data(show_spinner=False)
def _delais(chemin, d_donnees):
    ch = chemin if os.path.exists(chemin) else os.path.join(d_donnees, os.path.basename(chemin))
    try:
        sp = pd.read_excel(ch, sheet_name="site_parameters")
        return dict(zip(sp["site"].astype(str), pd.to_numeric(sp["deadline"], errors="coerce")))
    except Exception:  # noqa: BLE001
        return {}


def _objectif(x, cfg):
    p = x.get("Parametres")
    if p is not None and "Objectif" in p and len(p):
        return str(p["Objectif"].iloc[0])
    return "min_cost" if "min_cost" in os.path.basename(cfg.get("modele", "")) else "min_time"


def etiquette(run, cfg, x):
    inst = os.path.splitext(os.path.basename(cfg.get("instance", "?")))[0]
    return f"{inst} · {tr(NOM_OBJ.get(_objectif(x, cfg), '?'))} · {run}"


def indicateurs(res, crit, seuil_abs, seuil_adapt, delais):
    """Une ligne par (scénario, graine) : pertes, récupération, classement, sites en retard."""
    col = "T_global_max" if crit == "T" else "C_total"
    base = res[res["Plan"] == "base"].set_index("Graine")
    fins = [c for c in res.columns if c.startswith("Fin_")]
    lignes = []
    for (sc, g), d in res[res["Plan"] != "base"].groupby(["Scenario", "Graine"], sort=False):
        if g not in base.index:
            continue
        b = base.loc[g]
        ps = d[d["Plan"] == "sans_replanif"]
        pa = d[d["Plan"] == "avec_replanif"]
        s = ps.iloc[0] if len(ps) else None
        a = pa.iloc[0] if len(pa) else None
        x0 = float(b[col])
        xs = float(s[col]) if s is not None and bool(s["Faisable"]) else np.nan
        xa = float(a[col]) if a is not None and bool(a["Faisable"]) else np.nan
        ls = 100 * (xs - x0) / x0 if x0 else np.nan
        la = 100 * (xa - x0) / x0 if x0 else np.nan
        rec = 100 * (xs - xa) / (xs - x0) if (not np.isnan(xs) and not np.isnan(xa) and xs - x0 > 1e-9) else np.nan
        rec = min(rec, 100.0) if not np.isnan(rec) else rec  # > 100 % : le plan réoptimisé bat le plan de base
        ok_s = s is not None and bool(s["Faisable"])
        ok_a = a is not None and bool(a["Faisable"])
        if ok_s and ls <= seuil_abs:
            cl = "Absorbée"
        elif ok_a and (not ok_s or (not np.isnan(rec) and rec >= seuil_adapt)):
            cl = "Adaptée"
        elif ok_a and not np.isnan(rec) and rec > 0:
            cl = "Partiellement adaptée"
        else:
            cl = "Vulnérable"

        def _retards(r):
            if r is None:
                return np.nan
            return int(sum(1 for c in fins if c[4:] in delais and pd.notna(r[c]) and r[c] > delais[c[4:]]))

        lig = {"Scenario": sc, "Graine": g, "base": x0, "sans": xs, "avec": xa, "perte_sans": ls, "perte_avec": la,
               "recuperation": rec, "perf_sans": x0 / xs if xs else np.nan, "perf_avec": x0 / xa if xa else np.nan,
               "faisable_sans": ok_s, "faisable_avec": ok_a, "classe": cl,
               "retards_base": _retards(b), "retards_sans": _retards(s), "retards_avec": _retards(a)}
        for c in fins:
            lig["d_" + c[4:] + "_sans"] = (s[c] - b[c]) if s is not None else np.nan
            lig["d_" + c[4:] + "_avec"] = (a[c] - b[c]) if a is not None else np.nan
        for k, _ in POSTES:
            if k in res:
                lig["dp_" + k + "_sans"] = (s[k] - b[k]) if s is not None else np.nan
                lig["dp_" + k + "_avec"] = (a[k] - b[k]) if a is not None else np.nan
        lignes.append(lig)
    return pd.DataFrame(lignes)


def agreger(ind):
    """Moyenne sur les graines ; classe = classe majoritaire (la plus défavorable en cas d'égalité)."""
    if ind.empty:
        return ind
    ordre = {c: i for i, (c, _) in enumerate(CLASSES)}
    num = ind.select_dtypes("number").columns.drop("Graine", errors="ignore")
    g = ind.groupby("Scenario", sort=False)
    out = g[list(num)].mean()
    out["n"] = g.size()
    out["min_sans"], out["max_sans"] = g["perte_sans"].min(), g["perte_sans"].max()
    out["min_avec"], out["max_avec"] = g["perte_avec"].min(), g["perte_avec"].max()
    out["ic_sans"], out["ic_avec"] = g["perte_sans"].agg(ic95), g["perte_avec"].agg(ic95)
    out["classe"] = g["classe"].agg(lambda s: sorted(s.value_counts().items(),
                                                     key=lambda kv: (-kv[1], -ordre[kv[0]]))[0][0])
    out["faisable_sans"] = g["faisable_sans"].mean()
    out["faisable_avec"] = g["faisable_avec"].mean()
    return out.reset_index()


# ----------------------------------------------------------------------------
# Courbe de résilience
# ----------------------------------------------------------------------------
def courbe(plan, site=None, t_max=None):
    a = pd.DataFrame(plan.get("assembly") or [])
    if a.empty:
        return np.array([]), np.array([])
    if site:
        a = a[a["Site"].astype(str) == site]
    fin = np.sort(pd.to_numeric(a["Finish"], errors="coerce").dropna().values)
    t_max = int(t_max or (fin.max() if len(fin) else 1))
    t = np.arange(0, t_max + 1)
    return t, 100.0 * np.searchsorted(fin, t, side="right") / max(1, len(fin))


# ----------------------------------------------------------------------------
# Conclusions
# ----------------------------------------------------------------------------
def conclusions(agg, crit, seuil_abs, seuil_adapt, ind, cfg, sites_moy, postes_moy):
    if agg.empty:
        return []
    L = []
    n = len(agg)
    nom_c = tr("durée") if crit == "T" else tr("coût")
    cpt = agg["classe"].value_counts()
    L.append(tr("**Absorption** : le plan de base absorbe {a} perturbation(s) sur {n} (perte de {c} ≤ {s} % sans "
                "replanifier).", a=int(cpt.get("Absorbée", 0)), n=n, c=nom_c, s=_pct(seuil_abs, False).replace(" %", "")))
    pire = agg.sort_values("perte_sans", ascending=False).iloc[0]
    L.append(tr("**Perturbation la plus pénalisante** : {sc} ({p} de {c} sans replanification, {q} avec).",
                sc=pire["Scenario"], p=_pct(pire["perte_sans"]), c=nom_c, q=_pct(pire["perte_avec"])))
    r = agg["recuperation"].dropna()
    if len(r):
        best = agg.loc[agg["recuperation"].idxmax()]
        L.append(tr("**Adaptation** : quand il y a une perte, la replanification en récupère en moyenne {m} ; elle est "
                    "la plus utile pour {sc} ({b} récupérés). {k} perturbation(s) adaptée(s) (≥ {s} %).",
                    m=_pct(r.mean(), False), sc=best["Scenario"], b=_pct(best["recuperation"], False),
                    k=int(cpt.get("Adaptée", 0)), s=int(seuil_adapt)))
    vul = agg[agg["classe"] == "Vulnérable"]["Scenario"].tolist()
    if vul:
        L.append(tr("**Vulnérabilités** : {l} — ni absorbées ni récupérées par la replanification ; ce sont les "
                    "leviers à renforcer en priorité (stocks tampons, capacité de réserve, fournisseurs ou "
                    "véhicules de secours).", l=", ".join(vul)))
    if sites_moy is not None and len(sites_moy):
        top = sites_moy.sort_values(ascending=False)
        top = top[top > 0].head(3)
        if len(top):
            L.append(tr("**Sites les plus exposés** (retard moyen de fin sans replanification) : {l}.",
                        l=", ".join(f"{s} (+{v:.1f})" if langue() == "en" else f"{s} (+{v:.1f})".replace(".", ",") for s, v in top.items())))
    if postes_moy is not None and len(postes_moy) and postes_moy.abs().sum() > 0:
        p = postes_moy.idxmax()
        L.append(tr("**Coûts** : sans replanification, la hausse de coût vient surtout du poste « {p} » "
                    "({v} en moyenne par perturbation).", p=tr(dict(POSTES).get(p, p)), v=_money(postes_moy.max())))
    ng = int(ind["Graine"].nunique()) if not ind.empty else 0
    L.append(tr("**Robustesse du constat** : {g} graine(s), GA {p}×{G}. Avec une seule graine ou un petit GA, "
                "les écarts de quelques % peuvent venir de l'aléa de l'algorithme : relancez avec plus de graines "
                "avant de conclure.", g=ng, p=cfg.get("population", "?"), G=cfg.get("generations", "?")))
    return L


# ----------------------------------------------------------------------------
# Graphiques
# ----------------------------------------------------------------------------
def _layout(fig, titre, h):
    fig.update_layout(title=titre, plot_bgcolor="white", height=h, margin=dict(t=70, b=40, l=10, r=10),
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0), bargap=0.3, bargroupgap=0.08)
    fig.update_xaxes(gridcolor=GRIS, zerolinecolor="#9a9a9a")
    fig.update_yaxes(gridcolor=GRIS, zerolinecolor="#9a9a9a")
    return fig


def fig_pertes(agg, nom_c):
    d = agg.sort_values("perte_sans")
    fig = go.Figure()
    for k, col, ic in (("sans_replanif", "perte_sans", "ic_sans"), ("avec_replanif", "perte_avec", "ic_avec")):
        err = None
        if (d["n"] > 1).any() and ic in d:
            err = dict(type="data", array=d[ic].fillna(0).values, color="#605e5c", thickness=1.2, width=4)
        fig.add_bar(y=d["Scenario"], x=d[col], name=_lp(k), orientation="h", marker_color=C_PLAN[k], error_x=err,
                    hovertemplate="%{y}<br>" + _lp(k) + " : %{x:+.2f} %<extra></extra>")
    _layout(fig, tr("Perte de {c} par perturbation, par rapport au plan de base (%)", c=nom_c),
            140 + 44 * len(d))
    fig.update_xaxes(ticksuffix=" %")
    return fig


def fig_carte(agg):
    fig = go.Figure()
    for _, r in agg.iterrows():
        if not (np.isnan(r["dT_s"]) or np.isnan(r["dT_a"])):
            fig.add_annotation(x=r["dT_a"], y=r["dC_a"], ax=r["dT_s"], ay=r["dC_s"], xref="x", yref="y",
                               axref="x", ayref="y", showarrow=True, arrowhead=2, arrowsize=1, arrowwidth=1.2,
                               arrowcolor="#9a9a9a")
    for k, sx in (("sans_replanif", "_s"), ("avec_replanif", "_a")):
        fig.add_scatter(x=agg["dT" + sx], y=agg["dC" + sx], mode="markers+text" if k == "sans_replanif" else "markers",
                        name=_lp(k), text=agg["Scenario"] if k == "sans_replanif" else None,
                        textposition="top center", textfont=dict(size=10, color=TXT2),
                        marker=dict(size=11, color=C_PLAN[k], line=dict(width=2, color="white")),
                        customdata=agg["Scenario"],
                        hovertemplate="%{customdata}<br>ΔT %{x:+.2f} % · ΔC %{y:+.2f} %<extra>" + _lp(k) + "</extra>")
    fig.add_scatter(x=[0], y=[0], mode="markers", name=_lp("base"),
                    marker=dict(size=12, color=C_PLAN["base"], symbol="diamond"), hoverinfo="skip")
    _layout(fig, tr("Carte de résilience : perte de durée × perte de coût (flèche = effet de la replanification)"), 560)
    fig.update_xaxes(title=tr("Perte de durée T (%)"), ticksuffix=" %")
    fig.update_yaxes(title=tr("Perte de coût C (%)"), ticksuffix=" %")
    return fig


def fig_courbes(series, titre):
    fig = go.Figure()
    t0, y0 = series[0][1], series[0][2]
    for k, t, y in series:
        ref = k == "base"  # plan de base = courbe de référence en pointillés, plus épaisse
        fig.add_scatter(x=t, y=y, name=_lp(k) + (" (" + tr("référence") + ")" if ref else ""), mode="lines",
                        line=dict(color="#605e5c" if ref else C_PLAN[k], width=2.5 if ref else 2, shape="hv",
                                  dash="dash" if ref else "solid"),
                        hovertemplate="t = %{x}<br>%{y:.1f} %<extra>" + _lp(k) + "</extra>")
        if len(t) and (np.asarray(y) >= 99.999).any():
            tf = float(np.asarray(t)[np.argmax(np.asarray(y) >= 99.999)])
            fig.add_vline(x=tf, line=dict(color="#605e5c" if ref else C_PLAN[k], width=1, dash="dot"),
                          annotation_text=("%s %g" % (tr("fin base") if ref else tr("fin"), tf)),
                          annotation_position="bottom right" if ref else "top left",
                          annotation_font=dict(size=10, color="#605e5c" if ref else C_PLAN[k]))
    if len(series) > 1:  # aire de perte (base − sans replanification)
        k, t, y = series[1]
        tm = max(len(t0), len(t))
        yb = np.concatenate([y0, np.full(tm - len(y0), 100.0)])
        yp = np.concatenate([y, np.full(tm - len(y), 100.0)])
        tt = np.arange(tm)
        fig.add_scatter(x=np.concatenate([tt, tt[::-1]]), y=np.concatenate([yb, yp[::-1]]), fill="toself",
                        fillcolor="rgba(244,114,48,0.18)", line=dict(width=0), name=tr("Perte de performance"),
                        hoverinfo="skip", showlegend=True)
    _layout(fig, titre, 430)
    fig.update_xaxes(title=tr("Période"))
    fig.update_yaxes(title=tr("Activités d'assemblage terminées (%)"), range=[0, 102], ticksuffix=" %")
    return fig


def fig_sites(agg, sites, suffixe):
    z = np.array([[agg.iloc[i].get(f"d_{s}_{suffixe}", np.nan) for s in sites] for i in range(len(agg))], float)
    m = np.nanmax(np.abs(z)) if np.isfinite(z).any() else 1
    fig = go.Figure(go.Heatmap(
        z=z, x=sites, y=agg["Scenario"], zmid=0, zmin=-m, zmax=m,
        colorscale=[[0, "#257de0"], [0.5, "#f2f2f2"], [1, "#e0452b"]], xgap=2, ygap=2,
        colorbar=dict(title=tr("Δ fin (pér.)")), hovertemplate="%{y} · %{x}<br>Δ %{z:+.1f}<extra></extra>",
        text=np.where(np.isfinite(z), np.round(z, 0).astype("object"), ""), texttemplate="%{text}",
        textfont=dict(size=10)))
    _layout(fig, tr("Décalage de la date de fin de chaque site (périodes) — {p}", p=_lp(
        "sans_replanif" if suffixe == "sans" else "avec_replanif")), 150 + 34 * len(agg))
    fig.update_yaxes(autorange="reversed")
    return fig


def fig_postes(agg, suffixe):
    d = agg.sort_values("Scenario")
    fig = go.Figure()
    for (k, lab), c in zip(POSTES, C_POSTE):
        col = f"dp_{k}_{suffixe}"
        if col in d:
            fig.add_bar(y=d["Scenario"], x=d[col], name=tr(lab), orientation="h", marker_color=c,
                        hovertemplate="%{y}<br>" + tr(lab) + " : %{x:+,.0f} $<extra></extra>")
    _layout(fig, tr("Écart de coût par poste par rapport au plan de base ($) — {p}", p=_lp(
        "sans_replanif" if suffixe == "sans" else "avec_replanif")), 150 + 40 * len(d))
    fig.update_layout(barmode="relative")
    return fig


def fig_runs(tab, nom_c):
    fig = make_subplots(rows=1, cols=2, subplot_titles=(_lp("sans_replanif"), _lp("avec_replanif")),
                        shared_yaxes=True, horizontal_spacing=0.04)
    for i, (lab, d) in enumerate(tab.groupby("run", sort=False)):
        for j, col in enumerate(("perte_sans", "perte_avec")):
            fig.add_bar(y=d["Scenario"], x=d[col], name=lab, orientation="h", marker_color=CAT[i % len(CAT)],
                        legendgroup=lab, showlegend=(j == 0), row=1, col=j + 1,
                        hovertemplate="%{y}<br>" + lab + " : %{x:+.2f} %<extra></extra>")
    n = tab["Scenario"].nunique()
    _layout(fig, tr("Perte de {c} par perturbation, par exécution / variante (%)", c=nom_c),
            170 + 30 * n * max(1, tab["run"].nunique()))
    fig.update_layout(barmode="group", legend=dict(y=-0.08, yanchor="top"))
    fig.update_xaxes(ticksuffix=" %")
    fig.update_yaxes(autorange="reversed")
    return fig


# ----------------------------------------------------------------------------
# Page
# ----------------------------------------------------------------------------
def onglet_monte_carlo(mc, scen, nom_c, PLEIN):
    """Distribution des pertes sur les scénarios tirés au hasard (bibliothèque de perturbations)."""
    st.caption(tr("Scénarios MC_… tirés dans la bibliothèque de perturbations : chaque tirage combine les "
                  "événements survenus selon leurs probabilités. Les pertes sont rapportées au plan de base."))
    q = lambda v, p: float(np.nanpercentile(v, p)) if np.isfinite(v).any() else float("nan")
    lignes = []
    for col, lab in (("perte_sans", _lp("sans_replanif")), ("perte_avec", _lp("avec_replanif"))):
        v = mc[col].astype(float).values
        if not np.isfinite(v).any():
            continue
        lignes.append({tr("Plan"): lab, tr("Tirages"): int(np.isfinite(v).sum()), tr("Moyenne"): np.nanmean(v),
                       "P50": q(v, 50), "P90": q(v, 90), "P95": q(v, 95), tr("Max"): np.nanmax(v),
                       tr("P(perte > 5 %)"): 100 * np.nanmean(v > 5), tr("P(perte > 10 %)"): 100 * np.nanmean(v > 10)})
    if not lignes:
        st.info(tr("Pas de perte calculable sur ces tirages."))
        return
    t = pd.DataFrame(lignes)
    fmt = {c: st.column_config.NumberColumn(format="%.1f %%") for c in t.columns if c not in (tr("Plan"), tr("Tirages"))}
    st.dataframe(t, hide_index=True, column_config=fmt, **PLEIN)
    fig = go.Figure()
    for col, k in (("perte_sans", "sans_replanif"), ("perte_avec", "avec_replanif")):
        v = mc[col].astype(float)
        if v.notna().any():
            fig.add_histogram(x=v, name=_lp(k), marker_color=C_PLAN[k], opacity=0.75, nbinsx=20,
                              hovertemplate="%{x}<br>%{y} " + tr("tirages") + "<extra></extra>")
    fig.update_layout(barmode="overlay")
    _layout(fig, tr("Distribution de la perte de {c} sur les tirages Monte-Carlo (%)", c=nom_c), 360)
    fig.update_xaxes(ticksuffix=" %")
    st.plotly_chart(fig, **PLEIN)
    if scen is not None and not scen.empty and "perturbation" in scen:
        sc = scen[scen["scenario"].astype(str).str.startswith("MC_")].copy()
        sc = sc[~((sc["perturbation"] == "deadline_shift") & (pd.to_numeric(sc["magnitude"], errors="coerce") == 0))]
        sc["evt"] = sc["perturbation"].astype(str) + " · " + sc["target"].astype(str).str.replace(r"^site\d+$", "site", regex=True)
        moy = mc.groupby("Scenario")["perte_sans"].mean()
        res = []
        for e, g in sc.groupby("evt"):
            avec_e = moy[moy.index.isin(g["scenario"])]
            sans_e = moy[~moy.index.isin(g["scenario"])]
            if len(avec_e):
                res.append({"evt": e, "n": len(avec_e), "avec": avec_e.mean(),
                            "sans": sans_e.mean() if len(sans_e) else np.nan})
        if res:
            r = pd.DataFrame(res)
            r["effet"] = r["avec"] - r["sans"]
            r = r.sort_values("effet")
            fig = go.Figure(go.Bar(y=r["evt"], x=r["effet"], orientation="h", marker_color=C_PLAN["sans_replanif"],
                                   customdata=r[["n", "avec", "sans"]].values,
                                   hovertemplate="%{y}<br>" + tr("présent dans {n} tirages").replace("{n}", "%{customdata[0]}")
                                   + "<br>" + tr("perte moyenne avec / sans l'événement") +
                                   " : %{customdata[1]:.1f} % / %{customdata[2]:.1f} %<extra></extra>"))
            _layout(fig, tr("Effet moyen de chaque événement sur la perte sans replanification (points de %)"),
                    140 + 34 * len(r))
            st.plotly_chart(fig, **PLEIN)
            st.caption(tr("Écart entre la perte moyenne des tirages où l'événement survient et celle des autres "
                          "tirages : une lecture descriptive, pas un effet causal isolé (les événements se cumulent)."))


def page_resilience(ctx):
    D_RES, D_DONNEES, PLEIN = ctx["D_RES"], ctx["D_DONNEES"], ctx["PLEIN"]
    st.header(tr("Comparaison et résilience"))
    st.caption(tr("Compare le plan de base, le plan existant sous perturbation (absorption) et le plan réoptimisé "
                  "(adaptation), pour une ou plusieurs exécutions (par ex. un modèle et sa variante de design), "
                  "et en tire des conclusions sur la résilience de la chaîne."))
    runs = [r for r in executions(D_RES)]
    avec_sc = []
    lus = {}
    for r in runs:
        x, cfg = _lire(D_RES, r, os.path.getmtime(os.path.join(D_RES, r, "resultats.xlsx")))
        lus[r] = (x, cfg)
        if "Resultats" in x and (x["Resultats"]["Plan"] != "base").any():
            avec_sc.append(r)
    if not avec_sc:
        st.info(tr("Aucune exécution avec des scénarios de perturbation. Définissez des scénarios dans BUILD › "
                   "« Scénarios de perturbation », puis lancez le modèle dans EXPLORE."))
        return
    lab = {r: etiquette(r, lus[r][1], lus[r][0]) for r in avec_sc}
    c1, c2 = st.columns([3, 1.2])
    defaut = st.session_state.get("res_runs") or avec_sc[:1]
    defaut = [r for r in defaut if r in avec_sc] or avec_sc[:1]
    choix = c1.multiselect(tr("Exécutions à comparer"), avec_sc, default=defaut, format_func=lab.get,
                           key=f"_res_runs_{langue()}")
    st.session_state["res_runs"] = choix
    crit = choix_memo(c2.radio, tr("Critère"), ["T", "C"], "res_crit",
                      format_func=lambda k: tr("Durée T") if k == "T" else tr("Coût C"), horizontal=True)
    if not choix:
        st.info(tr("Choisissez au moins une exécution."))
        return
    with st.expander(tr("Seuils de classement")):
        s1, s2 = st.columns(2)
        seuil_abs = s1.number_input(tr("Absorbée si la perte sans replanification ≤ (%)"), 0.0, 100.0,
                                    1.0, 0.5, key="res_sabs")
        seuil_adapt = s2.number_input(tr("Adaptée si la replanification récupère ≥ (%) de la perte"), 0.0, 100.0,
                                      50.0, 5.0, key="res_sad")
        st.caption(tr("Absorbée : le plan existant encaisse la perturbation. Adaptée : la replanification "
                      "récupère l'essentiel de la perte. Partiellement adaptée : elle en récupère une partie. "
                      "Vulnérable : aucune récupération, ou plan infaisable."))
    nom_c = tr("durée") if crit == "T" else tr("coût")

    blocs = {}
    for r in choix:
        x, cfg = lus[r]
        dl = _delais(cfg.get("instance", ""), D_DONNEES)
        ind = indicateurs(x["Resultats"], crit, seuil_abs, seuil_adapt, dl)
        indT = indicateurs(x["Resultats"], "T", seuil_abs, seuil_adapt, dl)
        indC = indicateurs(x["Resultats"], "C", seuil_abs, seuil_adapt, dl)
        agg = agreger(ind)
        if agg.empty:
            continue
        aT, aC = agreger(indT).set_index("Scenario"), agreger(indC).set_index("Scenario")
        agg["dT_s"] = agg["Scenario"].map(aT["perte_sans"])
        agg["dT_a"] = agg["Scenario"].map(aT["perte_avec"])
        agg["dC_s"] = agg["Scenario"].map(aC["perte_sans"])
        agg["dC_a"] = agg["Scenario"].map(aC["perte_avec"])
        blocs[r] = (x, cfg, ind, agg)
    if not blocs:
        st.info(tr("Les exécutions choisies n'ont pas de plan de base comparable."))
        return
    ref = choix[0] if choix[0] in blocs else next(iter(blocs))
    if len(blocs) > 1:
        ref = st.selectbox(tr("Exécution détaillée dans les onglets"), list(blocs), format_func=lab.get,
                           key=f"_res_ref_{langue()}")
    x, cfg, ind, agg = blocs[ref]
    with st.popover("📄 " + tr("Rapport en un clic (Word / PDF)")):
        from rapport import boutons_rapport
        boutons_rapport(D_RES, ref, D_DONNEES, cle="res_rap")
    fins = [c[4:] for c in x["Resultats"].columns if c.startswith("Fin_")]

    noms = ["Synthèse", "Pertes par perturbation", "Carte de résilience", "Courbe de résilience",
            "Sites exposés", "Coûts", "Comparer les exécutions", "Conclusions"]
    mc = ind[ind["Scenario"].astype(str).str.startswith("MC_")]
    if mc["Scenario"].nunique() >= 3:
        noms = noms + ["Monte-Carlo"]
    tabs = st.tabs([tr(n) for n in noms])
    if "Monte-Carlo" in noms:
        with tabs[-1]:
            onglet_monte_carlo(mc, x.get("Scenarios"), nom_c, PLEIN)

    sites_moy = pd.Series({s: agg[f"d_{s}_sans"].mean() for s in fins if f"d_{s}_sans" in agg})
    postes_moy = pd.Series({k: agg[f"dp_{k}_sans"].mean() for k, _ in POSTES if f"dp_{k}_sans" in agg})
    concl = conclusions(agg, crit, seuil_abs, seuil_adapt, ind, cfg, sites_moy, postes_moy)

    # 1. Synthèse ----------------------------------------------------------------
    with tabs[0]:
        k = st.columns(5)
        cpt = agg["classe"].value_counts()
        k[0].metric(tr("Perturbations testées"), len(agg), help=tr("{g} graine(s)", g=ind["Graine"].nunique()))
        k[1].metric(tr("Absorbées"), f"{int(cpt.get('Absorbée', 0))} / {len(agg)}")
        k[2].metric(tr("Perte moyenne sans replanif."), _pct(agg["perte_sans"].mean()))
        k[3].metric(tr("Perte moyenne avec replanif."), _pct(agg["perte_avec"].mean()))
        k[4].metric(tr("Récupération moyenne"), _pct(agg["recuperation"].mean(), False),
                    help=tr("Part de la perte (sans replanification) récupérée par la replanification."))
        t = pd.DataFrame({
            tr("Perturbation"): agg["Scenario"],
            tr("Classement"): [dict(CLASSES)[c] + " " + tr(c) for c in agg["classe"]],
            tr("Perte sans replanif."): agg["perte_sans"].map(_pct),
            tr("Perte avec replanif."): agg["perte_avec"].map(_pct),
            tr("Récupération"): agg["recuperation"].map(lambda v: _pct(v, False)),
            tr("Performance retenue (sans → avec)"): [
                ("—" if np.isnan(a) else f"{a:.3f}") + " → " + ("—" if np.isnan(b) else f"{b:.3f}")
                for a, b in zip(agg["perf_sans"], agg["perf_avec"])],
            tr("Sites en retard (base / sans / avec)"): [
                "/".join("—" if np.isnan(v) else f"{v:.0f}" for v in (a, b, c))
                for a, b, c in zip(agg["retards_base"], agg["retards_sans"], agg["retards_avec"])],
            tr("Faisable (sans / avec)"): [f"{a:.0%} / {b:.0%}" for a, b in zip(agg["faisable_sans"], agg["faisable_avec"])]})
        st.dataframe(t, hide_index=True, **PLEIN)
        st.caption(tr("Critère : {c}. Perte = écart au plan de base ; performance retenue = base ÷ perturbé (1 = "
                      "aucune perte). Récupération plafonnée à 100 % (au-delà, le plan réoptimisé fait mieux que le "
                      "plan de base, signe que le GA peut encore l'améliorer). Retard d'un site = fin après l'échéance "
                      "de site_parameters.", c=nom_c))
        for l in concl[:3]:
            st.markdown("- " + l)

    # 2. Pertes -------------------------------------------------------------------
    with tabs[1]:
        st.plotly_chart(fig_pertes(agg, nom_c), **PLEIN)
        st.caption(tr("Orange : on garde le plan existant (absorption). Bleu : on réoptimise (adaptation). L'écart "
                      "entre les deux barres est la valeur de la replanification. Traits : intervalle de confiance à 95 % entre graines."))

    # 3. Carte --------------------------------------------------------------------
    with tabs[2]:
        st.plotly_chart(fig_carte(agg), **PLEIN)
        st.caption(tr("Chaque perturbation est placée selon sa perte de durée et de coût. La flèche va du plan "
                      "existant au plan réoptimisé : vers le bas à gauche, la replanification améliore les deux ; "
                      "en diagonale, elle échange de la durée contre du coût."))

    # 4. Courbe -------------------------------------------------------------------
    with tabs[3]:
        plans = _plans(D_RES, ref, os.path.getmtime(os.path.join(D_RES, ref, "resultats.xlsx")))
        if not plans:
            st.info(tr("Plans détaillés absents pour cette exécution."))
        else:
            q1, q2, q3 = st.columns([2, 1, 1.4])
            sc = q1.selectbox(tr("Perturbation"), list(agg["Scenario"]), key="res_c_sc")
            gr = q2.selectbox(tr("Graine"), sorted(ind[ind["Scenario"] == sc]["Graine"].unique()), key="res_c_g")
            site = q3.selectbox(tr("Périmètre"), [""] + fins, key="res_c_site",
                                format_func=lambda s: s or tr("Tous les sites"))
            pb = plans.get(("BASE", gr, "base"))
            ser = []
            tmax = 0
            for k in ("base", "sans_replanif", "avec_replanif"):
                p = pb if k == "base" else plans.get((sc, gr, k))
                if p:
                    t, y = courbe(p, site or None)
                    if len(t):
                        ser.append((k, t, y))
                        tmax = max(tmax, int(t[-1]))
            if len(ser) >= 2:
                ser = [(k, *courbe(p, site or None, tmax)) for k, p in
                       (("base", pb), ("sans_replanif", plans.get((sc, gr, "sans_replanif"))),
                        ("avec_replanif", plans.get((sc, gr, "avec_replanif")))) if p]
                st.plotly_chart(fig_courbes(ser, tr("Courbe de résilience : avancement du montage — {sc}", sc=sc)),
                                **PLEIN)
                yb = ser[0][2]
                m = st.columns(len(ser) - 1)
                for col, (k, t, y) in zip(m, ser[1:]):
                    perte = float(np.clip(yb - y, 0, None).sum()) / 100
                    fin_b = float(t[np.argmax(yb >= 100)]) if (yb >= 100).any() else np.nan
                    fin_p = float(t[np.argmax(y >= 100)]) if (y >= 100).any() else np.nan
                    col.metric(tr("Perte cumulée — {p}", p=_lp(k)), f"{perte:,.1f}".replace(",", " "),
                               delta=tr("{d:+.0f} périodes à la fin", d=fin_p - fin_b) if not np.isnan(fin_p - fin_b)
                               else None, delta_color="inverse",
                               help=tr("Aire entre la courbe du plan de base et la courbe perturbée, en "
                                       "« activités-périodes » (1 = toutes les activités en retard d'une période)."))
                st.caption(tr("Triangle de résilience : la zone orange est la performance perdue quand on garde le "
                              "plan existant. Plus elle est petite et plus la courbe rejoint vite le plan de base, "
                              "plus la chaîne est résiliente."))
            else:
                st.info(tr("Plans insuffisants pour tracer la courbe."))

    # 5. Sites --------------------------------------------------------------------
    with tabs[4]:
        if fins:
            pl = choix_memo(st.radio, tr("Plan"), ["sans", "avec"], "res_site_pl", horizontal=True,
                            format_func=lambda k: _lp("sans_replanif" if k == "sans" else "avec_replanif"))
            st.plotly_chart(fig_sites(agg, fins, pl), **PLEIN)
            st.caption(tr("Rouge : le site finit plus tard qu'au plan de base ; bleu : plus tôt (moyenne sur les "
                          "graines). Les colonnes très rouges sont les sites où la perturbation se propage."))

    # 6. Coûts --------------------------------------------------------------------
    with tabs[5]:
        pl = choix_memo(st.radio, tr("Plan"), ["sans", "avec"], "res_cout_pl", horizontal=True,
                        format_func=lambda k: _lp("sans_replanif" if k == "sans" else "avec_replanif"))
        st.plotly_chart(fig_postes(agg, pl), **PLEIN)

    # 7. Comparer les exécutions -------------------------------------------------
    with tabs[6]:
        if len(blocs) < 2:
            st.info(tr("Sélectionnez au moins deux exécutions en haut de page (par ex. le modèle d'origine et sa "
                       "variante de design, lancés avec les mêmes scénarios) pour les comparer."))
        else:
            communs = set.intersection(*[set(b[3]["Scenario"]) for b in blocs.values()])
            rows, synth = [], []
            for r, (x_, cfg_, ind_, agg_) in blocs.items():
                a = agg_[agg_["Scenario"].isin(communs)].copy()
                a["run"] = lab[r]
                rows.append(a)
                b = x_["Resultats"][x_["Resultats"]["Plan"] == "base"]
                cc = a["classe"].value_counts()
                synth.append({tr("Exécution"): lab[r],
                              tr("Base : durée T"): b["T_global_max"].mean(),
                              tr("Base : coût C"): b["C_total"].mean(),
                              tr("Perte moy. sans replanif."): a["perte_sans"].mean(),
                              tr("Perte moy. avec replanif."): a["perte_avec"].mean(),
                              tr("Pire perte"): a["perte_sans"].max(),
                              tr("Absorbées"): int(cc.get("Absorbée", 0)),
                              tr("Vulnérables"): int(cc.get("Vulnérable", 0))})
            if not communs:
                st.warning(tr("Aucune perturbation commune aux exécutions choisies."))
            else:
                sy = pd.DataFrame(synth)
                fr_ = (lambda t: t) if langue() == "en" else (lambda t: t.replace(",", " ").replace(".", ","))
                st.dataframe(sy.style.format({tr("Base : durée T"): "{:.0f}",
                                              tr("Base : coût C"): lambda v: fr_(f"{v:,.0f}"),
                                              tr("Perte moy. sans replanif."): lambda v: _pct(v),
                                              tr("Perte moy. avec replanif."): lambda v: _pct(v),
                                              tr("Pire perte"): lambda v: _pct(v)}), hide_index=True, **PLEIN)
                st.plotly_chart(fig_runs(pd.concat(rows), nom_c), **PLEIN)
                best = sy.sort_values(tr("Perte moy. sans replanif.")).iloc[0]
                st.markdown("- " + tr("Sur {n} perturbation(s) communes, **{r}** est la plus robuste (perte moyenne "
                                      "sans replanification {p}).", n=len(communs), r=best[tr("Exécution")],
                                      p=_pct(best[tr("Perte moy. sans replanif.")])))
                best_a = sy.sort_values(tr("Perte moy. avec replanif.")).iloc[0]
                if best_a[tr("Exécution")] != best[tr("Exécution")]:
                    st.markdown("- " + tr("Avec replanification, c'est **{r}** qui perd le moins ({p}) : la variante "
                                          "la plus robuste n'est pas forcément la plus adaptable.",
                                          r=best_a[tr("Exécution")], p=_pct(best_a[tr("Perte moy. avec replanif.")])))
                pbase = sy.sort_values(tr("Base : durée T" if crit == "T" else "Base : coût C")).iloc[0]
                if pbase[tr("Exécution")] != best[tr("Exécution")]:
                    st.markdown("- " + tr("Compromis : **{r}** a le meilleur plan de base mais pas la meilleure "
                                          "robustesse — efficacité et résilience ne vont pas forcément ensemble.",
                                          r=pbase[tr("Exécution")]))

    # 8. Conclusions ---------------------------------------------------------------
    with tabs[7]:
        st.markdown(tr("Conclusions générées à partir des indicateurs (critère : {c}). Elles décrivent les résultats "
                       "obtenus ; leur portée dépend des scénarios testés et du nombre de graines.", c=nom_c))
        for l in concl:
            st.markdown("- " + l)
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            agg.to_excel(w, sheet_name="par_perturbation", index=False)
            ind.to_excel(w, sheet_name="par_graine", index=False)
            pd.DataFrame({"conclusion": concl}).to_excel(w, sheet_name="conclusions", index=False)
        d1, d2, _ = st.columns([1, 1, 2])
        d1.download_button(tr("Indicateurs (.xlsx)"), buf.getvalue(), file_name=f"resilience_{ref}.xlsx", **PLEIN)
        d2.download_button(tr("Conclusions (.md)"), ("# " + tr("Conclusions sur la résilience") + f" — {lab[ref]}\n\n"
                                                     + "\n".join("- " + l for l in concl)).encode("utf-8"),
                           file_name=f"conclusions_{ref}.md", **PLEIN)
