# -*- coding: utf-8 -*-
"""Bibliothèque de perturbations tirée du corpus de revue (construction hors site) et tirage Monte-Carlo.

Chaque entrée relie une source d'incertitude décrite dans le corpus à une perturbation que le modèle de
Y. Hamouda sait représenter (voir run_scenarios.py). Les sources fondent le TYPE de perturbation ;
les probabilités et ampleurs proposées par défaut sont des HYPOTHÈSES de départ, à calibrer (avis
d'experts, données de projets) : le corpus donne des niveaux relatifs (Yang et al., 2021 : échelle de Likert ;
Wuni et al., 2020 : fréquence dans la littérature), pas des probabilités par période.

Tirage : pour chaque scénario Monte-Carlo, chaque perturbation active survient avec sa probabilité ; son
ampleur est tirée uniformément entre min et max, sa date de début uniformément dans [1, fenêtre] et, si la
cible est « un site au hasard », le site est tiré parmi les sites de l'instance.
"""
import os
import random

import pandas as pd
import streamlit as st

from i18n import tr

_VST = tuple(int(x) for x in st.__version__.split(".")[:2])
PL = {"width": "stretch"} if _VST >= (1, 50) else {"use_container_width": True}

# probabilités : faible 0,10 / moyenne 0,25 / élevée 0,40 (HYPOTHÈSES)
BIBLIO = [
    {"id": "SUP1", "nom": "Délai d'approvisionnement long ou incertain", "perturbation": "delivery_random_delay",
     "cible": "acier", "prob": 0.25, "mag_min": 10, "mag_max": 40, "duree": 0, "prob_livraison": 0.5,
     "source": "Yang et al. (2021), SoU 16 « long or uncertain lead time of material supply » ; "
               "Nesarnobari et al. (2024), pénurie de matériaux"},
    {"id": "SUP2", "nom": "Mauvaise performance d'un fournisseur (livraison partielle)",
     "perturbation": "delivery_shortfall", "cible": "acier", "prob": 0.10, "mag_min": 0.2, "mag_max": 0.5,
     "duree": 1, "prob_livraison": None,
     "source": "Yang et al. (2021), SoU 15 « poor performance of material suppliers »"},
    {"id": "USI1", "nom": "Panne ou indisponibilité de machines à l'usine", "perturbation": "prod_capacity_loss",
     "cible": "machine", "prob": 0.25, "mag_min": 0.3, "mag_max": 0.6, "duree": 20, "prob_livraison": None,
     "source": "Yang et al. (2021), SoU 2 « machine breakdowns or unavailable »"},
    {"id": "USI2", "nom": "Manque de main-d'œuvre qualifiée à l'usine", "perturbation": "prod_capacity_loss",
     "cible": "labor", "prob": 0.40, "mag_min": 0.1, "mag_max": 0.3, "duree": 40, "prob_livraison": None,
     "source": "Yang et al. (2021), SoU 1 « lack of skilled workers in factory » ; Wuni et al. (2020)"},
    {"id": "TRA1", "nom": "Transport longue distance, congestion", "perturbation": "travel_time_increase",
     "cible": "*", "prob": 0.25, "mag_min": 0.2, "mag_max": 0.5, "duree": 0, "prob_livraison": None,
     "source": "Yang et al. (2021), SoU 5 et 28 (long-distance transportation, traffic congestion) ; "
               "Nesarnobari et al. (2024), restrictions de transport"},
    {"id": "SIT1", "nom": "Panne de grue / engin de levage sur un chantier", "perturbation": "site_crew_loss",
     "cible": "Hoisting equipment", "site": "(un site au hasard)", "prob": 0.10, "mag_min": 0.3, "mag_max": 0.6,
     "duree": 0, "prob_livraison": None,
     "source": "Wuni et al. (2020), d'après Hsu et al. (2018) : retards de livraison des modules et panne de grue"},
    {"id": "SIT2", "nom": "Intempéries sévères (équipes de montage réduites)", "perturbation": "site_crew_loss",
     "cible": "Operators", "site": "(un site au hasard)", "prob": 0.10, "mag_min": 0.2, "mag_max": 0.5,
     "duree": 0, "prob_livraison": None,
     "source": "Yang et al. (2021), SoU 29 « severe and extreme weather » ; Wuni et al. (2020) ; "
               "Nesarnobari et al. (2024)"},
    {"id": "SIT3", "nom": "Aire de stockage sur site trop petite", "perturbation": "site_stock_capacity",
     "cible": "(un site au hasard)", "prob": 0.25, "mag_min": 0.5, "mag_max": 0.8, "duree": 0, "prob_livraison": None,
     "source": "Yang et al. (2021), SoU 8 « too small overall storage capacity »"},
]
HASARD = "(un site au hasard)"
COLS = ["actif", "id", "nom", "perturbation", "cible", "site", "prob", "mag_min", "mag_max", "duree",
        "prob_livraison", "source"]


def table_defaut():
    df = pd.DataFrame(BIBLIO)
    df["nom"] = df["nom"].map(tr)
    df.insert(0, "actif", True)
    if "site" not in df:
        df["site"] = None
    return df[COLS]


