# -*- coding: utf-8 -*-
"""
Outil d'aide à la décision : interface du modèle GA-SSGS de Yassine
(planification intégrée usine -> transport -> montage sur site).
Decision-support tool: interface for Yassine's GA-SSGS model (factory -> transport -> on-site assembly).

Interface bilingue (français / English) : voir i18n.py.

Lancer / Run :   streamlit run app.py
"""
import glob
import io
import json
import os
import pickle
import signal
import subprocess
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

ICI = os.path.dirname(os.path.abspath(__file__))
if ICI not in sys.path:
    sys.path.insert(0, ICI)
from i18n import tr, langue, LANGUES, texte_aide, tr_etape, choix_memo  # noqa: E402
import lancement as LC  # noqa: E402
import erreurs  # noqa: E402

erreurs.installer()

D_DONNEES = os.path.join(ICI, "donnees")
D_SCEN = os.path.join(ICI, "scenarios")
D_RES = os.path.join(ICI, "resultats")
D_MOD = os.path.join(ICI, "modeles")
for d in (D_DONNEES, D_SCEN, D_RES):
    os.makedirs(d, exist_ok=True)

st.set_page_config(page_title=("Decision support · GA-SSGS model" if st.session_state.get("langue") == "en"
                               else "Aide à la décision · modèle GA-SSGS"), layout="wide",
                   page_icon=os.path.join(ICI, "icones", "ets_carre.png"))


def _b64(chemin):
    import base64
    with open(chemin, "rb") as fo:
        return base64.b64encode(fo.read()).decode()


_ETS_CARRE = _b64(os.path.join(ICI, "icones", "ets_carre.png"))

# Compatibilité Streamlit 1.37+ (Python 3.8 : Streamlit 1.40 au maximum) et versions récentes
_VST = tuple(int(x) for x in st.__version__.split(".")[:2])
PLEIN = {"width": "stretch"} if _VST >= (1, 50) else {"use_container_width": True}
F_MILLIERS = "localized" if _VST >= (1, 50) else "%.0f"

# ----------------------------------------------------------------------------
# Constantes (valeurs internes en français ; affichage traduit par tr())
# ----------------------------------------------------------------------------
MODELES = {
    "ga_ssgs_min_time_rnr_deliveries.py": {
        "nom": "Minimiser la durée (avec calendrier de livraisons)",
        "livraisons": True, "epsilon": None},
    "ga_ssgs_min_cost_rnr_deliveries.py": {
        "nom": "Minimiser le coût (avec calendrier de livraisons)",
        "livraisons": True, "epsilon": None},
    "ga_ssgs_min_time_cost_constrained.py": {
        "nom": "Minimiser la durée sous budget maximal (C ≤ ε)",
        "livraisons": False, "epsilon": ("Budget maximal ε (coût)", 48750.47)},
    "ga_ssgs_min_cost_time_constrained.py": {
        "nom": "Minimiser le coût sous délai maximal (T ≤ ε)",
        "livraisons": False, "epsilon": ("Délai maximal ε (périodes)", 95.0)},
}

PERTURBATIONS = {
    "delivery_delay": ("Retard de livraison fournisseur", "matière (ex. acier)", "périodes de retard",
                       "Retard d'approvisionnement : décale de N périodes les livraisons de la "
                       "ressource non renouvelable prévues dans la fenêtre (rupture temporaire chez "
                       "le fournisseur)."),
    "delivery_random_delay": ("Fournisseur peu fiable (retards aléatoires)", "matière",
                              "retard maximal (périodes)",
                              "Fiabilité fournisseur : chaque livraison de la fenêtre est retardée "
                              "avec la probabilité « prob », d'un délai tiré entre 1 et N périodes "
                              "(variabilité du délai d'approvisionnement ; dépend de la graine)."),
    "delivery_shortfall": ("Livraison partielle", "matière", "fraction perdue (0 à 1)",
                           "Livraison incomplète : retire la fraction indiquée des quantités livrées "
                           "dans la fenêtre (1 = livraison annulée)."),
    "safety_stock": ("Stock tampon (sécurité)", "matière", "unités ajoutées",
                     "Stock de sécurité (tampon) : ajoute des unités de matière au stock initial ; "
                     "son coût de possession n'est pas compté par le modèle."),
    "prod_capacity_loss": ("Perte de capacité à l'usine", "ressource usine (labor, machine)",
                           "fraction perdue (0 à 1)",
                           "Perte de capacité de production : retire une fraction de la ressource "
                           "renouvelable d'usine (main-d'œuvre, machines) pendant la fenêtre (panne, "
                           "absentéisme)."),
    "site_crew_loss": ("Perte d'équipe sur site", "ressource de montage (Operators…)",
                       "fraction perdue (0 à 1)",
                       "Indisponibilité de ressources d'assemblage : retire une fraction de la "
                       "ressource renouvelable de chantier (opérateurs, équipement de levage) sur les"
                       " sites de la colonne « site », sur tout l'horizon (pénurie de main-d'œuvre "
                       "qualifiée, panne de grue, intempéries)."),
    "travel_time_increase": ("Allongement des trajets", "site (vide = tous)", "hausse relative (0,5 = +50 %)",
                             "Allongement du délai de transport : multiplie par (1 + N) les temps de "
                             "trajet vers et depuis le site (congestion, restrictions routières, "
                             "détour)."),
    "vehicle_unavailable": ("Véhicule indisponible", "véhicule", "—",
                            "Indisponibilité d'un véhicule de la flotte sur tout l'horizon (panne, "
                            "réaffectation)."),
    "site_stock_capacity": ("Capacité de stockage sur site", "site (vide = tous)", "multiplicateur (0,5 = moitié)",
                            "Contrainte d'espace sur chantier : multiplie la capacité de stockage des"
                            " modules sur le site (0,5 = moitié), ce qui limite les livraisons "
                            "anticipées."),
    "deadline_shift": ("Décalage d'échéance", "site", "périodes (+ = plus tard)",
                       "Modification de l'échéance contractuelle du site : + N = échéance repoussée, "
                       "− N = avancée."),
}
LIVRAISON = {"delivery_delay", "delivery_random_delay", "delivery_shortfall"}
COL_SCEN = ["scenario", "perturbation", "target", "site", "from_period", "to_period", "magnitude", "prob"]

FEUILLES = {
    "Sites et échéances": ["site_parameters", "site_module_stock_capacity", "site_module_stock_cost"],
    "Fournisseurs et matières": ["initial_nonrenewable", "available_nonrenewable", "nonrenewable_resource_usage"],
    "Usine": ["available_renewable", "prod_capacity", "stock_capacity", "initial_stock", "module_availability",
              "operation_time", "precedence", "renewable_resource_usage"],
    "Transport": ["vehicle_availability", "travel_times", "vehicle_module_mapping", "module_times"],
    "Montage sur site": ["req_modules", "assembly_params", "precedence_assembly", "rra_by_project",
                         "rnra", "rr_usage_mode", "rnr_usage_mode"],
}
DESC_FEUILLES = {
    "site_parameters": "Paramètres de projet par site (chantier) : échéance contractuelle d_p et coût"
                       " unitaire de retard par période (pénalité de retard = retard × coût "
                       "unitaire).",
    "site_module_stock_capacity": "Capacité de stockage sur site par type de module (aire "
                                  "d'entreposage temporaire avant la pose).",
    "site_module_stock_cost": "Coût unitaire de stockage d'un module sur site, par période (coût de "
                              "possession).",
    "initial_nonrenewable": "Calendrier d'approvisionnement des ressources non renouvelables (acier, "
                            "béton…) : quantité livrée à chaque période (période 1 = stock initial). "
                            "Utilisé par les variantes « avec calendrier de livraisons » ; un retard "
                            "ou une rupture fournisseur s'y modélise.",
    "available_nonrenewable": "Stock initial (quantité totale disponible) de chaque ressource non "
                              "renouvelable de production, pour les variantes sans calendrier de "
                              "livraisons.",
    "nonrenewable_resource_usage": "Consommation unitaire de ressource non renouvelable (matière) par"
                                   " opération de fabrication de chaque module (nomenclature "
                                   "matières).",
    "available_renewable": "Disponibilité par période des ressources renouvelables de l'usine "
                           "(main-d'œuvre, machines) partagées entre les lignes de préfabrication.",
    "prod_capacity": "Capacité maximale de production par type de module : taille de lot maximale "
                     "(modules par lot, lots sans chevauchement sur une même ligne).",
    "stock_capacity": "Capacité maximale de stockage en usine par type de module (modules finis en "
                      "attente d'expédition).",
    "initial_stock": "Stock initial de modules finis à l'usine et coût unitaire de stockage en usine "
                     "par période.",
    "operation_time": "Durée de chaque opération de fabrication du module (gamme opératoire) ; la "
                      "durée d'un lot est la longueur du chemin critique de ces opérations.",
    "precedence": "Relations de précédence (fin-début) entre opérations de fabrication d'un même "
                  "module.",
    "renewable_resource_usage": "Consommation de ressources renouvelables de l'usine par chaque "
                                "opération de fabrication.",
    "vehicle_availability": "Flotte de transport : capacité de chaque véhicule (modules par voyage, "
                            "ex. remorque, camion léger) et coût d'un voyage vers chaque site.",
    "travel_times": "Temps de trajet (délai de transport) entre l'usine et chaque site, en périodes.",
    "vehicle_module_mapping": "Compatibilité véhicule–module : quels véhicules peuvent transporter "
                              "quels modules (gabarit, modules volumétriques ou panneaux).",
    "module_times": "Temps unitaires de chargement à l'usine et de déchargement sur site, par module.",
    "req_modules": "Besoins en modules : quantité de chaque module requise par activité de montage "
                   "(le module doit être livré sur site avant le début de l'activité).",
    "assembly_params": "Modes d'exécution des activités de montage (MRCPSP) : durée et coût de chaque"
                       " activité selon le mode MO1 (rapide), MO2 (standard) ou MO3 (économique).",
    "precedence_assembly": "Réseau de précédences (fin-début) entre activités de montage de chaque "
                           "site.",
    "rra_by_project": "Ressources renouvelables d'assemblage disponibles sur chaque site (opérateurs,"
                      " équipements de levage, autres équipements) : capacité par période.",
    "rnra": "Stock initial des ressources non renouvelables d'assemblage sur chaque site.",
    "rr_usage_mode": "Consommation de ressources renouvelables d'assemblage par activité et par mode "
                     "d'exécution.",
    "rnr_usage_mode": "Consommation de ressources non renouvelables d'assemblage par activité et par "
                      "mode d'exécution.",
    "global_parameters": "Paramètres globaux du modèle (pondérations, bornes de normalisation).",
    "module_availability": "Disponibilité déclarée des modules (facultatif) : disponible (1/0), "
                           "quantité maximale, fenêtre de disponibilité (début, fin). Lue par « "
                           "Changements de design » ; ignorée par le modèle de Y. Hamouda.",
    "coordonnees_noeuds": "Coordonnées géographiques (latitude, longitude) des nœuds du réseau "
                          "logistique : usine, fournisseurs, chantiers. Servent à la carte ; ignorées"
                          " par le modèle.",
}

# Couleurs (palette catégorielle de référence, ordre fixe)
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
C_PLAN = {"base": "#8c8c8c", "sans_replanif": "#f47230", "avec_replanif": "#257de0"}
L_PLAN_FR = {"base": "Plan de base", "sans_replanif": "Sans replanification (absorption)",
             "avec_replanif": "Avec replanification (adaptation)"}
