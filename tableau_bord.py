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
# Thème visuel (style Power BI / Tableau : cartes blanches, une seule palette)
# ----------------------------------------------------------------------------
FONT = "Segoe UI, Inter, Helvetica Neue, Helvetica, Arial, sans-serif"
TXT1, GRILLE, AXE = "#252423", "#edebe9", "#c8c6c4"
C_BON, C_MAUVAIS, C_NEUTRE = "#107c41", "#c4314b", "#605e5c"
C_ECH = "#252423"
CFG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "autoScale2d", "toggleSpikelines",
                                                        "hoverCompareCartesian", "hoverClosestCartesian"]}

CSS = """
<style>
.tb-band{background:linear-gradient(90deg,#1b2a41 0%,#24426b 100%);color:#fff;border-radius:10px;
 padding:14px 20px;margin:0 0 10px 0;display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}
.tb-band h2{color:#fff;font-size:1.35rem;margin:0;padding:0;font-weight:600;letter-spacing:.2px}
.tb-band .sous{font-size:.82rem;opacity:.85;margin-top:2px}
.tb-band .chips{display:flex;gap:8px;flex-wrap:wrap}
.tb-chip{display:inline-flex;align-items:center;gap:6px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.25);
 border-radius:14px;padding:3px 10px;font-size:.78rem;white-space:nowrap}
.tb-chip i{display:inline-block;width:9px;height:9px;border-radius:50%}
.tb-kpi{background:#fff;border:1px solid #e1dfdd;border-radius:8px;padding:10px 12px 8px 12px;
 box-shadow:0 1px 2px rgba(0,0,0,.06);height:100%;min-height:128px;position:relative;overflow:hidden}
.tb-kpi:before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:#257de0}
.tb-kpi .lab{font-size:.72rem;text-transform:uppercase;letter-spacing:.5px;color:#605e5c;font-weight:600;
 white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tb-kpi .val{font-size:1.55rem;font-weight:600;color:#252423;line-height:1.25;margin-top:2px;white-space:nowrap}
.tb-kpi .val small{font-size:.8rem;color:#605e5c;font-weight:400}
.tb-kpi .dl{font-size:.76rem;margin-top:1px;color:#605e5c;line-height:1.3}
.tb-kpi .dl b.bon{color:#107c41}.tb-kpi .dl b.mauvais{color:#c4314b}.tb-kpi .dl b.neutre{color:#605e5c}
.tb-kpi svg{display:block;margin-top:4px}
.tb-filtre{font-size:.8rem;color:#605e5c;margin:-4px 0 6px 2px}
.tb-filtre b{color:#252423}
.tb-sect{font-size:.78rem;text-transform:uppercase;letter-spacing:.6px;color:#605e5c;font-weight:600;margin:4px 0 2px 2px}
div[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.06);border-radius:8px}
</style>
"""


def _style(fig, titre, hauteur, legende=True):
    fig.update_layout(
        title=dict(text=f"<b>{titre}</b>", x=0.0, xanchor="left", y=1.0, yref="container", yanchor="top",
                   pad=dict(t=10, l=4), font=dict(size=14, color=TXT1, family=FONT)),
        font=dict(family=FONT, size=12, color=C_NEUTRE), plot_bgcolor="white", paper_bgcolor="white",
        height=hauteur, margin=dict(t=72 if legende else 44, b=36, l=8, r=12),
        showlegend=legende, legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, font=dict(size=11),
                                        bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor="white", bordercolor=AXE, font=dict(size=12, family=FONT, color=TXT1)),
        bargap=0.32, bargroupgap=0.1)
    try:
        fig.update_layout(barcornerradius=4)
    except ValueError:
        pass
    fig.update_xaxes(gridcolor=GRILLE, zeroline=False, linecolor=AXE, showline=True, ticks="",
                     title_font=dict(size=11))
    fig.update_yaxes(gridcolor=GRILLE, zeroline=False, ticks="", title_font=dict(size=11))
    return fig


def _graph(fig, ctx_plein, key=None, **kw):
    """Graphique dans une carte blanche à bordure."""
    with st.container(border=True):
        return st.plotly_chart(fig, config=CFG, key=key, **ctx_plein, **kw)


def _barres(cats, series, titre, hauteur=None, fmt=",.0f"):
    fig = go.Figure()
    for nom, vals, col in series:
        fig.add_bar(y=cats, x=vals, name=nom, orientation="h", marker_color=col,
                    hovertemplate="%{y} : %{x:" + fmt + "}<extra>" + nom + "</extra>")
    _style(fig, titre, hauteur or (120 + 30 * len(cats) * max(1, len(series))))
    fig.update_layout(barmode="group")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def _plans(pa, pb):
    return [(pa, C_A)] + ([(pb, C_B)] if pb else [])


def _ab(col):
    return "A" if col == C_A else "B"


# ----------------------------------------------------------------------------
# Filtres croisés (sites × fenêtre de périodes)
# ----------------------------------------------------------------------------
def _filtrer(p, sites, t0, t1):
    """Tables du plan restreintes au périmètre : sites choisis et fenêtre [t0, t1]."""
    P, Tr, A = (pd.DataFrame(p.get(k) or []) for k in ("production", "transport", "assembly"))
    if not P.empty:
        P = P[(P["Start"] <= t1) & (P["Finish"] >= t0)]
    if not Tr.empty:
        Tr = Tr[Tr["Site"].astype(str).isin(sites) & (Tr["Depart"] <= t1) & (Tr["Arrive"] >= t0)]
    if not A.empty:
        A = A[A["Site"].astype(str).isin(sites) & (A["Start"] <= t1) & (A["Finish"] >= t0)]
    return P, Tr, A