def tirer(lib, n, graine, sites, fenetre, prefixe="MC"):
    """Tire n scénarios Monte-Carlo ; renvoie un DataFrame au format des fichiers de scénarios."""
    rng = random.Random(graine)
    lignes = []
    lib = lib[lib["actif"].astype(bool)]
    for i in range(1, int(n) + 1):
        nom = f"{prefixe}_{i:03d}"
        survenues = []
        for _, e in lib.iterrows():
            if rng.random() >= float(e["prob"] or 0):
                continue
            a, b = float(e["mag_min"]), float(e["mag_max"])
            mag = rng.uniform(min(a, b), max(a, b))
            if e["perturbation"] in ("delivery_random_delay", "delivery_delay"):
                mag = round(mag)
            debut = rng.randint(1, max(1, int(fenetre)))
            duree = int(e["duree"] or 0)
            fin = debut + duree - 1 if duree > 0 else None
            cible = e["cible"]
            site = e.get("site")
            if cible == HASARD:
                cible = rng.choice(sites) if sites else "*"
            if site == HASARD:
                site = rng.choice(sites) if sites else None
            survenues.append({"scenario": nom, "perturbation": e["perturbation"], "target": cible,
                              "site": site if isinstance(site, str) and site else None,
                              "from_period": debut if e["perturbation"] not in ("site_crew_loss", "travel_time_increase",
                                                                                "site_stock_capacity") else None,
                              "to_period": fin, "magnitude": round(mag, 3),
                              "prob": e["prob_livraison"] if pd.notna(e.get("prob_livraison")) else None,
                              "_id": e["id"]})
        if not survenues:  # aucun événement : scénario nominal, conservé pour la distribution
            survenues.append({"scenario": nom, "perturbation": "deadline_shift", "target": "*", "site": None,
                              "from_period": None, "to_period": None, "magnitude": 0.0, "prob": None, "_id": "—"})
        lignes += survenues
    return pd.DataFrame(lignes)


def page_bibliotheque(ctx, cle="bp"):
    """Interface : table éditable de la bibliothèque + tirage. Renvoie le DataFrame des scénarios tirés."""
    st.caption(tr("Chaque ligne relie une source d'incertitude du corpus à une perturbation du modèle. Les sources "
                  "justifient le type de perturbation ; les probabilités et ampleurs par défaut sont des hypothèses "
                  "à calibrer (avis d'experts, données de projets)."))
    k_lib = f"_{cle}_lib"
    if k_lib not in st.session_state:
        st.session_state[k_lib] = table_defaut()
    lib = st.data_editor(
        st.session_state[k_lib], key=f"{cle}_lib_ed", hide_index=True, **PL,
        disabled=["id", "perturbation", "source"],
        column_config={
            "actif": st.column_config.CheckboxColumn(tr("Actif")),
            "nom": st.column_config.TextColumn(tr("Source d'incertitude"), width="medium"),
            "cible": st.column_config.TextColumn(tr("Cible")),
            "site": st.column_config.TextColumn(tr("Site")),
            "prob": st.column_config.NumberColumn(tr("Probabilité par scénario"), min_value=0.0, max_value=1.0,
                                                  step=0.05, format="%.2f",
                                                  help=tr("HYPOTHÈSE à calibrer : faible 0,10 · moyenne 0,25 · élevée 0,40.")),
            "mag_min": st.column_config.NumberColumn(tr("Ampleur min"), format="%g"),
            "mag_max": st.column_config.NumberColumn(tr("Ampleur max"), format="%g"),
            "duree": st.column_config.NumberColumn(tr("Durée (périodes)"), min_value=0, step=1,
                                                   help=tr("0 = tout l'horizon ou un seul événement selon le type.")),
            "prob_livraison": st.column_config.NumberColumn(tr("Prob. par livraison"), format="%.2f"),
            "source": st.column_config.TextColumn(tr("Source (corpus)"), width="large")})

    c1, c2, c3 = st.columns(3)
    n = c1.number_input(tr("Nombre de tirages"), 1, 500, 20, key=f"{cle}_n",
                        help=tr("Chaque tirage devient un scénario MC_001, MC_002… Le calcul coûte une "
                                "optimisation par tirage et par graine si la replanification est cochée."))
    gr = c2.number_input(tr("Graine du tirage"), 0, 10 ** 6, 2026, key=f"{cle}_g")
    fen = c3.number_input(tr("Fenêtre des débuts (périodes)"), 1, 5000, 200, key=f"{cle}_f",
                          help=tr("Les perturbations datées commencent à une période tirée entre 1 et cette valeur."))
    sc = tirer(lib, n, gr, ctx.get("sites", []), fen)
    nb = sc.groupby("scenario")["_id"].apply(lambda s: 0 if list(s) == ["—"] else len(s))
    st.caption(tr("{n} scénarios tirés : {k} sans événement, {m:.1f} événements en moyenne.", n=len(nb),
                  k=int((nb == 0).sum()), m=float(nb.mean())))
    if st.checkbox(tr("Voir les scénarios tirés"), key=f"{cle}_voir"):
        st.dataframe(sc, hide_index=True, **PL, height=300)
    nom_f = st.text_input(tr("Enregistrer sous (scenarios/…xlsx)"), f"mc_{int(n)}_g{int(gr)}", key=f"{cle}_nomf")
    if st.button("💾 " + tr("Enregistrer comme fichier de scénarios"), key=f"{cle}_save"):
        ch = os.path.join(ctx["D_SCEN"], nom_f.replace(".xlsx", "") + ".xlsx")
        sc.drop(columns=["_id"]).to_excel(ch, index=False)
        st.success(tr("Enregistré : {f}", f=os.path.basename(ch)))
    return sc.drop(columns=["_id"])