L_PLAN = {k: tr(v) for k, v in L_PLAN_FR.items()}
GRIS = "#e6e6e6"
PRESETS_DESC = {
    "ga_ssgs_min_time_rnr_deliveries.py": "Minimise le makespan global T sous le calendrier "
                                          "d'approvisionnement des ressources non renouvelables "
                                          "(livraisons échelonnées).",
    "ga_ssgs_min_cost_rnr_deliveries.py": "Minimise le coût total C (stocks, transport, assemblage, "
                                          "pénalités de retard) sous le calendrier "
                                          "d'approvisionnement des ressources non renouvelables.",
    "ga_ssgs_min_time_cost_constrained.py": "ε-contrainte : minimise le makespan T sous un budget "
                                            "maximal C ≤ ε (stock initial de matières, sans "
                                            "calendrier de livraisons).",
    "ga_ssgs_min_cost_time_constrained.py": "ε-contrainte : minimise le coût total C sous un délai "
                                            "maximal T ≤ ε (stock initial de matières, sans "
                                            "calendrier de livraisons).",
}
STATUTS = {"en_cours": "En cours", "termine": "Terminé", "arrete": "Arrêté", "erreur": "Erreur"}


def fichiers(dossier, ext=".xlsx"):
    return sorted(os.path.basename(f) for f in glob.glob(os.path.join(dossier, "*" + ext))
                  if not os.path.basename(f).startswith("~$"))


def esp(txt):
    """Séparateur de milliers : espace en français, virgule en anglais."""
    return txt if langue() == "en" else txt.replace(",", " ")


@st.cache_data(show_spinner=False)
def lire_instance(chemin, mtime):
    return pd.read_excel(chemin, sheet_name=None)


def instance_courante():
    """Feuilles de l'instance sélectionnée, avec les modifications non enregistrées."""
    nom = st.session_state.get("instance")
    if not nom:
        return None, {}
    ch = os.path.join(D_DONNEES, nom)
    if st.session_state.get("_inst_chargee") != nom:
        st.session_state["feuilles"] = {k: v.copy() for k, v in lire_instance(ch, os.path.getmtime(ch)).items()}
        st.session_state["_inst_chargee"] = nom
        st.session_state["modifie"] = set()
    return nom, st.session_state["feuilles"]


def listes_instance(f):
    """Listes de valeurs proposées dans les menus (sites, matières, véhicules...)."""
    g = lambda s, c: sorted(f[s][c].dropna().astype(str).unique()) if s in f and c in f[s] else []
    return {
        "sites": g("site_parameters", "site"),
        "matieres": sorted(set(g("initial_nonrenewable", "resource")) | set(g("available_nonrenewable", "resource"))),
        "usine": g("available_renewable", "resource"),
        "montage": g("rra_by_project", "resource"),
        "vehicules": g("vehicle_availability", "vehicle"),
    }


def cibles_pour(pert, L):
    return {"delivery_delay": L["matieres"], "delivery_random_delay": L["matieres"],
            "delivery_shortfall": L["matieres"], "safety_stock": L["matieres"],
            "prod_capacity_loss": L["usine"], "site_crew_loss": L["montage"],
            "travel_time_increase": L["sites"], "vehicle_unavailable": L["vehicules"],
            "site_stock_capacity": L["sites"], "deadline_shift": L["sites"]}[pert]