def _par_periode(df, col_t, T, val=None):
    a = np.zeros(int(T) + 1)
    if df is not None and not df.empty:
        tt = np.clip(np.ceil(df[col_t].astype(float)).astype(int), 0, int(T))
        np.add.at(a, tt, df[val].astype(float).values if val else 1.0)
    return a


def _courbe_s(p, sites, T):
    """% des activités de montage (sites choisis) terminées à chaque période 0..T."""
    A = pd.DataFrame(p.get("assembly") or [])
    if A.empty:
        return np.zeros(int(T) + 1)
    A = A[A["Site"].astype(str).isin(sites)]
    if A.empty:
        return np.zeros(int(T) + 1)
    c = np.cumsum(_par_periode(A, "Finish", T))
    return 100 * c / len(A)


def _spark(series, couleurs, larg=150, haut=30):
    """Mini-courbe SVG (sparkline) ; series = liste de tableaux, même échelle."""
    vals = [np.asarray(s, dtype=float) for s in series if s is not None and len(s) > 1]
    if not vals:
        return ""
    vmax = max(float(np.nanmax(v)) for v in vals) or 1.0
    vmin = min(0.0, min(float(np.nanmin(v)) for v in vals))
    traits = []
    for v, c in zip(vals, couleurs):
        n = len(v)
        pts = " ".join(f"{larg * i / (n - 1):.1f},{haut - 2 - (haut - 4) * (x - vmin) / (vmax - vmin or 1):.1f}"
                       for i, x in enumerate(v))
        traits.append(f'<polyline fill="none" stroke="{c}" stroke-width="1.6" stroke-linejoin="round" '
                      f'points="{pts}"/>')
    return (f'<svg width="100%" height="{haut}" viewBox="0 0 {larg} {haut}" preserveAspectRatio="none">'
            + "".join(reversed(traits)) + "</svg>")


def _court(v):
    """Montant abrégé : 3,64 M$ / $3.64M."""
    v = float(v or 0)
    for div, suf in ((1e9, "G" if langue() == "fr" else "B"), (1e6, "M"), (1e3, "k")):
        if abs(v) >= div:
            x = f"{v / div:.3g}"
            return f"${x}{suf}" if langue() == "en" else f"{x.replace('.', ',')} {suf}$"
    return f"${v:.0f}" if langue() == "en" else f"{v:.0f} $"


def _tuile(lab, val, delta_html="", spark="", couleur=C_A):
    return (f'<div class="tb-kpi"><div class="lab" title="{lab}">{lab}</div>'
            f'<div class="val">{val}</div><div class="dl">{delta_html or "&nbsp;"}</div>{spark}</div>')


def _delta(a, b, moins_bon=True, unite="%"):
    """Écart B vs A avec flèche et couleur d'état (plus bas = meilleur par défaut)."""
    if b is None or a is None or (isinstance(a, float) and np.isnan(a)) or (isinstance(b, float) and np.isnan(b)):
        return ""
    if unite == "%":
        if not a:
            return ""
        d = 100 * (b - a) / abs(a)
        txt = f"{d:+.1f}%" if langue() == "en" else f"{d:+.1f} %".replace(".", ",")
    else:
        d = b - a
        txt = _esp(f"{d:+,.0f}")
    if abs(d) < 1e-9:
        cl, fl = "neutre", "▬"
    else:
        mieux = (d < 0) if moins_bon else (d > 0)
        cl, fl = ("bon" if mieux else "mauvais"), ("▼" if d < 0 else "▲")
    return f'<b class="{cl}">{fl} {txt}</b> ' + tr("B vs A")


def _memo_widget(fn, label, memo, defaut, **kw):
    """Widget (multiselect, slider) dont le libellé suit la langue sans perdre la valeur."""
    cle = f"_{memo}_{langue()}"
    if cle not in st.session_state:
        st.session_state[cle] = st.session_state.get(memo, defaut)
    v = fn(label, key=cle, **kw)
    st.session_state[memo] = v
    return v


def _sel_graph(cle):
    """Sites sélectionnés par clic dans le graphique « Fin du montage » (filtre croisé)."""
    ev = st.session_state.get(cle)
    if not ev:
        return []
    sel = ev.get("selection") if isinstance(ev, dict) else getattr(ev, "selection", None)
    pts = (sel.get("points") if isinstance(sel, dict) else getattr(sel, "points", None)) or []
    out = []
    for pt in pts:
        cd = pt.get("customdata")
        s_ = cd[0] if isinstance(cd, (list, tuple)) else cd
        if s_ is not None and str(s_) not in out:
            out.append(str(s_))
    return out


# ----------------------------------------------------------------------------
# Page
# ----------------------------------------------------------------------------
def page_tableau(ctx):
    D_RES, D_DONNEES, PLEIN = ctx["D_RES"], ctx["D_DONNEES"], ctx["PLEIN"]
    st.markdown(CSS, unsafe_allow_html=True)
    runs = _executions(D_RES)
    if not runs:
        st.header(tr("Tableau de bord"))
        st.info(tr("Aucun plan calculé. Lancez le modèle dans EXPLORE › « Lancer le modèle » (idéalement une fois en Min-coût et une "
                   "fois en Min-durée)."))
        return
    bandeau = st.empty()

    # --- plans comparés (volet repliable) --------------------------------------
    with st.expander("⚙️ " + tr("Plans comparés (A et B)"), expanded=False):
        st.markdown('<div class="tb-sect">' + tr("Plan A") + "</div>", unsafe_allow_html=True)
        pa = _choisir(D_RES, runs, "tbA", defaut_obj="min_cost")
        st.markdown('<div class="tb-sect">' + tr("Plan B (comparaison, facultatif)") + "</div>", unsafe_allow_html=True)
        pb = _choisir(D_RES, runs, "tbB", defaut_obj="min_time", optionnel=True)
        st.caption(tr("Par défaut : A = dernière exécution Min-coût, B = dernière exécution Min-durée, comme dans le mémoire."))
    if pb and pb["_run"] == pa["_run"] and pb["_nom"] == pa["_nom"]:
        pb = None
    fa = _inst(pa, D_DONNEES)
    ka = indicateurs(pa, fa)
    kb = indicateurs(pb, _inst(pb, D_DONNEES)) if pb else None
    sp = fa.get("site_parameters")
    dl = sp.assign(site=sp["site"].astype(str)).set_index("site")["deadline"] if sp is not None else pd.Series(dtype=float)
    tous = sorted({str(s_) for p, _ in _plans(pa, pb) for s_ in (p.get("site_completion") or {})} | set(dl.index),
                  key=lambda x: (len(x), x))
    Tmax = int(np.ceil(max(p["raw_time"] for p, _ in _plans(pa, pb))))

    # --- segments (slicers) ------------------------------------------------------
    for k_ in [k_ for k_ in st.session_state if k_.startswith("_tb_sites_")] + ["tb_sites"]:
        if k_ in st.session_state:
            st.session_state[k_] = [s_ for s_ in st.session_state[k_] if s_ in tous]
    for k_ in [k_ for k_ in st.session_state if k_.startswith("_tb_fen_")] + ["tb_fen"]:
        if k_ in st.session_state:
            a_, b_ = st.session_state[k_]
            st.session_state[k_] = (max(1, min(a_, Tmax)), max(1, min(b_, Tmax))) if b_ <= Tmax else (min(a_, Tmax), Tmax)
    c1, c2, c3 = st.columns([5, 5, 1.3])
    with c1:
        sites_ms = _memo_widget(st.multiselect, "📍 " + tr("Sites"), "tb_sites", [], options=tous,
                                placeholder=tr("Tous les sites"))
    with c2:
        fen = _memo_widget(st.slider, "🕒 " + tr("Fenêtre de périodes"), "tb_fen", (1, Tmax), min_value=1,
                           max_value=max(Tmax, 2))
    with c3:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if st.button("↺ " + tr("Effacer"), key="tb_raz", help=tr("Réinitialiser les filtres")):
            for k_ in list(st.session_state):
                if k_.startswith(("_tb_sites_", "_tb_fen_", "tb_xsel")) or k_ in ("tb_sites", "tb_fen"):
                    del st.session_state[k_]
            st.rerun()
    t0, t1 = int(min(fen[0], Tmax)), int(min(fen[1], Tmax))
    sel_graph = [s_ for s_ in _sel_graph("tb_xsel") if s_ in tous]
    sites = [s_ for s_ in (sites_ms or tous) if not sel_graph or s_ in sel_graph]
    filtre_sites = len(sites) < len(tous)
    filtre_t = (t0, t1) != (1, Tmax)
    resume = []
    if sel_graph:
        resume.append(tr("filtre croisé (clic sur un graphique) : <b>{s}</b> — double-cliquez sur le graphique "
                         "pour l'effacer", s=", ".join(sel_graph)))
    resume.append(tr("périmètre : <b>{n} / {N}</b> sites · périodes <b>{a} → {b}</b>", n=len(sites), N=len(tous),
                     a=t0, b=t1))
    st.markdown('<div class="tb-filtre">🔎 ' + " · ".join(resume) + "</div>", unsafe_allow_html=True)

    # --- bandeau d'en-tête -------------------------------------------------------
    chips = "".join(f'<span class="tb-chip"><i style="background:{col}"></i><b>{_ab(col)}</b>&nbsp;{p["_nom"]} · <span style="opacity:.75">{p["_run"]}</span></span>'
                    for p, col in _plans(pa, pb))
    bandeau.markdown(
        f'<div class="tb-band"><div><h2>📈 {tr("Tableau de bord")}</h2><div class="sous">'
        + tr("Chaîne usine → transport → chantiers · instance {i}",
             i=os.path.basename(str(pa["_cfg"].get("instance", "")))) + f'</div></div><div class="chips">{chips}</div></div>',
        unsafe_allow_html=True)

    # --- données filtrées --------------------------------------------------------
    F = {}
    for p, col in _plans(pa, pb):
        P, Tr, A = _filtrer(p, sites, t0, t1)
        F[_ab(col)] = dict(P=P, Tr=Tr, A=A, p=p, col=col,
                           cout=(A["AssemblyCost"].sum() if "AssemblyCost" in A else 0.0)
                           + (Tr["TransportCost"].sum() if "TransportCost" in Tr else 0.0))

    def _retards(p):
        sc = p.get("site_completion") or {}
        m = {s_: dl.get(s_) - sc[s_] for s_ in sites if s_ in sc and s_ in dl.index}
        return sum(1 for v in m.values() if v < 0), (min(m.values()) if m else np.nan), len(m)

    # --- tuiles d'indicateurs ----------------------------------------------------
    cols_sp = [C_A] + ([C_B] if pb else [])
    def _cum_cout(f):
        a = _par_periode(f["A"], "Finish", Tmax, "AssemblyCost") + _par_periode(f["Tr"], "Depart", Tmax, "TransportCost")
        return np.cumsum(a)[t0:t1 + 1]

    fA, fB = F["A"], F.get("B")
    rA, rB = _retards(pa), (_retards(pb) if pb else None)
    tuiles = [
        (tr("Coût total C"), _money(ka["Coût total C"]),
         _delta(ka["Coût total C"], kb["Coût total C"]) if kb else tr("projet entier"),
         _spark([np.cumsum(_par_periode(pd.DataFrame(p.get("assembly") or []), "Finish", Tmax, "AssemblyCost")
                           + _par_periode(pd.DataFrame(p.get("transport") or []), "Depart", Tmax, "TransportCost"))
                 for p, _ in _plans(pa, pb)], cols_sp)),
        (tr("Durée totale T"), f'{ka["Durée totale T (périodes)"]:.0f} <small>{tr("pér.")}</small>',
         _delta(ka["Durée totale T (périodes)"], kb["Durée totale T (périodes)"]) if kb else tr("projet entier"),
         _spark([_courbe_s(p, tous, Tmax) for p, _ in _plans(pa, pb)], cols_sp)),
        (tr("Sites en retard"), f'{rA[0]} <small>/ {rA[2]}' + (f' · B {rB[0]}' if pb else "") + '</small>',
         tr("marge min.") + " : " + " · ".join(f"{k_} {r_[1]:+.0f}" for k_, r_ in (("A", rA), ("B", rB))
                                               if r_ and not np.isnan(r_[1])), ""),
        (tr("Coût filtré"), _money(fA["cout"]),
         _delta(fA["cout"], fB["cout"]) if fB else tr("montage + transport"),
         _spark([_cum_cout(f) for f in (fA, fB) if f], cols_sp)),
        (tr("Voyages (filtre)"), _esp(f'{len(fA["Tr"]):,}'),
         _delta(len(fA["Tr"]), len(fB["Tr"])) if fB else tr("chargements par module"),
         _spark([_par_periode(f["Tr"], "Depart", Tmax)[t0:t1 + 1] for f in (fA, fB) if f], cols_sp)),
        (tr("Lots (fenêtre)"), _esp(f'{len(fA["P"]):,}'),
         (_delta(len(fA["P"]), len(fB["P"])) if fB else "") + ("" if fB else tr("fin à t = {t:.0f}", t=ka["Fin de la production"])),
         _spark([_par_periode(f["P"], "Finish", Tmax)[t0:t1 + 1] for f in (fA, fB) if f], cols_sp)),
    ]
    for col, (lab, val, dh, spk) in zip(st.columns(len(tuiles)), tuiles):
        col.markdown(_tuile(lab, val, dh, spk), unsafe_allow_html=True)
    st.caption(tr("Valeurs du plan A ; flèche verte = B meilleur que A (plus bas), rouge = moins bon. "
                  "Les tuiles « périmètre » et « fenêtre » suivent les filtres ; coût et durée totaux portent "
                  "sur le projet entier. Mini-courbes : A en bleu, B en orange."))

    onglets = st.tabs([tr(x) for x in ["Vue d'ensemble", "Coûts", "Production", "Transport", "Assemblage",
                                       "Ressources critiques", "Espace durée–coût", "Enseignements",
                                       "Indicateurs détaillés"]])

    # 1. Vue d'ensemble -------------------------------------------------------
    with onglets[0]:
        g1, g2 = st.columns(2)
        with g1:
            fig = go.Figure()
            lab_y = [s_ + ("  ⚠" if any((p.get("site_completion") or {}).get(s_, -1e9) > dl.get(s_, 1e18)
                                        for p, _ in _plans(pa, pb)) else "") for s_ in tous]
            for s_, y in zip(tous, lab_y):
                xs = [v for v in [(p.get("site_completion") or {}).get(s_) for p, _ in _plans(pa, pb)] + [dl.get(s_)]
                      if v is not None and not pd.isna(v)]
                if len(xs) > 1:
                    fig.add_scatter(x=[min(xs), max(xs)], y=[y, y], mode="lines", showlegend=False, hoverinfo="skip",
                                    line=dict(color="#d2d0ce", width=2))
            if len(dl):
                fig.add_scatter(x=[dl.get(s_) for s_ in tous], y=lab_y, mode="markers", name=tr("Échéance"),
                                customdata=tous, marker=dict(symbol="line-ns", size=16, line=dict(width=2.5, color=C_ECH)),
                                hovertemplate="%{customdata} : " + tr("échéance") + " %{x:.0f}<extra></extra>")
            for p, col in _plans(pa, pb):
                fig.add_scatter(x=[(p.get("site_completion") or {}).get(s_) for s_ in tous], y=lab_y, mode="markers",
                                name=_ab(col) + " · " + tr("fin du montage"), customdata=tous,
                                marker=dict(size=11, color=col, line=dict(color="white", width=2)),
                                hovertemplate="%{customdata} : " + tr("fin") + " %{x:.0f}<extra>" + _ab(col) + "</extra>")
            _style(fig, tr("Fin du montage par site et échéance"), 120 + 26 * len(tous))
            fig.update_yaxes(autorange="reversed", showgrid=False)
            fig.update_xaxes(title=tr("Période"))
            _graph(fig, PLEIN, key="tb_xsel", on_select="rerun", selection_mode=("points", "box"))
            st.caption("👆 " + tr("Cliquez sur un site (ou encadrez-en plusieurs) pour filtrer tous les visuels. "
                                  "⚠ = au moins un plan dépasse l'échéance."))
        with g2:
            if not filtre_sites and not filtre_t:
                labs = [tr(l) for _, l in POSTES]
                ser = [(_ab(col), [(ka if col == C_A else kb)[l] for _, l in POSTES], col)
                       for p, col in _plans(pa, pb)]
                titre = tr("Décomposition du coût total par poste")
            else:
                labs = [tr("Assemblage"), tr("Transport")]
                ser = [(k_,
                        [F[k_]["A"]["AssemblyCost"].sum() if "AssemblyCost" in F[k_]["A"] else 0,
                         F[k_]["Tr"]["TransportCost"].sum() if "TransportCost" in F[k_]["Tr"] else 0], F[k_]["col"])
                       for k_ in F]
                titre = tr("Coûts imputables au périmètre filtré")
            fig = _barres(labs, ser, titre, hauteur=max(300, 120 + 26 * len(tous)))
            for tr_ in fig.data:
                tr_.text = [_court(v) for v in tr_.x]
            fig.update_xaxes(range=[0, 1.18 * max([max(t_.x) for t_ in fig.data if len(t_.x)] + [1])])
            fig.update_traces(texttemplate="%{text}", textposition="outside", cliponaxis=False,
                              textfont=dict(size=10, color=C_NEUTRE))
            fig.update_xaxes(title="$")
            _graph(fig, PLEIN)
            if filtre_sites or filtre_t:
                st.caption(tr("Avec un filtre, seuls les coûts rattachés à un site et à une date sont répartis "
                              "(montage, transport) ; les stocks et pénalités restent au niveau du projet."))

        g1, g2 = st.columns(2)
        with g1:
            fig = go.Figure()
            x = np.arange(0, Tmax + 1)
            for p, col in _plans(pa, pb):
                fig.add_scatter(x=x, y=_courbe_s(p, sites, Tmax), mode="lines", name=_ab(col),
                                line=dict(color=col, width=2), hovertemplate="t = %{x}<br>%{y:.0f} %<extra></extra>")
            _style(fig, tr("Avancement du montage (% des activités terminées)"), 320)
            fig.update_xaxes(title=tr("Période"), range=[t0, t1])
            fig.update_yaxes(range=[0, 104], ticksuffix=" %")
            _graph(fig, PLEIN)
        with g2:
            fig = go.Figure()
            pas = max(1, int(round((t1 - t0 + 1) / 30)))
            bornes = np.arange(t0, t1 + 1, pas)
            for k_, f in F.items():
                y = _par_periode(f["Tr"], "Arrive", Tmax, "Qty" if "Qty" in f["Tr"] else None)
                yb = [y[b:min(b + pas, t1 + 1)].sum() for b in bornes]
                fig.add_bar(x=bornes + (pas - 1) / 2, y=yb, width=pas * 0.4, offsetgroup=k_,
                            name=k_, marker_color=f["col"],
                            customdata=np.stack([bornes, np.minimum(bornes + pas - 1, t1)], axis=1),
                            hovertemplate="t = %{customdata[0]}–%{customdata[1]}<br>%{y:,.0f} " + tr("modules")
                            + "<extra>" + k_ + "</extra>")
            fig.update_layout(barmode="group")
            _style(fig, tr("Modules livrés sur les chantiers (par tranche de {n} périodes)", n=pas) if pas > 1 else tr("Modules livrés sur les chantiers par période"), 320)
            fig.update_xaxes(title=tr("Période"))
            fig.update_yaxes(title=tr("modules"), rangemode="tozero")
            _graph(fig, PLEIN)

        g1, g2 = st.columns(2)
        with g1:
            fig = go.Figure()
            for p, col in _plans(pa, pb):
                P, Tr, A = (pd.DataFrame(p.get(k) or []) for k in ("production", "transport", "assembly"))
                for ph, d0, d1 in (("Production", P["Start"].min() if not P.empty else None, P["Finish"].max() if not P.empty else None),
                                   ("Transport", Tr["Depart"].min() if not Tr.empty else None, Tr["Arrive"].max() if not Tr.empty else None),
                                   ("Assemblage", A["Start"].min() if not A.empty else None, p["raw_time"])):
                    if d0 is None:
                        continue
                    fig.add_bar(y=[tr(ph)], x=[d1 - d0], base=[d0], orientation="h", marker_color=col, name=_ab(col),
                                legendgroup=_ab(col), showlegend=ph == "Production", offsetgroup=_ab(col),
                                hovertemplate=f"{tr(ph)} ({_ab(col)}) : t = {d0:.0f} → {d1:.0f}<extra></extra>")
            _style(fig, tr("Horizon de chaque phase (début → fin)"), 300)
            fig.update_layout(barmode="group")
            fig.update_yaxes(autorange="reversed", showgrid=False)
            fig.update_xaxes(title=tr("Période"))
            if filtre_t:
                fig.add_vrect(x0=t0, x1=t1, fillcolor="#257de0", opacity=0.06, line_width=0)
            _graph(fig, PLEIN)
        with g2:
            vehs = sorted({str(v).rstrip("0123456789") or str(v) for f in F.values()
                           for v in f["Tr"].get("Vehicle", [])})
            ser = []
            for k_, f in F.items():
                Tr = f["Tr"]
                dep = (Tr[["Vehicle", "Depart"]].drop_duplicates()["Vehicle"].astype(str)
                       .str.rstrip("0123456789").value_counts()) if not Tr.empty else pd.Series(dtype=int)
                ser.append((k_, [dep.get(v, 0) for v in vehs], f["col"]))
            fig = _barres(vehs, ser, tr("Départs par type de véhicule (périmètre)"), hauteur=300)
            fig.update_traces(texttemplate="%{x:,}", textposition="outside", cliponaxis=False,
                              textfont=dict(size=10, color=C_NEUTRE))
            _graph(fig, PLEIN)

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
        g1, g2 = st.columns([3, 2])
        with g1:
            _graph(_barres(labs, [("A", tab["A"], C_A)] + ([("B", tab["B"], C_B)] if kb else []),
                           tr("Décomposition du coût total par poste")), PLEIN)
        with g2:
            # part de chaque poste (barres empilées à 100 %, une barre par plan)
            fig = go.Figure()
            gris = ["#1b2a41", "#3f5a80", "#7d94b5", "#b6c4d8", "#dde4ee"]
            for i, (cle, lab) in enumerate(POSTES):
                fig.add_bar(y=[_ab(col) for _, col in _plans(pa, pb)],
                            x=[(tab["A %"] if col == C_A else tab["B %"])[i] for _, col in _plans(pa, pb)],
                            name=tr(lab), orientation="h", marker=dict(color=gris[i], line=dict(color="white", width=2)),
                            hovertemplate=tr(lab) + " : %{x:.1f} %<extra>%{y}</extra>")
            _style(fig, tr("Part de chaque poste (% du coût total)"), 330, legende=True)
            fig.update_layout(barmode="stack", bargap=0.45, margin=dict(t=44, b=90, l=8, r=12),
                              legend=dict(orientation="h", y=-0.22, yanchor="top", x=0, traceorder="normal"))
            fig.update_xaxes(range=[0, 100], ticksuffix=" %")
            fig.update_yaxes(autorange="reversed", showgrid=False)
            _graph(fig, PLEIN)
            if kb and ka["Coût total C"]:
                st.markdown(tr("Rapport des coûts B / A : **{x:.2f}** (1,86 dans le mémoire pour Min-durée / Min-coût "
                               "sur l'instance 10 sites).", x=kb['Coût total C'] / ka['Coût total C']))
        aff = tab.copy()
        for col in [c_ for c_ in aff.columns if c_ in ("A", "B")]:
            aff[col] = aff[col].map(lambda v: _money(v))
        for col in [c_ for c_ in aff.columns if c_.endswith("%")]:
            aff[col] = aff[col].map(lambda v: f"{v:.1f} %")
        st.dataframe(aff, hide_index=True, **PLEIN)
        # coût imputable par site (montage + transport)
        fig = go.Figure()
        for k_, f in F.items():
            cs = pd.Series(0.0, index=sites)
            if "AssemblyCost" in f["A"]:
                cs = cs.add(f["A"].groupby(f["A"]["Site"].astype(str))["AssemblyCost"].sum(), fill_value=0)
            if "TransportCost" in f["Tr"]:
                cs = cs.add(f["Tr"].groupby(f["Tr"]["Site"].astype(str))["TransportCost"].sum(), fill_value=0)
            cs = cs.reindex(sites).fillna(0)
            fig.add_bar(x=sites, y=cs.values, name=k_, marker_color=f["col"],
                        hovertemplate="%{x} : %{y:,.0f} $<extra>" + k_ + "</extra>")
        _style(fig, tr("Coût de montage + transport par site (périmètre)"), 320)
        fig.update_layout(barmode="group")
        fig.update_yaxes(title="$")
        fig.update_xaxes(showgrid=False)
        _graph(fig, PLEIN)

    # 3. Production -------------------------------------------------------------
    with onglets[2]:
        mods = sorted({m for f in F.values() for m in f["P"].get("Module", [])})
        ser = []
        for k_, f in F.items():
            vc = f["P"]["Module"].value_counts() if not f["P"].empty else pd.Series(dtype=int)
            ser.append((k_, [vc.get(m, 0) for m in mods], f["col"]))
        g1, g2 = st.columns(2)
        with g1:
            _graph(_barres(mods, ser, tr("Nombre de lots de production par type de module")), PLEIN)
        with g2:
            fig = go.Figure()
            x = np.arange(t0, t1 + 1)
            for k_, f in F.items():
                y = np.cumsum(_par_periode(pd.DataFrame(f["p"].get("production") or []), "Finish", Tmax,
                                           "Qty" if "Qty" in f["P"] else None))
                fig.add_scatter(x=x, y=y[t0:t1 + 1], mode="lines", name=k_,
                                line=dict(color=f["col"], width=2),
                                hovertemplate="t = %{x}<br>%{y:,.0f}<extra>" + k_ + "</extra>")
            _style(fig, tr("Modules produits (cumul)"), max(300, 120 + 30 * len(mods) * len(F)))
            fig.update_xaxes(title=tr("Période"))
            fig.update_yaxes(rangemode="tozero")
            _graph(fig, PLEIN)
        st.caption(tr("Comme les figures 6.10 et 6.11 : Min-coût étale la production au rythme des chantiers (JIT), "
                      "Min-durée la concentre en début d'horizon et constitue un stock. La production n'est pas "
                      "rattachée à un site : seul le filtre de périodes s'applique."))

    # 4. Transport --------------------------------------------------------------
    with onglets[3]:
        mods = sorted({m for f in F.values() for m in f["Tr"].get("Module", [])})
        vehs = sorted({v for f in F.values() for v in f["Tr"].get("Vehicle", [])},
                      key=lambda v: (str(v).rstrip("0123456789"), str(v)))
        ser, ser_v = [], []
        for k_, f in F.items():
            Tr = f["Tr"]
            nom = k_
            vc = Tr["Module"].value_counts() if not Tr.empty else pd.Series(dtype=int)
            ser.append((nom, [vc.get(m, 0) for m in mods], f["col"]))
            dep = Tr[["Vehicle", "Depart"]].drop_duplicates()["Vehicle"].value_counts() if not Tr.empty else pd.Series(dtype=int)
            ser_v.append((nom, [dep.get(v, 0) for v in vehs], f["col"]))
        g1, g2 = st.columns(2)
        with g1:
            _graph(_barres(mods, ser, tr("Voyages par type de module")), PLEIN)
        with g2:
            _graph(_barres(vehs, ser_v, tr("Départs par véhicule (affectation de la flotte)")), PLEIN)
        for k_, f in F.items():
            Tr = f["Tr"]
            if not Tr.empty:
                dur = max(1.0, Tr["Arrive"].max() - Tr["Depart"].min())
                st.markdown(_esp(tr("{p} : {n} voyages entre t = {a:.0f} et t = {b:.0f}, soit **{r:.2f} "
                                    "voyage/période** ; coût transport {c:,.0f} $", p=k_,
                                    n=len(Tr), a=Tr["Depart"].min(), b=Tr["Arrive"].max(), r=len(Tr) / dur,
                                    c=Tr["TransportCost"].sum())))

    # 5. Assemblage -------------------------------------------------------------
    with onglets[4]:
        tab = pd.DataFrame(index=sites)
        cEch = tr("Échéance")
        tab[cEch] = [dl.get(s_) for s_ in sites]
        for p, col in _plans(pa, pb):
            lab = _ab(col)
            cFin = tr("Fin") + " " + lab
            tab[cFin] = [(p.get("site_completion") or {}).get(s_) for s_ in sites]
            tab[tr("Marge") + " " + lab] = tab[cEch] - tab[cFin]
        modes = sorted({m for f in F.values() for m in f["A"].get("Mode", [])})
        ser = []
        for k_, f in F.items():
            vc = f["A"]["Mode"].value_counts() if not f["A"].empty else pd.Series(dtype=int)
            ser.append((k_, [vc.get(m, 0) for m in modes], f["col"]))
        g1, g2 = st.columns([3, 2])
        with g1:
            st.markdown('<div class="tb-sect">' + tr("Fin du montage, échéance et marge par site") + "</div>",
                        unsafe_allow_html=True)
            marges = [c_ for c_ in tab.columns if c_.startswith(tr("Marge"))]
            sty = tab.style.format("{:.0f}", na_rep="—")
            try:
                sty = sty.map(lambda v: f"color:{C_MAUVAIS};font-weight:600" if isinstance(v, (int, float)) and v < 0
                              else "", subset=marges)
            except AttributeError:
                sty = sty.applymap(lambda v: f"color:{C_MAUVAIS};font-weight:600" if isinstance(v, (int, float)) and v < 0
                                   else "", subset=marges)
            st.dataframe(sty, **PLEIN)
        with g2:
            _graph(_barres([str(m) for m in modes], ser, tr("Modes d'exécution des activités de montage")), PLEIN)
        st.caption(tr("Comme la figure 6.13 et la section 7.5 : Min-durée bascule vers les modes rapides, "
                      "Min-coût vers les modes économiques et consomme les marges sur échéance. Marge négative en rouge."))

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
            PAL = ["#00b894", "#6a4ce2", "#f2a600"]  # hors bleu/orange réservés aux plans A/B
            g1, g2 = st.columns(2)
            with g1:
                fig = go.Figure()
                for i, (r, u) in enumerate(p["prod_renew_used"].items()):
                    cp = _series(cap.get(r, {}), T)
                    taux = np.where(cp > 0, 100 * _series(u, T) / np.where(cp > 0, cp, 1), 0)
                    fig.add_scatter(x=x, y=taux, mode="lines", name=r, line=dict(width=1.8, color=PAL[i % 3]),
                                    hovertemplate="t = %{x}<br>%{y:.0f} %<extra>" + r + "</extra>")
                _style(fig, tr("Utilisation des ressources renouvelables de l'usine (% de la capacité)"), 320)
                fig.update_xaxes(title=tr("Période"), range=[t0, min(t1, T)])
                fig.update_yaxes(rangemode="tozero", ticksuffix=" %")
                _graph(fig, PLEIN)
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
                                line=dict(width=1.8, color=PAL[i % 3]),
                                hovertemplate="t = %{x}<br>" + tr("stock") + " %{customdata:,.0f}<extra>" + r + "</extra>",
                                customdata=stock)
                lignes_nr.append({tr("Matière"): r, tr("Approvisionnée sur [1, T]"): _esp(f"{tot_in:,.0f}"),
                                  tr("Consommée"): _esp(f"{_series(cons[r], T).sum():,.0f}"),
                                  tr("Part consommée (%)"): f"{100 * _series(cons[r], T).sum() / ref:.1f} %",
                                  tr("Stock minimal"): _esp(f"{stock.min():,.1f}"),
                                  tr("Rupture"): tr("oui") if stock.min() < -1e-6 else tr("non")})
            _style(fig, tr("Stock de matières à l'usine (% des quantités approvisionnées)"), 320)
            fig.update_xaxes(title=tr("Période"), range=[t0, min(t1, T)])
            fig.update_yaxes(rangemode="tozero", ticksuffix=" %")
            with g2:
                _graph(fig, PLEIN)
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
                if str(site) not in sites:
                    continue
                cp = np.full(T, float(capm.get(key, 0.0)))
                crit.append(_ligne_crit(site, r, _series(u, T), cp))
            crit = pd.DataFrame([c_ for c_ in crit if c_]).sort_values(
                ["Périodes saturées", "Utilisation max (%)"], ascending=False)
            crit.columns = [tr(c_) for c_ in crit.columns]
            st.markdown('<div class="tb-sect">' + tr("Ressources critiques (classées par nombre de périodes à pleine capacité)")
                        + "</div>", unsafe_allow_html=True)
            cu = [c_ for c_ in crit.columns if "%" in c_]
            cfg_col = {c_: st.column_config.ProgressColumn(c_, format="%d %%", min_value=0, max_value=100) for c_ in cu}
            st.dataframe(crit.head(15), hide_index=True, column_config=cfg_col, **PLEIN)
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
                                name=tr("Archive") + " " + _ab(col),
                                marker=dict(size=9, color=col, opacity=0.6, line=dict(color="white", width=1)),
                                hovertemplate="T = %{x:.0f}<br>C = %{y:,.0f}<extra></extra>")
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
                            marker=dict(size=8, color="#a19f9d", symbol="diamond"), text=[a[2] for a in pts],
                            hovertemplate="%{text}<br>T = %{x:.0f}<br>C = %{y:,.0f}<extra></extra>")
            nd = sorted(nd)
            fig.add_scatter(x=[a[0] for a in nd], y=[a[1] for a in nd], mode="lines+markers",
                            name=tr("Plans non dominés"), line=dict(color=TXT1, width=1.5, dash="dot"),
                            marker=dict(size=9, color=TXT1, symbol="diamond"), text=[a[2] for a in nd],
                            hovertemplate="%{text}<br>T = %{x:.0f}<br>C = %{y:,.0f}<extra></extra>")
        _style(fig, tr("Espace durée–coût : archives du GA et plans de base"), 480)
        fig.update_xaxes(title=tr("Durée totale T (périodes)"))
        fig.update_yaxes(title=tr("Coût total C ($)"))
        _graph(fig, PLEIN)
        st.caption(tr("Comme les figures 6.14 et 7.12. Pour tracer un front de Pareto (section 5.4), lancez dans "
                      "EXPLORE › « Lancer le modèle » les variantes « sous contrainte » avec plusieurs valeurs de ε entre les deux "
                      "extrêmes : chaque plan de base s'ajoute à ce graphique et la ligne relie les plans non dominés."))

    # 8. Enseignements ------------------------------------------------------------
    with onglets[7]:
        with st.container(border=True):
            st.markdown(_enseignements(pa, ka, pb, kb))
        st.caption(tr("Texte généré automatiquement à partir des indicateurs, sur le modèle de la section 7.6.5 du "
                      "mémoire. À vérifier et à nuancer avant toute citation."))

    # 9. Indicateurs détaillés ---------------------------------------------------
    with onglets[8]:
        lignes = []
        for cle in ka:
            if cle in dict(POSTES).values():
                continue
            r = {tr("Indicateur"): _ind(cle), f"A · {pa['_nom']}": _fmt(ka[cle], cle)}
            if kb:
                r[f"B · {pb['_nom']}"] = _fmt(kb.get(cle), cle)
                r[tr("Écart B vs A")] = _ecart(ka[cle], kb.get(cle), cle)
            lignes.append(r)
        df = pd.DataFrame(lignes)
        st.dataframe(df, hide_index=True, height=36 * (len(lignes) + 1) + 4, **PLEIN)
        st.download_button("⬇️ " + tr("Exporter (CSV)"), df.to_csv(index=False).encode("utf-8-sig"),
                           file_name="tableau_de_bord_indicateurs.csv", mime="text/csv", key="tb_csv")
        st.caption(tr("Comme les tableaux 6.4 et 7.4 du mémoire. Les « voyages » comptent un chargement par type de "
                      "module (même convention que le mémoire) ; les « départs » comptent les départs de véhicules. "
                      "Utilisation moyenne = ressource consommée / capacité sur [1, T]. Indicateurs du projet entier "
                      "(sans filtre)."))
        if not pa.get("archive"):
            st.caption("ℹ️ " + tr("Archive du GA et profils de ressources non disponibles pour cette exécution "
                                  "(exécution antérieure à cette version) : relancez-la pour les obtenir."))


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