def normaliser_scen(df):
    df = df.copy()
    for col in COL_SCEN:
        if col not in df:
            df[col] = None
    for col in ["scenario", "perturbation", "target", "site"]:
        df[col] = df[col].astype(object).where(df[col].notna(), None).astype("string")
    for col in ["from_period", "to_period", "magnitude", "prob"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    return df[COL_SCEN].reset_index(drop=True)


@st.cache_data(show_spinner=False)
def _a_genes_base(chemin, mtime):
    try:
        with open(chemin, "rb") as fo:
            pl = pickle.load(fo)
        return any(k[0] == "BASE" and v.get("genes") is not None for k, v in pl.items())
    except Exception:  # noqa: BLE001
        return False


def plans_reutilisables(modele, instance):
    """Exécutions terminées du même modèle sur la même instance dont le plan de base est réutilisable."""
    out = []
    for d in sorted(os.listdir(D_RES), key=lambda d: os.path.getmtime(os.path.join(D_RES, d)), reverse=True):
        ch, cf = os.path.join(D_RES, d, "plans.pkl"), os.path.join(D_RES, d, "config.json")
        if not (os.path.exists(ch) and os.path.exists(cf)):
            continue
        try:
            c = json.load(open(cf, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if os.path.basename(c.get("modele", "")) == modele and os.path.basename(c.get("instance", "")) == instance \
                and _a_genes_base(ch, os.path.getmtime(ch)):
            out.append(d)
    return out


def excel_bytes(feuilles):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for k, v in feuilles.items():
            v.to_excel(w, sheet_name=k[:31], index=False)
    return buf.getvalue()


# ----------------------------------------------------------------------------
# Mise en page : barre du haut + menu en sections BUILD / EXPLORE / ANALYZE
# ----------------------------------------------------------------------------
st.markdown("""
<style>
/* conteneur principal plus haut (Streamlit 1.40 : .block-container ; récent : stMainBlockContainer) */
.block-container, [data-testid="stMainBlockContainer"] {padding-top: 3.4rem !important;}
.ad-topbar {background: #e40031; color: #fff; border-radius: 6px; padding: 10px 16px; display: flex;
            align-items: center; gap: 14px; font-size: 1.05rem;}
[data-testid="stSidebar"] [data-testid="stImage"] img, [data-testid="stSidebar"] [data-testid="stFullScreenFrame"] img {border-radius: 4px;}
[data-testid="stSidebar"] [data-testid="StyledFullScreenButton"] {display: none;}
.ad-topbar .ad-ets {height: 30px; width: 30px; border: 1px solid rgba(255,255,255,.7); border-radius: 2px;}
.ad-topbar .ad-app {font-weight: 700; font-size: 1.15rem; letter-spacing: .2px;}
.ad-topbar .ad-sep {opacity: .6;}
.ad-topbar .ad-inst {opacity: .95;}
.ad-topbar .ad-mod {margin-left: auto; font-size: .85rem; background: rgba(255,255,255,.18);
                    padding: 2px 10px; border-radius: 12px;}
.ad-section {font-size: .72rem; font-weight: 700; letter-spacing: .08em; color: #6b6b6b; margin: 14px 0 4px 2px;}
.ad-card-k {font-size: .72rem; font-weight: 700; letter-spacing: .06em; color: #e40031; text-transform: uppercase;}
.ad-card-t {font-size: 1.35rem; font-weight: 600; margin: -2px 0 2px 0;}
.ad-foot {font-size: .78rem; color: #6b6b6b; border-top: 1px solid #e6e6e6; padding-top: 4px;}
section[data-testid="stSidebar"] div[data-testid="stButton"] button {justify-content: flex-start; padding-left: 12px;}
section[data-testid="stSidebar"] div[data-testid="stButton"] button > div {justify-content: flex-start;}
.ad-liste div[data-testid="stButton"] button {justify-content: flex-start;}
.ad-lp-head {background: #5f6368; color: #fff; font-size: 1.4rem; padding: 10px 18px; border-radius: 6px 6px 0 0;
              margin-top: 10px;}
.ad-lp-sub {background: #f0f2f6; font-size: 1.2rem; padding: 8px 18px; margin-bottom: 12px; border-radius: 0 0 6px 6px;}
.ad-lp-lab {font-weight: 700; margin: 12px 0 4px 0;}
.ad-lp-box {border: 1px solid #d9d9d9; border-radius: 6px; padding: 10px 14px; color: #6b6b6b; font-size: .9rem;
            margin-bottom: 8px;}
.ad-lp-box b {color: #1f1f1f;}
.ad-lp-arrow {color: #e40031; font-size: 1.4rem; font-weight: 700; text-align: center; padding-top: 30px;}
div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button,
div[data-testid="stPopover"] button {min-height: 2.1rem; padding: 0.2rem 0.6rem;}
div[data-testid="stButton"] button p, div[data-testid="stDownloadButton"] button p,
div[data-testid="stPopover"] button p {font-size: 0.86rem; line-height: 1.25;}
</style>""", unsafe_allow_html=True)

MENU = [
    ("BUILD", "Construire", [("build_tables", "📋", "Tables d'entrée"),
                             ("build_reseau", "🗺️", "Réseau (coordonnées)"),
                             ("build_bim", "🏗️", "Maquettes BIM (IFC)"),
                             ("build_design", "🔀", "Changements de design"),
                             ("build_scen", "⚡", "Scénarios de perturbation")]),
    ("EXPLORE", "Explorer", [("explore_run", "▶️", "Lancer le modèle"),
                             ("explore_suivi", "⏱️", "Suivi des exécutions")]),
    ("ANALYZE", "Analyser", [("analyze_base", "🧭", "Résultats du plan de base"),
                             ("analyze_res", "📊", "Tables de résultats"),
                             ("analyze_map", "🌍", "Carte du réseau"),
                             ("analyze_dash", "📈", "Tableau de bord"),
                             ("analyze_resil", "🛡️", "Comparaison et résilience"),
                             ("analyze_p1", "🔗", "Intégration (P1)"),
                             ("analyze_bim", "🏢", "Maquette BIM (IFC)")]),
]
CODES = [c for _, _, items in MENU for c, _, _ in items] + ["aide", "accueil", "guide", "bienvenue"]


def comparer_valeurs_base(res, s2):
    """Valeurs absolues T et C par scénario, avec le plan de base en ligne de référence (haltères)."""
    b = res[res["Plan"] == "base"]
    if b.empty:
        st.info(tr("Pas de plan de base dans cette exécution."))
        return
    scen = list(dict.fromkeys(s2["Scenario"]))
    g = res[res["Plan"] != "base"].groupby(["Scenario", "Plan"])
    cols = st.columns(2)
    for cc_, (var, moy, titre) in zip(cols, [("T_global_max", "T_moy", tr("Durée totale T (périodes)")),
                                             ("C_total", "C_moy", tr("Coût total C"))]):
        vb = float(b[var].mean())
        icb = LC.ic95(b[var])
        icb = 0.0 if np.isnan(icb) else icb
        ic_ = g[var].agg(LC.ic95) if var in res else pd.Series(dtype=float)
        fig = go.Figure()
        if icb > 0:
            fig.add_vrect(x0=vb - icb, x1=vb + icb, fillcolor="rgba(140,140,140,.15)", line_width=0)
        fig.add_vline(x=vb, line=dict(color=C_PLAN["base"], width=2, dash="dash"),
                      annotation_text=tr("plan de base {v}", v=esp(f"{vb:,.0f}")), annotation_position="top",
                      annotation_font=dict(color="#605e5c", size=11))
        for p, dy in [("sans_replanif", -0.12), ("avec_replanif", 0.12)]:
            d = s2[s2["Plan"] == p].set_index("Scenario").reindex(scen)
            if d[moy].isna().all():
                continue
            for i, s_ in enumerate(scen):
                v = d.loc[s_, moy]
                if pd.notna(v):
                    fig.add_trace(go.Scatter(x=[vb, v], y=[i + dy, i + dy], mode="lines", showlegend=False,
                                             line=dict(color=C_PLAN[p], width=2), hoverinfo="skip"))
            fig.add_trace(go.Scatter(
                x=d[moy], y=[i + dy for i in range(len(scen))], mode="markers", name=L_PLAN[p],
                marker=dict(size=11, color=C_PLAN[p], line=dict(color="white", width=1.5)),
                error_x=dict(type="data", array=[0 if pd.isna(ic_.get((s_, p))) else ic_.get((s_, p)) for s_ in scen],
                             color="#605e5c",
                             thickness=1.2, width=3),
                customdata=[(100 * (x - vb) / vb) if pd.notna(x) and vb else None for x in d[moy]],
                hovertemplate="%{text}<br>" + L_PLAN[p] + " : %{x:,.0f} (%{customdata:+.1f} % vs base)<extra></extra>",
                text=scen))
        fig.update_layout(title=titre, height=140 + 46 * len(scen), plot_bgcolor="white",
                          legend=dict(orientation="h", y=-0.08, yanchor="top", x=0),
                          margin=dict(t=70, b=40, l=10, r=20))
        fig.update_yaxes(tickvals=list(range(len(scen))), ticktext=scen, autorange="reversed",
                         range=[len(scen) - 0.5, -0.5])
        fig.update_xaxes(gridcolor=GRIS, zeroline=False)
        cc_.plotly_chart(fig, **PLEIN)
    st.caption(tr("Trait pointillé gris : plan de base (bande grise = intervalle de confiance à 95 % entre graines). "
                  "Chaque point est la moyenne d'un scénario ; le segment le relie au plan de base, sa longueur est "
                  "l'écart. À droite du trait = plus long ou plus cher que le plan de base."))


_CSS_ARBRE = """
<style>
.stApp div[class*="st-key-tbg_"] button[kind]{justify-content:flex-start;border:none !important;background:transparent !important;
  box-shadow:none !important;padding:2px 4px !important;min-height:30px}
.stApp div[class*="st-key-tbg_"] button[kind] p{font-size:.92rem;color:#3b3a39}
.stApp div[class*="st-key-tbl_"] button[kind]{justify-content:flex-start;border:none !important;background:transparent !important;
  box-shadow:none !important;padding:1px 4px 1px 20px !important;min-height:28px}
.stApp div[class*="st-key-tbl_"] button[kind] p{font-size:.88rem;color:#e40031 !important;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
.stApp div[class*="st-key-tbl_"] button[kind]:hover{background:rgba(31,111,209,.07) !important}
.stApp div[class*="st-key-tbl_"][class*="__ouvert"] button[kind]{background:#fde8ec !important;border-left:3px solid #e40031 !important}
.stApp div[class*="st-key-tbl_"][class*="__ouvert"] button[kind] p{font-weight:600}
.ad-badge{background:#edebe9;color:#3b3a39;border-radius:10px;font-size:.75rem;text-align:center;padding:1px 6px;
  margin-top:5px;min-width:28px}
.ad-vide{background:#ececec;border-radius:4px;min-height:620px;display:flex;align-items:center;justify-content:center;
  color:#8a8886;text-align:center;font-size:1rem}
.ad-vide span{font-size:.8rem}
div[data-testid="stColumn"] div[data-testid="stHorizontalBlock"]{gap:.3rem}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-tbl_"]):not(:has(div[class*="st-key-tbg_"])){margin-top:-14px}
div[class*="st-key-tbg_"]{margin-top:-4px}
</style>
"""


def aller(code):
    st.session_state["_page"] = code


# identité visuelle ÉTS : logo officiel (version française ou anglaise) en tête de la barre latérale
st.sidebar.image(os.path.join(ICI, "icones", "logo_ets_en.png" if st.session_state.get("langue") == "en"
                              else "logo_ets_fr.png"), **PLEIN)
st.sidebar.radio("Langue · Language", list(LANGUES), format_func=LANGUES.get, horizontal=True, key="langue")
# Changement de langue : les libellés traduits changent l'identité des widgets, ce qui remettrait leurs valeurs
# par défaut. On réaffirme chaque valeur mémorisée pour que les nouveaux widgets la reprennent.
if st.session_state.get("_langue_prec") not in (None, st.session_state["langue"]):
    for _k in list(st.session_state.keys()):
        if _k in ("langue", "_langue_prec") or str(_k).startswith(("nav_", "FormSubmitter", "$$")):
            continue
        try:  # seuls les widgets à valeur simple (menus, cases, curseurs, champs) ; pas les boutons ni éditeurs
            from streamlit.runtime.scriptrunner import get_script_run_ctx
            _ss = get_script_run_ctx().session_state._state
            _md = _ss._new_widget_state.widget_metadata.get(_ss._key_id_mapper.get_id_from_key(_k, None))
            if _md is None or _md.value_type not in ("string_value", "int_value", "double_value", "bool_value",
                                                     "double_array_value", "int_array_value", "string_array_value"):
                continue
            if isinstance(st.session_state[_k], dict):
                continue
            st.session_state[_k] = st.session_state[_k]
        except Exception:  # noqa: BLE001
            pass
st.session_state["_langue_prec"] = st.session_state["langue"]
st.sidebar.toggle("🌙 " + tr("Mode sombre"), key="sombre",
                  help=tr("Thème sombre pour l'interface et les graphiques (cartes 3D et maquette BIM inchangées)."))
import theme  # noqa: E402

theme.appliquer(st.session_state.get("sombre", False))
if st.session_state.get("_page") not in CODES:
    st.session_state["_page"] = "bienvenue"  # première connexion : page d'accueil
page = st.session_state["_page"]
st.sidebar.markdown('<div class="ad-section">' + tr("MODÈLES") + '</div>', unsafe_allow_html=True)
st.sidebar.button("🏠  " + tr("Accueil"), key="nav_bienvenue", on_click=aller, args=("bienvenue",),
                  type="primary" if page == "bienvenue" else "secondary", **PLEIN)
st.sidebar.button("🗂️  " + tr("Bibliothèque de modèles"), key="nav_accueil", on_click=aller, args=("accueil",),
                  type="primary" if page == "accueil" else "secondary", **PLEIN)
st.sidebar.button("🧭  " + tr("Parcours guidé"), key="nav_guide", on_click=aller, args=("guide",),
                  type="primary" if page == "guide" else "secondary", **PLEIN,
                  help=tr("Assistant pas à pas : modèle, scénarios, paramètres, lancement, conclusions."))
for sec, sec_fr, items in MENU:
    st.sidebar.markdown(f'<div class="ad-section">{sec}{"" if langue() == "en" else " · " + sec_fr.upper()}</div>',
                        unsafe_allow_html=True)
    for code, ico, lab in items:
        st.sidebar.button(f"{ico}  {tr(lab)}", key=f"nav_{code}", on_click=aller, args=(code,),
                          type="primary" if code == page else "secondary", **PLEIN)
st.sidebar.markdown('<div class="ad-section">&nbsp;</div>', unsafe_allow_html=True)
st.sidebar.button("❔  " + tr("Aide"), key="nav_aide", on_click=aller, args=("aide",),
                  type="primary" if page == "aide" else "secondary", **PLEIN)

insts = fichiers(D_DONNEES)
if "_instance_suivante" in st.session_state:
    st.session_state["instance"] = st.session_state.pop("_instance_suivante")
if "instance" not in st.session_state or st.session_state["instance"] not in insts:
    st.session_state["instance"] = "input_10_sites_echelonne.xlsx" if "input_10_sites_echelonne.xlsx" in insts \
        else (insts[0] if insts else None)
st.sidebar.markdown('<div class="ad-section">' + tr("MODÈLE OUVERT") + '</div>', unsafe_allow_html=True)
st.sidebar.selectbox(tr("Instance (données)"), insts, key="instance", label_visibility="collapsed")
if st.session_state.get("modifie"):
    st.sidebar.warning(tr("Modifications non enregistrées : ") + ", ".join(sorted(st.session_state["modifie"])))

# barre du haut
_ex = st.session_state.get("execution")
c_top, c_run = st.columns([12, 1.4])
c_top.markdown(
    f'<div class="ad-topbar"><img class="ad-ets" src="data:image/png;base64,{_ETS_CARRE}" alt="ÉTS"/>'
    f'<span class="ad-app">{tr("Modélisateur de chaîne hors site")}</span>'
    f'<span class="ad-sep">‹</span><span class="ad-inst">{st.session_state.get("instance") or ""}</span>'
    f'<span class="ad-mod">GA-SSGS · {tr("usine → transport → montage")}</span></div>', unsafe_allow_html=True)
c_run.button("▶ " + tr("Lancer"), key="top_run", type="primary", on_click=aller, args=("explore_run",),
             help=tr("Aller à « Lancer le modèle »"), **PLEIN)


@st.fragment(run_every=3)
def suivi_execution():
    """Avancement de la dernière exécution lancée (rafraîchi toutes les 3 s)."""
    ex = st.session_state.get("execution")
    if not ex:
        st.caption(tr("Aucune exécution lancée pendant cette session."))
        return
    dos = os.path.join(D_RES, ex)
    try:
        e = json.load(open(os.path.join(dos, "etat.json"), encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        st.info(tr("Démarrage…"))
        return
    st.subheader(tr("Suivi : {ex}", ex=ex))
    if e["statut"] == "en_cours":
        reste = LC.eta(e.get("avancement", 0), e["duree_s"])
        st.progress(e.get("avancement", 0),
                    text=tr("{etape} · génération {g}/{n} · {m:.1f} min", etape=tr_etape(e["etape"]),
                            g=e["generation"], n=e["nb_generations"], m=e["duree_s"] / 60)
                    + " · " + tr("étape {k}/{n}", k=e.get("etape_no", 0), n=e.get("nb_etapes", 1))
                    + (" · " + tr("temps restant estimé ≈ {r}", r=(f"{reste / 60:.0f} min" if reste >= 90
                                                                   else f"{reste:.0f} s")) if reste is not None else ""))
        if st.button(tr("Arrêter le calcul")):
            try:
                os.kill(e["pid"], signal.SIGTERM)
            except (ProcessLookupError, PermissionError, OSError):
                pass
            e["statut"] = "arrete"
            json.dump(e, open(os.path.join(dos, "etat.json"), "w"))
    elif e["statut"] == "termine":
        st.success(tr("Terminé en {m:.1f} min. Voir ANALYZE › « Tables de résultats ».", m=e["duree_s"] / 60))
    else:
        st.error(tr("Statut : {s} {err}", s=e["statut"], err=e.get("erreur", "")))
    with st.expander(tr("Journal du modèle")):
        try:
            st.code("".join(open(os.path.join(dos, "journal.txt"), encoding="utf-8").readlines()[-25:]))
        except FileNotFoundError:
            pass


# ----------------------------------------------------------------------------
# Validation d'une table d'entrée
# ----------------------------------------------------------------------------
from app_valid import REFS, valider  # noqa: E402,F401


def entete_table(cle, titre, desc=""):
    st.markdown(f'<div class="ad-card-k">▾ {cle}</div><div class="ad-card-t">{titre}</div>', unsafe_allow_html=True)
    if desc:
        st.caption(desc)


def bloc_enregistrer(nom):
    st.markdown('<div class="ad-section">' + tr("ENREGISTRER L'INSTANCE") + '</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns([3, 1, 1, 1.3])
    defaut = nom.replace(".xlsx", "") + ("_modifie" if st.session_state["modifie"] else "")
    nouveau = c1.text_input(tr("Nom de la nouvelle instance"), defaut, label_visibility="collapsed")
    if c2.button(tr("Enregistrer sous"), type="primary", **PLEIN):
        nf = nouveau.strip().replace(".xlsx", "") + ".xlsx"
        if nf == nom:
            st.error(tr("Choisissez un autre nom : l'instance d'origine est conservée telle quelle."))
        else:
            with open(os.path.join(D_DONNEES, nf), "wb") as fo:
                fo.write(excel_bytes(st.session_state["feuilles"]))
            st.session_state["_instance_suivante"] = nf
            st.session_state["_inst_chargee"] = None
            st.success(tr("Instance enregistrée : donnees/{nf}", nf=nf))
            st.rerun()
    c3.download_button(tr("Télécharger"), excel_bytes(st.session_state["feuilles"]), file_name=f"{nouveau}.xlsx",
                       **PLEIN)
    if c4.button(tr("Annuler"), help=tr("Annuler toutes les modifications"), disabled=not st.session_state["modifie"], **PLEIN):
        st.session_state["_inst_chargee"] = None
        st.rerun()


# ============================================================================
# BUILD · TABLES D'ENTRÉE
# ============================================================================
if page == "build_tables":
    nom, f = instance_courante()
    if not f:
        st.info(tr("Aucune instance. Importez un fichier Excel."))
    up = None
    c_liste, c_ed = st.columns([1.3, 3.4])
    with c_liste:
        st.markdown("#### " + tr("Tables d'entrée"))
        with st.popover("➕ " + tr("Importer une instance"), **PLEIN):
            up = st.file_uploader(tr("Fichier .xlsx au format du modèle de Yassine"), type="xlsx")
            if up is not None and st.button(tr("Ajouter à la bibliothèque")):
                with open(os.path.join(D_DONNEES, up.name), "wb") as fo:
                    fo.write(up.getbuffer())
                st.session_state["_instance_suivante"] = up.name
                st.rerun()
        if not f:
            st.stop()
        filtre = st.text_input(tr("Filtrer"), placeholder="▼ " + tr("Taper pour filtrer"),
                               label_visibility="collapsed").strip().lower()
        groupes = dict(FEUILLES)
        autres = [s for s in f if not any(s in v for v in FEUILLES.values())]
        if autres:
            groupes["Autres tables"] = autres
        if st.session_state.get("table") not in f:
            st.session_state["table"] = None  # aucune table ouverte par défaut : ouverture au clic
        ouverts = st.session_state.setdefault("tb_groupes_ouverts", {list(groupes)[0]})
        st.markdown(_CSS_ARBRE, unsafe_allow_html=True)
        for gi, (g, noms_f) in enumerate(groupes.items()):
            vis = [s for s in noms_f if s in f and (not filtre or filtre in s.lower()
                                                     or filtre in tr(DESC_FEUILLES.get(s, "")).lower())]
            if not vis:
                continue
            ouvert = bool(filtre) or g in ouverts

            def _plier(g=g):
                o = st.session_state["tb_groupes_ouverts"]
                o.symmetric_difference_update({g})
            st.button(("⌄  " if ouvert else "›  ") + tr(g), key=f"tbg_{gi}", on_click=_plier, **PLEIN,
                      help=tr("{n} tables", n=len(vis)))
            if not ouvert:
                continue
            for s in vis:
                mark = " ✎" if s in st.session_state["modifie"] else ""
                cle = "tbl_" + s + ("__ouvert" if s == st.session_state["table"] else "")
                c1_, c2_ = st.columns([5, 1.1], gap="small")
                c1_.button(f"▾ {s}{mark}", key=cle, **PLEIN,
                           on_click=lambda s=s: st.session_state.update(table=s),
                           help=tr(DESC_FEUILLES.get(s, "")) or None)
                c2_.markdown(f'<div class="ad-badge">{len(f[s])}</div>', unsafe_allow_html=True)

    if not st.session_state.get("table"):
        with c_ed:
            st.markdown('<div class="ad-vide"><div>' + tr("Cliquez sur une table à gauche pour l'ouvrir.")
                        + '<br><span>' + tr("{n} tables dans {g} domaines · instance {i}", n=len(f),
                                            g=len([g for g, v in groupes.items() if any(x in f for x in v)]), i=nom)
                        + '</span></div></div>', unsafe_allow_html=True)
        st.stop()
    feuille = st.session_state["table"]
    ver = st.session_state.setdefault("ed_ver", {}).get(feuille, 0)

    def maj_table(df):
        st.session_state["feuilles"][feuille] = df.reset_index(drop=True)
        st.session_state["modifie"].add(feuille)
        st.session_state["ed_ver"][feuille] = ver + 1
        st.session_state.setdefault("valid", {}).pop(feuille, None)

    with c_ed:
        st.button("✕ " + tr("Fermer la table"), key="tbl_fermer", on_click=lambda: st.session_state.update(table=None))
        entete_table(tr("Table d'entrée"), feuille, tr(DESC_FEUILLES.get(feuille, "")))
        df0 = f[feuille]
        sel = st.multiselect(tr("Lignes sélectionnées (pour dupliquer ou supprimer)"), list(range(len(df0))),
                             key=f"sel_{feuille}_{ver}", placeholder=tr("Choisir des numéros de ligne"),
                             format_func=lambda i: f"#{i}  " + " · ".join(str(v) for v in df0.iloc[i].values[:3]))
        b = st.columns([1.1, 1.1, 1, 1, 1, 1, 1.2])
        if b[0].button("＋ " + tr("Ajouter"), **PLEIN):
            maj_table(pd.concat([df0, pd.DataFrame([{c_: None for c_ in df0.columns}])], ignore_index=True))
            st.rerun()
        if b[1].button("⧉ " + tr("Dupliquer"), disabled=not sel, **PLEIN):
            maj_table(pd.concat([df0, df0.iloc[sel]], ignore_index=True))
            st.rerun()
        if b[2].button("🗑 " + tr("Supprimer"), disabled=not sel, **PLEIN):
            maj_table(df0.drop(index=sel))
            st.rerun()
        with b[3].popover("⇪ " + tr("Importer"), **PLEIN):
            fic_t = st.file_uploader(tr("Remplacer la table par un fichier CSV ou Excel (mêmes colonnes)"),
                                     type=["csv", "xlsx"], key=f"imp_{feuille}_{ver}")
            if fic_t is not None and st.button(tr("Remplacer la table"), key=f"imp_ok_{feuille}"):
                new = pd.read_csv(fic_t) if fic_t.name.lower().endswith(".csv") else pd.read_excel(fic_t)
                manq = [c_ for c_ in df0.columns if c_ not in new.columns]
                if manq:
                    st.error(tr("Colonnes manquantes : ") + ", ".join(manq))
                else:
                    maj_table(new[list(df0.columns)])
                    st.rerun()
        b[4].download_button("⇩ " + tr("Exporter"), df0.to_csv(index=False).encode("utf-8"),
                             file_name=f"{feuille}.csv", mime="text/csv", **PLEIN)
        if b[5].button("✔ " + tr("Valider"), **PLEIN):
            st.session_state.setdefault("valid", {})[feuille] = valider(f, feuille)
        if b[6].button("🌐 " + tr("Géocoder"), **PLEIN, help=tr("Coordonnées des nœuds : BUILD › Réseau")):
            aller("build_reseau")
            st.rerun()

        if feuille == "initial_nonrenewable":
            with st.popover("📅 " + tr("Échelonner les livraisons d'une matière"), **PLEIN):
                L_ = listes_instance(f)
                e1, e2 = st.columns(2)
                mat_ = e1.selectbox(tr("Matière"), L_["matieres"] or ["acier"], key="ech_mat")
                tot0 = float(df0[df0["resource"].astype(str) == mat_]["quantity"].sum()) if not df0.empty else 0.0
                tot_ = e2.number_input(tr("Quantité totale"), 0.0, 1e9, tot0 or 1000.0, key="ech_tot")
                e3, e4, e5 = st.columns(3)
                nb_ = e3.number_input(tr("Nombre de livraisons"), 1, 500, 5, key="ech_nb")
                t1_ = e4.number_input(tr("Première livraison (période)"), 1, 5000, 1, key="ech_t1")
                pas_ = e5.number_input(tr("Intervalle (périodes)"), 1, 5000, 40, key="ech_pas")
                q_txt = f"{tot_ / nb_:,.0f}"
                st.caption(tr("Remplace les lignes de cette matière par {n} livraisons de {q} unités aux "
                              "périodes {t}.", n=int(nb_), q=q_txt.replace(",", " ") if langue() == "fr" else q_txt,
                              t=", ".join(str(int(t1_ + i * pas_)) for i in range(min(int(nb_), 8)))
                              + ("…" if nb_ > 8 else "")))
                if st.button(tr("Appliquer au calendrier"), key="ech_ok", type="primary"):
                    garde = df0[df0["resource"].astype(str) != mat_] if not df0.empty else df0
                    neuf = pd.DataFrame({"resource": mat_, "period": [int(t1_ + i * pas_) for i in range(int(nb_))],
                                         "quantity": tot_ / nb_})
                    maj_table(pd.concat([garde, neuf], ignore_index=True).sort_values(["resource", "period"]))
                    st.rerun()
        if feuille == "initial_nonrenewable" and not df0.empty:
            cal = df0.groupby(["period", "resource"])["quantity"].sum().reset_index()
            fig = go.Figure()
            for i, r in enumerate(sorted(cal["resource"].unique())):
                d = cal[cal["resource"] == r]
                fig.add_bar(x=d["period"], y=d["quantity"], name=r, marker_color=CAT[i % 8],
                            hovertemplate=tr("période") + " %{x}<br>%{y:,.0f} " + tr("unités") + "<extra>" + r + "</extra>")
            fig.update_layout(height=220, title=tr("Calendrier d'approvisionnement (quantité livrée par période)"),
                              barmode="group", margin=dict(t=40, b=30, l=10, r=10), xaxis_title=tr("Période"),
                              plot_bgcolor="white", legend=dict(orientation="h", y=1.15, x=1, xanchor="right"))
            fig.update_yaxes(gridcolor=GRIS)
            st.plotly_chart(fig, **PLEIN)

        ed = st.data_editor(df0, num_rows="dynamic", **PLEIN, height=470, key=f"ed_{nom}_{feuille}_{ver}")
        if not ed.equals(df0):
            st.session_state["feuilles"][feuille] = ed.reset_index(drop=True)
            st.session_state["modifie"].add(feuille)
            st.session_state.setdefault("valid", {}).pop(feuille, None)
        v = st.session_state.get("valid", {}).get(feuille)
        etat_v = tr("non validée") if v is None else (
            tr("aucun problème") if v[0][0] == "success" else tr("{n} avertissement(s)", n=len(v)))
        st.markdown(f'<div class="ad-foot">{tr("Lignes")} : {len(ed)} · {tr("Colonnes")} : {len(ed.columns)} · '
                    f'{tr("Validation")} : {etat_v}'
                    f'{" · " + tr("modifiée, non enregistrée") if feuille in st.session_state["modifie"] else ""}'
                    f'</div>', unsafe_allow_html=True)
        for niv, m in (v or []):
            getattr(st, niv)(m)
        bloc_enregistrer(nom)

# ============================================================================
# BUILD · RÉSEAU
# ============================================================================
elif page == "build_reseau":
    nom, f = instance_courante()
    if not f:
        st.info(tr("Aucune instance. Importez un fichier Excel."))
        st.stop()
    entete_table(tr("Table d'entrée"), tr("Réseau (coordonnées)"),
                 tr("Latitude et longitude des nœuds du réseau (pour la carte ; ignorée par le modèle)."))
    from carte import editeur_coordonnees
    editeur_coordonnees(f, os.path.join(D_DONNEES, nom), D_DONNEES, PLEIN)

# ============================================================================
# BUILD · MAQUETTES BIM (IFC)
# ============================================================================
elif page == "build_bim":
    nom, f = instance_courante()
    if not f:
        st.info(tr("Aucune instance. Importez un fichier Excel."))
        st.stop()
    entete_table(tr("Table d'entrée"), tr("Maquettes BIM (IFC)"),
                 tr("Maquette numérique IFC de chaque site et lien de ses éléments avec les activités du modèle "
                    "(pour la visualisation ; ignorée par le modèle)."))
    from bim import page_build_bim
    page_build_bim({"instance": nom, "feuilles": f, "D_DONNEES": D_DONNEES, "PLEIN": PLEIN})

# ============================================================================
# EXPLORE · SUIVI DES EXÉCUTIONS
# ============================================================================
elif page == "explore_suivi":
    st.header(tr("Suivi des exécutions"))
    suivi_execution()
    lignes = []
    for d in sorted([d for d in os.listdir(D_RES) if os.path.isdir(os.path.join(D_RES, d))],
                    key=lambda d: os.path.getmtime(os.path.join(D_RES, d)), reverse=True):
        try:
            e = json.load(open(os.path.join(D_RES, d, "etat.json"), encoding="utf-8"))
        except Exception:  # noqa: BLE001
            e = {}
        try:
            cf = json.load(open(os.path.join(D_RES, d, "config.json"), encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cf = {}
        lignes.append({tr("Exécution"): d, tr("Statut"): tr(STATUTS.get(e.get("statut"), e.get("statut") or "?")),
                       tr("Variante du modèle"): tr(MODELES.get(os.path.basename(cf.get("modele", "")), {})
                                                    .get("nom", os.path.basename(cf.get("modele", "")))),
                       "Instance": os.path.basename(cf.get("instance", "")),
                       tr("Scénarios"): len({s_.get("scenario") for s_ in cf.get("scenarios", [])}),
                       tr("Graines"): " ".join(str(g) for g in cf.get("graines", [])),
                       tr("Durée (min)"): round(e.get("duree_s", 0) / 60, 1)})
    st.markdown('<div class="ad-section">' + tr("TOUTES LES EXÉCUTIONS") + '</div>', unsafe_allow_html=True)
    if lignes:
        st.dataframe(pd.DataFrame(lignes), hide_index=True, **PLEIN)
        c1, c2 = st.columns([3, 1])
        ch = c1.selectbox(tr("Ouvrir les résultats de"), [l_[tr("Exécution")] for l_ in lignes],
                          label_visibility="collapsed")
        if c2.button(tr("Ouvrir dans ANALYZE"), **PLEIN):
            st.session_state["execution"] = ch
            aller("analyze_res")
            st.rerun()
    else:
        st.info(tr("Aucun résultat pour l'instant. Lancez le modèle dans EXPLORE › « Lancer le modèle »."))


# ============================================================================
# 2. SCÉNARIOS
# ============================================================================
elif page == "build_scen":
    st.header(tr("Scénarios de perturbation"))
    st.caption(tr("Chaque ligne est une perturbation. Plusieurs lignes portant le même nom de scénario se cumulent "
                  "(ex. retard + stock tampon)."))
    nom, f = instance_courante()
    L = listes_instance(f)
    with st.expander("🎲 " + tr("Bibliothèque de perturbations du corpus et tirage Monte-Carlo"), expanded=False):
        from perturbations_corpus import page_bibliotheque
        page_bibliotheque({"D_SCEN": D_SCEN, "sites": L["sites"]}, cle="bp")

    NOUVEAU = "(nouveau, vide)"
    fic = fichiers(D_SCEN)
    c1, c2 = st.columns([3, 1])
    if "_scen_suivant" in st.session_state:
        st.session_state["scen_fichier"] = st.session_state.pop("_scen_suivant")
    if st.session_state.get("scen_fichier") not in [NOUVEAU] + fic:
        st.session_state["scen_fichier"] = "scen_B.xlsx" if "scen_B.xlsx" in fic else NOUVEAU
    choix = c1.selectbox(tr("Bibliothèque de scénarios"), [NOUVEAU] + fic, key="scen_fichier", format_func=tr)
    if st.session_state.get("_scen_charge") != choix:
        df = pd.DataFrame(columns=COL_SCEN) if choix.startswith("(") else pd.read_excel(os.path.join(D_SCEN, choix))
        st.session_state["scen"] = normaliser_scen(df)
        st.session_state["_scen_charge"] = choix
        st.session_state["scen_v"] = st.session_state.get("scen_v", 0) + 1

    from scen_import import bloc_import
    imp = bloc_import({"PERTURBATIONS": PERTURBATIONS, "cibles_pour": cibles_pour, "L": dict(L, _instance=nom),
                       "COL_SCEN": COL_SCEN,
                       "PLEIN": PLEIN})
    if imp:
        nv = normaliser_scen(imp["df"])
        if imp["mode"] == "ajouter":
            nv = normaliser_scen(pd.concat([st.session_state["scen"], nv], ignore_index=True))
        st.session_state["scen"] = nv
        st.session_state["scen_v"] += 1
        if imp["nom"]:
            base_n, k = imp["nom"], 1
            nom_f = base_n + ".xlsx"
            while os.path.exists(os.path.join(D_SCEN, nom_f)):  # ne jamais écraser une bibliothèque existante
                k += 1
                nom_f = "%s_%d.xlsx" % (base_n, k)
            nv.to_excel(os.path.join(D_SCEN, nom_f), index=False)
            st.session_state["_scen_charge"] = nom_f
            st.session_state["_scen_suivant"] = nom_f
        st.session_state["_scen_msg"] = tr("{l} lignes importées ({n} scénarios).", l=len(nv),
                                           n=nv["scenario"].nunique()) + \
            (" " + tr("Enregistré sous scenarios/{f}.", f=nom_f) if imp["nom"] else "")
        st.rerun()
    if "_scen_msg" in st.session_state:
        st.success(st.session_state.pop("_scen_msg"))

    with st.expander("➕ " + tr("Ajouter une perturbation ou une série de sensibilité"), expanded=False):
        a1, a2 = st.columns(2)
        pert = a1.selectbox(tr("Type"), list(PERTURBATIONS), format_func=lambda k: tr(PERTURBATIONS[k][0]))
        lib, lib_cible, lib_mag, aide = (tr(x) for x in PERTURBATIONS[pert])
        a2.info(aide)
        b1, b2, b3, b4 = st.columns(4)
        opts = cibles_pour(pert, L)
        cible = b1.multiselect(tr("Cible : {x}", x=lib_cible), opts, default=opts[:1] if pert not in
                               ("travel_time_increase", "site_stock_capacity") else [])
        site = b2.multiselect(tr("Sites (perte d'équipe)"), L["sites"]) if pert == "site_crew_loss" else []
        t0 = b3.number_input(tr("Début de fenêtre (période)"), 1, value=1)
        t1 = b4.number_input(tr("Fin de fenêtre (période, 0 = horizon)"), 0, value=0)
        d1, d2, d3 = st.columns(3)
        mags = d1.text_input(tr("Ampleur : {x} (plusieurs valeurs séparées par « ; » = une série)", x=lib_mag),
                             "10" if pert in LIVRAISON or pert == "deadline_shift" else "0.5")
        prob = d2.number_input(tr("Probabilité par livraison"), 0.0, 1.0, 0.5) \
            if pert == "delivery_random_delay" else None
        nom_s = d3.text_input(tr("Nom du scénario (la valeur d'ampleur est ajoutée)"), f"S_{pert}")
        tampon = st.checkbox(tr("Ajouter aussi un stock tampon au même scénario")) if pert in LIVRAISON else False
        q_tampon = st.text_input(tr("Tampon (unités ; plusieurs valeurs « ; » = croisement)"), "5000") \
            if tampon else ""
        if st.button(tr("Ajouter au tableau")):
            vals = [v.strip().replace(",", ".") for v in mags.split(";") if v.strip()] or [""]
            tvals = [v.strip() for v in q_tampon.split(";") if v.strip()] if tampon else [None]
            new = []
            for v in vals:
                for tv in tvals:
                    n = nom_s + (f"_{v}" if len(vals) > 1 or v else "") + (f"_tampon{tv}" if tv else "")
                    new.append({"scenario": n, "perturbation": pert, "target": ";".join(cible) or None,
                                "site": ";".join(site) or None, "from_period": t0,
                                "to_period": t1 or None, "magnitude": float(v) if v else None, "prob": prob})
                    if tv:
                        new.append({"scenario": n, "perturbation": "safety_stock", "target": ";".join(cible),
                                    "magnitude": float(tv)})
            st.session_state["scen"] = normaliser_scen(pd.concat([st.session_state["scen"],
                                                                  normaliser_scen(pd.DataFrame(new))],
                                                                 ignore_index=True))
            st.session_state["scen_v"] += 1
            st.rerun()

    ed = st.data_editor(
        st.session_state["scen"], num_rows="dynamic", **PLEIN, height=380,
        key=f"scen_ed_{st.session_state['scen_v']}",
        column_config={
            "scenario": st.column_config.TextColumn(tr("Scénario"), required=True),
            "perturbation": st.column_config.SelectboxColumn("Perturbation", options=list(PERTURBATIONS),
                                                             required=True),
            "target": st.column_config.TextColumn(tr("Cible"),
                                                  help=tr("Séparer plusieurs cibles par « ; ». Vide = toutes.")),
            "site": st.column_config.TextColumn("Site", help=tr("Uniquement pour site_crew_loss")),
            "from_period": st.column_config.NumberColumn(tr("Début"), min_value=1, step=1),
            "to_period": st.column_config.NumberColumn(tr("Fin"), min_value=1, step=1),
            "magnitude": st.column_config.NumberColumn(tr("Ampleur")),
            "prob": st.column_config.NumberColumn("Prob.", min_value=0.0, max_value=1.0),
        })
    st.session_state["scen"] = ed

    # vérifications
    msgs = []
    for _i, r in ed.dropna(subset=["perturbation"]).iterrows():
        opts = cibles_pour(r["perturbation"], L) if r["perturbation"] in PERTURBATIONS else []
        if isinstance(r["target"], str) and r["target"].strip() not in ("", "*"):
            bad = [t for t in r["target"].split(";") if t.strip() not in opts]
            if bad:
                msgs.append(tr("« {s} » : cible inconnue dans l'instance : {b}", s=r["scenario"], b=", ".join(bad)))
    for m in msgs:
        st.warning(m)
    st.caption(tr("{n} scénarios, {l} lignes.", n=ed["scenario"].nunique(), l=len(ed)))

    c1, c2, c3 = st.columns([3, 1, 1])
    nf = c1.text_input(tr("Enregistrer la bibliothèque sous"),
                       "" if choix.startswith("(") else choix.replace(".xlsx", ""))
    if c2.button(tr("Enregistrer"), type="primary", **PLEIN) and nf.strip():
        nom_f = nf.strip().replace(".xlsx", "") + ".xlsx"
        ed.to_excel(os.path.join(D_SCEN, nom_f), index=False)
        st.session_state["_scen_charge"] = nom_f
        st.session_state["_scen_suivant"] = nom_f
        st.rerun()
    buf = io.BytesIO()
    ed.to_excel(buf, index=False)
    c3.download_button(tr("Télécharger"), buf.getvalue(), file_name=(nf or "scenarios") + ".xlsx",
                       **PLEIN)

    with st.expander(tr("Référence des perturbations")):
        st.table(pd.DataFrame([{"Code": k, "Perturbation": tr(v[0]), tr("Cible"): tr(v[1]), tr("Ampleur"): tr(v[2]),
                                tr("Effet"): tr(v[3])} for k, v in PERTURBATIONS.items()]).set_index("Code"))

# ============================================================================
# 3. LANCER
# ============================================================================
elif page == "explore_run":
    nom, f = instance_courante()
    st.markdown(f'<div class="ad-lp-head">🚀 Launch Pad</div>'
                f'<div class="ad-lp-sub">‹ {tr("Nouvelle exécution")}</div>', unsafe_allow_html=True)
    if st.session_state.get("modifie"):
        st.warning(tr("L'instance a des modifications non enregistrées : le modèle utilisera le fichier enregistré. "
                      "Enregistrez-la d'abord (BUILD › « Tables d'entrée »)."))
    c_form, c_info = st.columns([1.35, 1])

    hz_def = 900
    if "global_parameters" in f:
        gp = f["global_parameters"].set_index("parameter")["value"]
        hz_def = int(gp.get("max_completion_estimate", 900))
    PRESETS = LC.PRESETS

    with c_form:
        # --- modèle + options
        st.markdown(f'<div class="ad-lp-lab">{tr("Modèle")}</div>', unsafe_allow_html=True)
        m1, m2 = st.columns([3, 1])
        mods = [m for m in MODELES if os.path.exists(os.path.join(D_MOD, m))]
        modele = choix_memo(m1.selectbox, tr("Modèle"), mods, "lp_modele",
                            format_func=lambda m: tr(MODELES[m]["nom"]), label_visibility="collapsed",
                            help=LC.aide("modele"))
        with m2.popover("⚙ " + tr("Options"), **PLEIN):
            pre = choix_memo(st.radio, tr("Préréglage"), list(PRESETS), "lp_pre", format_func=tr,
                             index=list(PRESETS).index(LC.PRESET_DEFAUT), help=LC.aide("preset"))
            p_ = PRESETS[pre] or (30, 40, "1", None)
            pop = st.number_input(tr("Taille de la population"), 4, 500, p_[0], disabled=pre != "Personnalisé",
                                  help=LC.aide("population"))
            gen = st.number_input(tr("Nombre de générations"), 1, 2000, p_[1], disabled=pre != "Personnalisé",
                                  help=LC.aide("generations"))
            stall = st.number_input(tr("Arrêt après stagnation (générations sans amélioration)"), 1, 500, 25, help=LC.aide("stagnation"))
            graines = st.text_input(tr("Graines (réplications)"), p_[2], help=LC.aide("graines"))
            modes_libres = st.checkbox(tr("Modes d'exécution libres (multimode : le choix du mode devient un levier)"), True,
                                       help=LC.aide("modes"))
            st.caption(tr("Durées indicatives sur l'instance 10 sites avec calendrier de livraisons (≈ 0,5 s par décodage)."))
        st.caption(tr(PRESETS_DESC.get(modele, "")))
        eps = None
        if MODELES[modele]["epsilon"]:
            lab, dv = MODELES[modele]["epsilon"]
            if "Délai" in lab:
                dv = float(hz_def)
            eps = st.number_input(tr(lab), value=float(dv), key=f"eps_{modele}",
                                  help=tr("Sur l'instance 10 sites, la minimisation du coût repousse les montages vers "
                                          "la fin : un délai maximal inférieur à ~900 périodes donne des plans infaisables."))

        # --- plan de base (reprise d'un plan existant)
        st.markdown(f'<div class="ad-lp-lab">{tr("Plan de base")}</div>', unsafe_allow_html=True)
        reutil = plans_reutilisables(modele, nom)
        AUCUN = "(optimiser un nouveau plan de base)"
        if not reutil:
            st.markdown(f'<div class="ad-lp-box"><b>{tr("Aucun plan de base réutilisable")}</b><br>'
                        f'{tr("Pour repartir d’un plan existant (replanification sans réoptimiser le plan de base), "
                              "lancez d’abord ce modèle sur cette instance : les exécutions faites avec cette version "
                              "enregistrent leur plan de base.")}</div>', unsafe_allow_html=True)
        plan_base = choix_memo(st.selectbox, tr("Plan de base"), [AUCUN] + reutil, "lp_base", format_func=tr,
                               disabled=not reutil, label_visibility="collapsed",
                                 help=tr("Un plan de base existant évite de le réoptimiser : seuls les scénarios "
                                         "sont évalués (et réoptimisés si la replanification est cochée)."))

        # --- horizon
        st.markdown(f'<div class="ad-lp-lab">{tr("Horizon de planification")}</div>', unsafe_allow_html=True)
        h1, h2, h3 = st.columns([2, 0.5, 2])
        h1.number_input(tr("Période de début"), value=1, disabled=True,
                        help=tr("Le modèle commence toujours à la période 1."))
        h2.markdown('<div class="ad-lp-arrow">»»</div>', unsafe_allow_html=True)
        hz = h3.number_input(tr("Horizon de planification H (dernière période)"), 10, 5000, hz_def, help=LC.aide("horizon"))

        # --- scénarios
        st.markdown(f'<div class="ad-lp-lab">{tr("Scénarios")}</div>', unsafe_allow_html=True)
        sc = st.session_state.get("scen")
        if sc is None:
            fic = fichiers(D_SCEN)
            sc = pd.read_excel(os.path.join(D_SCEN, "scen_B.xlsx")) if "scen_B.xlsx" in fic \
                else pd.DataFrame(columns=COL_SCEN)
            st.caption(tr("Scénarios de scen_B.xlsx (modifiables dans BUILD › « Scénarios »)."))
        sc = sc.dropna(subset=["scenario", "perturbation"])
        exclus = []
        if not MODELES[modele]["livraisons"]:
            exclus = sorted(sc[sc["perturbation"].isin(LIVRAISON)]["scenario"].unique())
            sc = sc[~sc["scenario"].isin(exclus)]
        noms = list(dict.fromkeys(sc["scenario"]))
        cles_sc = {n_: "lp_sc_" + str(n_) for n_ in noms}
        for i_, n_ in enumerate(noms):
            st.session_state.setdefault(cles_sc[n_], i_ < 3)

        def tout(val):
            for k_ in cles_sc.values():
                st.session_state[k_] = val

        with st.container(border=True):
            s1, s2 = st.columns([1, 2])
            tous = all(st.session_state[k_] for k_ in cles_sc.values()) if noms else False
            if s1.checkbox(tr("Tout sélectionner"), value=tous, key=f"lp_all_{tous}") != tous:
                tout(not tous)
                st.rerun()
            rech = s2.text_input(tr("Rechercher"), placeholder="🔎 " + tr("Rechercher"),
                                 label_visibility="collapsed", key="lp_rech").strip().lower()
            with st.container(height=260, border=False):
                for n_ in noms:
                    if rech and rech not in str(n_).lower():
                        continue
                    lignes_n = sc[sc["scenario"] == n_]
                    desc = " + ".join(tr(PERTURBATIONS.get(p_, (p_,))[0]) for p_ in lignes_n["perturbation"])
                    st.checkbox(f"**{n_}** · {desc}", key=cles_sc[n_])
                if not noms:
                    st.caption(tr("Aucun scénario : composez-en dans BUILD › « Scénarios »."))
            if exclus:
                st.caption(tr("Exclus (perturbations de livraison) : ") + ", ".join(exclus))
        sel = [n_ for n_ in noms if st.session_state.get(cles_sc[n_])]
        # --- expérience P1 (planification intégrée vs découplée)
        exp_p1 = None
        with st.container(border=True):
            p1_on = st.checkbox("🔗 " + tr("Expérience P1 : comparer les façons de planifier (intégré, projet par "
                                           "projet, hiérarchique)"), False, key="lp_p1",
                                help=tr("Teste la proposition P1 (QR1) : le plan intégré multi-projets est comparé à "
                                        "une planification projet par projet et à une planification hiérarchique "
                                        "(production → transport → montage), sur le plan de base et sur chaque "
                                        "scénario choisi. Résultats dans ANALYZE › « Intégration (P1) »."))
            if p1_on:
                import integration_p1 as P1M
                pl_ = st.multiselect(tr("Façons de planifier comparées au plan intégré"),
                                     ["projet", "sequentiel", "hierarchique"], ["projet", "sequentiel"],
                                     format_func=lambda k: tr(P1M.NOMS_PLANS[k]), key="lp_p1_plans")
                dl_txt = st.text_input(tr("Délais de détection Δ des perturbations (périodes, plan intégré)"),
                                       "0 10 30", key="lp_p1_deltas",
                                       help=tr("Le plan intégré est replanifié à t = début de la perturbation + Δ. "
                                               "Un Δ plus long représente une visibilité plus faible."))
                meca = st.checkbox(tr("Test de mécanisme : plan hiérarchique avec livraisons juste-à-temps"), True,
                                   key="lp_p1_meca", disabled="hierarchique" not in pl_)
                try:
                    deltas_ = sorted({int(v) for v in dl_txt.replace(",", " ").split()}) or [0]
                except ValueError:
                    deltas_ = [0]
                    st.error(tr("Délais : entiers séparés par des espaces."))
                if "hierarchique" in pl_ and "min_time" not in modele:
                    st.warning(tr("Le plan hiérarchique demande un modèle « Minimiser la durée »."))
                exp_p1 = {"plans": ["integre"] + pl_, "deltas": deltas_, "mecanisme": meca}
                st.caption(tr("Hypothèses : priorité entre projets par échéance (projet par projet) ; séquentiel "
                              "par phases selon le modèle exact de Y. Hamouda (aucune livraison avant la fin de toute "
                              "la production, aucun montage avant la fin du transport vers le site) ; usine en "
                              "production poussée et lots maximaux (hiérarchique) ; même population et mêmes "
                              "générations pour chaque décideur."))
        replan = st.checkbox(tr("Réordonnancer après chaque perturbation (comparer absorption et adaptation)"), True,
                             help=LC.aide("replan"))
        t_replan = st.number_input(tr("Date de détection t de la perturbation (réordonnancement en cours de projet)"),
                                   0, 5000, 0, disabled=not replan, help=LC.aide("t_replan"), key="lp_t_replan")

    try:
        lg = [int(x) for x in graines.replace(",", " ").split()]
    except ValueError:
        lg = []
    base_existante = plan_base != AUCUN
    n_opt = len(lg) * ((0 if base_existante else 1) + (len(sel) if replan else 0))
    if exp_p1:
        n_sites_ = int(f["site_parameters"].shape[0]) if "site_parameters" in f else 10
        n_opt = len(lg) * (1 + (n_sites_ if "projet" in exp_p1["plans"] else 0)
                           + (1 if "hierarchique" in exp_p1["plans"] else 0)
                           + (1 if "sequentiel" in exp_p1["plans"] else 0) + len(sel) * len(exp_p1["deltas"]))
    t_opt = LC.duree_optimisation(pop, gen, MODELES[modele]["livraisons"])

    with c_info:
        with st.container(border=True):
            st.markdown(f'<div class="ad-lp-lab">{tr("Résumé")}</div>', unsafe_allow_html=True)
            st.markdown(
                f"- {tr('Modèle')} : **{tr(MODELES[modele]['nom'])}**\n"
                f"- Instance : `{nom}`\n"
                f"- {tr('Plan de base')} : {tr('existant') + ' (' + plan_base + ')' if base_existante else tr('à optimiser')}\n"
                f"- {tr('Horizon')} : 1 → {int(hz)}\n"
                f"- {tr('Scénarios')} : {len(sel)} · {tr('graines')} : {' '.join(map(str, lg)) or '—'}\n"
                f"- GA : pop {int(pop)} × {int(gen)} {tr('générations')}")
            st.metric(tr("Optimisations à lancer"), n_opt,
                      help=tr("Une par graine pour le plan de base, plus une par scénario et par graine avec "
                              "replanification."))
            st.caption(tr("Durée estimée : ≈ {m:.0f} min (≈ {s:.0f} s par optimisation, plus le décodage des "
                          "scénarios).", m=n_opt * t_opt / 60, s=t_opt))
            if not lg:
                st.error(tr("Graines : entiers séparés par des espaces."))
            etiquette = st.text_input(tr("Nom de l'exécution"), f"{modele.split('_')[3]}_{len(sel)}scen")
            go_ = st.button("🚀 " + tr("Lancer"), type="primary", disabled=not lg, key="lp_run", **PLEIN)
        if go_:
            cfg = {"modele": os.path.join(D_MOD, modele), "instance": os.path.join(D_DONNEES, nom),
                   "horizon": int(hz), "population": int(pop), "generations": int(gen),
                   "arret_stagnation": int(stall), "graines": lg, "modes_libres": modes_libres, "elite": p_[3],
                   "replanification": replan, "t_replanif": int(t_replan) or None, "epsilon": eps,
                   "plan_base": plan_base if base_existante else None,
                   "scenarios": json.loads(sc[sc["scenario"].isin(sel)].to_json(orient="records"))}
            if exp_p1:
                cfg["experience_p1"] = exp_p1
                cfg["plan_base"] = None
            st.session_state["execution"] = LC.creer_execution(ICI, D_RES, cfg, etiquette)
            st.success(tr("Calcul lancé. Il continue même si vous fermez la page ; suivez-le ci-dessous ou dans "
                          "EXPLORE › « Suivi des exécutions »."))
        suivi_execution()

# ============================================================================
# 4. RÉSULTATS
# ============================================================================
elif page == "analyze_res":
    st.header(tr("Tables de résultats"))
    runs = sorted([d for d in os.listdir(D_RES) if os.path.isdir(os.path.join(D_RES, d))],
                  key=lambda d: os.path.getmtime(os.path.join(D_RES, d)), reverse=True)

    def statut(d):
        try:
            return json.load(open(os.path.join(D_RES, d, "etat.json")))["statut"]
        except Exception:  # noqa: BLE001
            return "?"
    fini = [d for d in runs if os.path.exists(os.path.join(D_RES, d, "resultats.xlsx"))]
    if not fini:
        st.info(tr("Aucun résultat pour l'instant. Lancez le modèle dans EXPLORE › « Lancer le modèle »."))
        en_cours = [d for d in runs if statut(d) == "en_cours"]
        if en_cours:
            st.caption(tr("En cours : ") + ", ".join(en_cours))
        st.stop()
    defaut = st.session_state.get("execution")
    run = st.selectbox(tr("Exécution"), fini, index=fini.index(defaut) if defaut in fini else 0)
    dos = os.path.join(D_RES, run)
    X = pd.read_excel(os.path.join(dos, "resultats.xlsx"), sheet_name=None)
    res, synth, par = X["Resultats"], X["Synthese"], X["Parametres"].iloc[0]
    plans = pickle.load(open(os.path.join(dos, "plans.pkl"), "rb"))
    cfg = json.load(open(os.path.join(dos, "config.json"), encoding="utf-8"))
    st.caption(tr("{mod} · instance {inst} · pop {pop}, {gen} générations, graines {gr} · modes libres : {ml} · "
                  "durée {d:.1f} min", mod=tr(MODELES.get(par["Modele"], {}).get("nom", par["Modele"])),
                  inst=par["Instance"], pop=par["Population"], gen=par["Generations"], gr=par["Graines"],
                  ml=tr("oui") if par.get("Modes_libres") else tr("non"), d=par["Duree_s"] / 60))
    try:
        ich = cfg["instance"]
        if not os.path.exists(ich):  # exécution déplacée (ex. démo du dépôt) : chercher dans donnees/
            ich = os.path.join(D_DONNEES, os.path.basename(ich))
        sp = pd.read_excel(ich, sheet_name="site_parameters").set_index("site")
    except Exception:  # noqa: BLE001
        sp = pd.DataFrame()

    onglets = st.tabs([tr("Vue d'ensemble"), tr("Comparaison des scénarios"), "Gantt", tr("Sites"),
                       tr("Tableaux"), tr("Comparer des exécutions")])

    # --- Vue d'ensemble
    with onglets[0]:
        b = res[res["Plan"] == "base"]
        c = st.columns(4)
        c[0].metric(tr("Durée totale T (plan de base)"), tr("{v:.0f} périodes", v=b["T_global_max"].mean()),
                    help=tr("Moyenne sur les graines"))
        c[1].metric(tr("Coût total C (plan de base)"), esp(f"{b['C_total'].mean():,.0f}"))
        c[2].metric(tr("Plans de base faisables"), f"{b['Faisable'].mean():.0%}")
        c[3].metric(tr("Scénarios évalués"), res.loc[res["Scenario"] != "BASE", "Scenario"].nunique())
        cc = ["Cout_stock_usine", "Cout_transport", "Cout_stock_site", "Cout_assemblage", "Cout_retard"]
        lc = [tr(x) for x in ["Stock usine", "Transport", "Stock site", "Montage", "Pénalités de retard"]]
        fig = go.Figure()
        m = b[cc].mean()
        for i, (k, l) in enumerate(zip(cc, lc)):
            fig.add_bar(y=[L_PLAN["base"]], x=[m[k]], name=l, orientation="h", marker_color=CAT[i],
                        marker_line=dict(color="white", width=2),
                        hovertemplate=l + " : %{x:,.0f}<extra></extra>")
        fig.update_layout(barmode="stack", height=180, title=tr("Décomposition du coût du plan de base"),
                          margin=dict(t=40, b=20, l=10, r=10), plot_bgcolor="white",
                          legend=dict(orientation="h", y=-0.3))
        st.plotly_chart(fig, **PLEIN)
        if (res["Scenario"] != "BASE").any():
            s2 = synth[synth["Scenario"] != "BASE"].copy()
            _g = res[res["Plan"] != "base"].groupby(["Scenario", "Plan"])
            if "dT_%" in res:
                s2["icT"] = [_g["dT_%"].agg(LC.ic95).get((a_, b_)) for a_, b_ in zip(s2["Scenario"], s2["Plan"])]
                s2["icC"] = [_g["dC_%"].agg(LC.ic95).get((a_, b_)) for a_, b_ in zip(s2["Scenario"], s2["Plan"])]
            else:
                s2["icT"] = s2["icC"] = np.nan
            s2["Plan"] = s2["Plan"].map(L_PLAN)
            s2["Taux_faisable"] = 100 * s2["Taux_faisable"]
            cF, cT, cdT, cdTp, cC, cdC, cdCp = (tr(x) for x in ["Faisable", "T moyen", "ΔT vs base", "ΔT %",
                                                                "C moyen", "ΔC vs base", "ΔC %"])
            cIT, cIC = tr("± IC 95 % (ΔT %)"), tr("± IC 95 % (ΔC %)")
            st.dataframe(s2[["Scenario", "Plan", "n", "Taux_faisable", "T_moy", "dT_moy", "dT_pct_moy", "icT", "C_moy",
                             "dC_moy", "dC_pct_moy", "icC"]].rename(columns={
                "Scenario": tr("Scénario"), "n": tr("Graines"), "Taux_faisable": cF, "T_moy": cT, "dT_moy": cdT,
                "dT_pct_moy": cdTp, "icT": cIT, "C_moy": cC, "dC_moy": cdC, "dC_pct_moy": cdCp, "icC": cIC}),
                **PLEIN, hide_index=True,
                column_config={cF: st.column_config.NumberColumn(format="%.0f %%"),
                               cT: st.column_config.NumberColumn(format="%.1f"),
                               cdT: st.column_config.NumberColumn(format="%+.1f"),
                               cdTp: st.column_config.NumberColumn(format="%+.1f %%"),
                               cC: st.column_config.NumberColumn(format=F_MILLIERS),
                               cdC: st.column_config.NumberColumn(format="%+.0f"),
                               cdCp: st.column_config.NumberColumn(format="%+.1f %%"),
                               cIT: st.column_config.NumberColumn(format="± %.1f", help=tr("Demi-largeur de l'intervalle de confiance à 95 % entre graines (vide avec une seule graine).")),
                               cIC: st.column_config.NumberColumn(format="± %.1f")})
            inf = res[(~res["Faisable"].astype(bool))]
            if not inf.empty:
                st.warning(tr("Plans infaisables (T et C non interprétables) : ") + "; ".join(
                    f"{r.Scenario} / {L_PLAN[r.Plan]} / {tr('graine')} {r.Graine} ({r.Type_violation})"
                    for r in inf.itertuples()))

    # --- Comparaison
    with onglets[1]:
        s2 = synth[synth["Scenario"] != "BASE"]
        if s2.empty:
            st.info(tr("Cette exécution ne contient que le plan de base."))
        else:
            INDS = {"Écart de durée ΔT (périodes)": ("dT_moy", "dT_vs_base"), "Écart de coût ΔC": ("dC_moy", "dC_vs_base"),
                    "Écart de durée ΔT (%)": ("dT_pct_moy", "dT_%"), "Écart de coût ΔC (%)": ("dC_pct_moy", "dC_%")}
            pres = choix_memo(st.radio, tr("Présentation"), ["ecart", "valeurs"], "cmp_pres", horizontal=True,
                              format_func=lambda v: tr({"ecart": "Écart au plan de base (barres)",
                                                        "valeurs": "Valeurs, avec le plan de base en référence"}[v]))
            if pres == "valeurs":
                comparer_valeurs_base(res, s2)
            else:
                ind = st.radio(tr("Indicateur"), list(INDS), horizontal=True, format_func=tr)
                col, par_graine = INDS[ind]
                ic_ = (res[res["Plan"] != "base"].groupby(["Scenario", "Plan"])[par_graine].agg(LC.ic95)
                       if par_graine in res else pd.Series(dtype=float))
                fig = go.Figure()
                for p in ["sans_replanif", "avec_replanif"]:
                    d = s2[s2["Plan"] == p]
                    if d.empty:
                        continue
                    fig.add_bar(y=d["Scenario"], x=d[col], name=L_PLAN[p], orientation="h", marker_color=C_PLAN[p],
                                error_x=dict(type="data", array=[ic_.get((s_, p), 0) for s_ in d["Scenario"]],
                                             color="#605e5c", thickness=1.2, width=4)
                                if len(ic_) and d["n"].max() > 1 else None,
                                hovertemplate="%{y}<br>" + L_PLAN[p] + " : %{x:,.1f}<extra></extra>")
                fig.update_layout(barmode="group", height=120 + 50 * s2["Scenario"].nunique(), plot_bgcolor="white",
                                  title=tr("{ind} par rapport au plan de base, par scénario", ind=tr(ind)),
                                  legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0),
                                  margin=dict(t=90, b=30, l=10, r=10), bargap=0.3, bargroupgap=0.1)
                fig.update_yaxes(autorange="reversed")
                fig.update_xaxes(gridcolor=GRIS, zeroline=True, zerolinecolor="#9e9e9e")
                st.plotly_chart(fig, **PLEIN)
                if (res["Graine"].nunique() > 1):
                    st.caption(tr("Barres d'erreur : intervalle de confiance à 95 % de la moyenne entre graines (loi de "
                                  "Student). Un intervalle qui contient 0 signifie que l'effet n'est pas établi avec ce "
                                  "nombre de graines."))
                if "Valeur_replanif" in X:
                    v = X["Valeur_replanif"].groupby("Scenario", sort=False)[["Gain_T_replanif", "Gain_C_replanif"]].mean()
                    v = v.reindex(s2["Scenario"].unique())
                    c1, c2 = st.columns(2)
                    for cc_, (k, t) in zip([c1, c2], [("Gain_T_replanif", "Valeur de la replanification : gain de durée"),
                                                      ("Gain_C_replanif", "Valeur de la replanification : gain de coût")]):
                        fg = go.Figure(go.Bar(y=v.index, x=v[k], orientation="h", marker_color=C_PLAN["avec_replanif"],
                                              hovertemplate="%{y} : %{x:,.1f}<extra></extra>"))
                        fg.update_layout(title=tr(t), height=100 + 40 * len(v),
                                         plot_bgcolor="white", margin=dict(t=40, b=20, l=10, r=10))
                        fg.update_yaxes(autorange="reversed")
                        fg.update_xaxes(gridcolor=GRIS)
                        cc_.plotly_chart(fg, **PLEIN)
                    st.caption(tr("Gain = indicateur sans replanification − indicateur avec replanification "
                                  "(positif = la réoptimisation aide)."))

    # --- Gantt
    with onglets[2]:
        cles = list(plans)
        sc_ = st.selectbox(tr("Scénario"), list(dict.fromkeys(k[0] for k in cles)), key="g_sc")
        c1, c2 = st.columns(2)
        gr = c1.selectbox(tr("Graine"), sorted({k[1] for k in cles if k[0] == sc_}), key="g_gr")
        pl = c2.selectbox("Plan", [k[2] for k in cles if k[0] == sc_ and k[1] == gr], format_func=L_PLAN.get,
                          key="g_pl")
        s = plans[(sc_, gr, pl)]
        P, T, A = (pd.DataFrame(s[k] or []) for k in ["production", "transport", "assembly"])
        st.markdown(esp(tr("**T = {t:.0f} périodes · C = {c:,.0f}**", t=s["raw_time"], c=s["raw_cost"]))
                    + ("" if s["penalty"] <= 1e-6 else " · ⚠️ " + tr("plan infaisable")))
        from gantt import onglet_gantt
        onglet_gantt(plans, sp, (sc_, gr, pl), L_PLAN)
        st.download_button(tr("Télécharger l'ordonnancement de ce plan (Excel)"),
                           excel_bytes({"Production": P, "Transport": T, tr("Montage"): A}),
                           file_name=f"{tr('ordonnancement')}_{sc_}_{gr}_{pl}.xlsx")

    # --- Sites
    with onglets[3]:
        cles = list(plans)
        choix = st.multiselect(tr("Plans à comparer"), cles, default=[k for k in cles if k[1] == cles[0][1]][:3],
                               format_func=lambda k: f"{k[0]} · {L_PLAN[k[2]]} · {tr('graine')} {k[1]}")
        if choix:
            fig = go.Figure()
            allsites = sorted({p_ for k in choix for p_ in plans[k]["site_completion"]}, key=lambda x: (len(x), x))
            for i, k in enumerate(choix):
                sc_ = plans[k]["site_completion"]
                fig.add_scatter(x=[sc_.get(p_) for p_ in allsites], y=allsites, mode="markers",
                                name=f"{k[0]} · {L_PLAN[k[2]]}", marker=dict(size=10, color=CAT[i % 8],
                                                                         line=dict(color="white", width=2)),
                                hovertemplate="%{y} : " + tr("fin") + " %{x}<extra>" + k[0] + "</extra>")
            if not sp.empty:
                fig.add_scatter(x=[sp.loc[p_, "deadline"] if p_ in sp.index else None for p_ in allsites],
                                y=allsites, mode="markers", name=tr("Échéance"),
                                marker=dict(symbol="line-ns", size=18, line=dict(width=2, color="#1f1f1f")))
            fig.update_layout(title=tr("Date de fin par site et échéance"), height=120 + 35 * len(allsites),
                              plot_bgcolor="white", margin=dict(t=50, b=30, l=10, r=10),
                              legend=dict(orientation="h", y=-0.15), xaxis_title=tr("Période"))
            fig.update_yaxes(autorange="reversed")
            fig.update_xaxes(gridcolor=GRIS)
            st.plotly_chart(fig, **PLEIN)
            tab = pd.DataFrame({f"{k[0]} · {k[2]} · g{k[1]}": plans[k]["site_completion"] for k in choix})
            if not sp.empty:
                tab.insert(0, tr("Échéance"), sp["deadline"])
            st.dataframe(tab, **PLEIN)

    # --- Tableaux
    with onglets[4]:
        for k, v in X.items():
            with st.expander(k, expanded=k == "Synthese"):
                st.dataframe(v, **PLEIN, hide_index=True)
        st.download_button(tr("Télécharger resultats.xlsx"), open(os.path.join(dos, "resultats.xlsx"), "rb").read(),
                           file_name=f"resultats_{run}.xlsx")

    # --- Comparer des exécutions
    with onglets[5]:
        st.caption(tr("Compare les plans de base de plusieurs exécutions (ex. min durée vs min coût, "
                      "instance d'origine vs instance modifiée, modes libres ou imposés)."))
        sel = st.multiselect(tr("Exécutions"), fini, default=fini[:2])
        lignes = []
        cE, cTm, cCm, cFa = tr("Exécution"), tr("T moyen"), tr("C moyen"), tr("Faisable")
        for d in sel:
            try:
                Y = pd.read_excel(os.path.join(D_RES, d, "resultats.xlsx"), sheet_name=None)
            except Exception:  # noqa: BLE001
                continue
            pa, rb = Y["Parametres"].iloc[0], Y["Resultats"]
            rb = rb[rb["Plan"] == "base"]
            lignes.append({cE: d, tr("Objectif"): pa["Objectif"], "Instance": pa["Instance"],
                           tr("Modes libres"): pa.get("Modes_libres"), cTm: rb["T_global_max"].mean(),
                           cCm: rb["C_total"].mean(), cFa: 100 * rb["Faisable"].mean(),
                           tr("Pénalités retard"): rb["Cout_retard"].mean(), tr("Voyages"): rb["Nb_voyages"].mean()})
        if lignes:
            cmp_ = pd.DataFrame(lignes)
            st.dataframe(cmp_, hide_index=True, **PLEIN,
                         column_config={cCm: st.column_config.NumberColumn(format=F_MILLIERS),
                                        cTm: st.column_config.NumberColumn(format="%.1f"),
                                        cFa: st.column_config.NumberColumn(format="%.0f %%")})
            if len(cmp_) > 1:
                c1, c2 = st.columns(2)
                for cc_, k in zip([c1, c2], [cTm, cCm]):
                    fg = go.Figure(go.Bar(y=cmp_[cE], x=cmp_[k], orientation="h", marker_color=CAT[0]))
                    fg.update_layout(title=tr("{k} du plan de base", k=k), height=100 + 40 * len(cmp_),
                                     plot_bgcolor="white", margin=dict(t=40, b=20, l=10, r=10))
                    fg.update_yaxes(autorange="reversed")
                    fg.update_xaxes(gridcolor=GRIS)
                    cc_.plotly_chart(fg, **PLEIN)

# ============================================================================
# 5. CARTE
# ============================================================================
elif page == "analyze_base":
    from base_resultats import page_base
    page_base({"D_RES": D_RES, "D_DONNEES": D_DONNEES, "PLEIN": PLEIN, "L_PLAN": L_PLAN})

elif page == "analyze_map":
    from carte import page_carte
    page_carte({"D_DONNEES": D_DONNEES, "D_RES": D_RES, "CAT": CAT, "L_PLAN": L_PLAN, "PLEIN": PLEIN})

# ============================================================================
# 6. TABLEAU DE BORD
# ============================================================================
elif page == "analyze_dash":
    from tableau_bord import page_tableau
    page_tableau({"D_DONNEES": D_DONNEES, "D_RES": D_RES, "PLEIN": PLEIN})

# ============================================================================
# COMPARAISON ET RÉSILIENCE
# ============================================================================
elif page == "analyze_resil":
    from resilience import page_resilience
    page_resilience({"D_RES": D_RES, "D_DONNEES": D_DONNEES, "PLEIN": PLEIN})

elif page == "analyze_p1":
    from p1_integration_page import page_p1
    page_p1({"D_RES": D_RES, "D_DONNEES": D_DONNEES, "PLEIN": PLEIN})

# ============================================================================
# 7. MAQUETTE BIM (IFC)
# ============================================================================
elif page == "analyze_bim":
    nom, f = instance_courante()
    from bim import page_analyze_bim
    page_analyze_bim({"instance": nom, "feuilles": f, "D_DONNEES": D_DONNEES, "D_RES": D_RES, "PLEIN": PLEIN,
                      "L_PLAN": L_PLAN})

# ============================================================================
# BUILD · CHANGEMENTS DE DESIGN
# ============================================================================
elif page == "build_design":
    nom, f = instance_courante()
    from design import page_build_design
    page_build_design({"instance": nom, "feuilles": f, "D_DONNEES": D_DONNEES, "PLEIN": PLEIN,
                       "excel_bytes": excel_bytes, "entete_table": entete_table})

# ============================================================================
# BIBLIOTHÈQUE DE MODÈLES (accueil)
# ============================================================================
elif page == "guide":
    from guide import page_guide
    page_guide({"MODELES": MODELES, "D_SCEN": D_SCEN, "D_RES": D_RES, "D_MOD": D_MOD, "D_DONNEES": D_DONNEES,
                "ICI": ICI, "PRESETS_DESC": PRESETS_DESC, "PERTURBATIONS": PERTURBATIONS, "LIVRAISON": LIVRAISON,
                "COL_SCEN": COL_SCEN, "fichiers": fichiers, "normaliser_scen": normaliser_scen,
                "instance_courante": instance_courante, "suivi_execution": suivi_execution, "aller": aller,
                "rapport": lambda run: __import__("rapport").boutons_rapport(D_RES, run, D_DONNEES, cle="gd_rap"),
                "bibliotheque_perturbations": lambda cle: __import__("perturbations_corpus").page_bibliotheque(
                    {"D_SCEN": D_SCEN, "sites": listes_instance(instance_courante()[1])["sites"]}, cle=cle)})

elif page == "bienvenue":
    from bienvenue import page_bienvenue
    page_bienvenue({"D_DONNEES": D_DONNEES, "D_RES": D_RES, "ICI": ICI, "PLEIN": PLEIN, "aller": aller,
                    "STATUTS": STATUTS})

elif page == "accueil":
    from bibliotheque import page_modeles
    page_modeles({"D_DONNEES": D_DONNEES, "D_RES": D_RES, "PLEIN": PLEIN, "excel_bytes": excel_bytes,
                  "MODELES": MODELES, "STATUTS": STATUTS})

# ============================================================================
# AIDE
# ============================================================================
else:
    st.header(tr("Aide"))
    st.markdown(texte_aide())
