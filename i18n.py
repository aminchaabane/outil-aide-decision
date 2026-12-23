# -*- coding: utf-8 -*-
"""Traduction de l'interface (français / English).

Le français est la langue de référence : chaque texte affiché passe par tr("texte français"),
qui renvoie la traduction anglaise quand l'anglais est choisi dans la barre latérale.
Les valeurs internes (options, clés, feuilles Excel, résultats) restent en français ;
seul l'affichage change. Un texte absent du dictionnaire s'affiche en français.

Interface translation (French / English). French is the reference language: every displayed
text goes through tr("French text"), which returns the English translation when English is
selected in the sidebar. Internal values stay in French; a missing entry falls back to French.
"""
import re

import streamlit as st

LANGUES = {"fr": "Français", "en": "English"}


def langue():
    return st.session_state.get("langue", "fr")


def tr(texte, **kw):
    """Texte dans la langue choisie ; les champs {x} sont remplis avec kw."""
    if texte is None:
        return texte
    t = EN.get(texte, texte) if langue() == "en" else texte
    return t.format(**kw) if kw else t


def choix_memo(fn, label, options, memo, index=0, **kw):
    """Menu (selectbox / radio) dont les libellés traduits se mettent à jour au changement de langue.

    La valeur choisie est mémorisée dans st.session_state[memo] ; la clé du widget dépend de la langue,
    ce qui force Streamlit à redessiner les options traduites sans perdre le choix."""
    options = list(options)
    cur = st.session_state.get(memo)
    idx = options.index(cur) if cur in options else index
    v = fn(label, options, index=idx, key=f"_{memo}_{langue()}", **kw)
    st.session_state[memo] = v
    return v


def tr_etape(texte):
    """Étape de calcul écrite par moteur.py (« Graine 1 : plan de base (min_time) »)."""
    if langue() != "en" or not texte:
        return texte
    for a, b in (("Graine", "Seed"), ("plan de base", "base plan"), ("réoptimisation", "re-optimisation")):
        texte = texte.replace(a, b)
    return texte


def texte_aide():
    return AIDE_EN if langue() == "en" else AIDE_FR


EN = {
    # --- barre latérale et pages
    "Aide à la décision": "Decision support",
    "Modèle GA-SSGS de Yassine · usine → transport → montage": "Yassine's GA-SSGS model · factory → transport → assembly",
    "Étape": "Step",
    "Instance (données)": "Instance (data)",
    "1. Données d'entrée": "1. Input data",
    "2. Scénarios de perturbation": "2. Disruption scenarios",
    "3. Lancer le modèle": "3. Run the model",
    "4. Résultats": "4. Results",
    "5. Carte du réseau": "5. Network map",
    "6. Tableau de bord": "6. Dashboard",
    "Aide": "Help",
    "Modifications non enregistrées : ": "Unsaved changes: ",

    # --- 1. données
    "Sites": "Sites",
    "Activités de montage": "Assembly activities",
    "Modules requis": "Required modules",
    "Véhicules": "Vehicles",
    "Matières suivies": "Tracked materials",
    "Domaine": "Domain",
    "Sites et échéances": "Sites and deadlines",
    "Fournisseurs et matières": "Suppliers and materials",
    "Usine": "Factory",
    "Transport": "Transport",
    "Montage sur site": "On-site assembly",
    "Réseau (coordonnées)": "Network (coordinates)",
    "Toutes les feuilles": "All sheets",
    "Feuille": "Sheet",
    "Enregistrer": "Save",
    "Nom de la nouvelle instance": "Name of the new instance",
    "Enregistrer sous": "Save as",
    "Télécharger": "Download",
    "Importer une instance Excel": "Import an Excel instance",
    "Fichier .xlsx au format du modèle de Yassine": ".xlsx file in the format of Yassine's model",
    "Ajouter à la bibliothèque": "Add to the library",
    "Aucune instance. Importez un fichier Excel.": "No instance. Import an Excel file.",
    "Annuler toutes les modifications": "Discard all changes",
    "Choisissez un autre nom : l'instance d'origine est conservée telle quelle.":
        "Choose another name: the original instance is kept unchanged.",
    "Instance enregistrée : donnees/{nf}": "Instance saved: donnees/{nf}",
    "Calendrier d'approvisionnement (quantité livrée par période)": "Supply schedule (quantity delivered per period)",
    "Période": "Period",
    "période": "period",
    "unités": "units",
    # descriptions des feuilles
    "Échéance contractuelle et pénalité de retard par période, par site.":
        "Contractual deadline and delay penalty per period, by site.",
    "Capacité de stockage des modules sur chaque site.": "Module storage capacity at each site.",
    "Coût de stockage d'un module par période sur site.": "Storage cost of one module per period on site.",
    "Calendrier d'approvisionnement : quantité livrée de chaque matière à chaque période "
    "(période 1 = stock initial). Utilisé par les modèles « avec calendrier de livraisons ».":
        "Supply schedule: quantity of each material delivered in each period (period 1 = initial stock). "
        "Used by the \"with delivery schedule\" models.",
    "Quantité totale disponible de chaque matière (modèles sans calendrier).":
        "Total available quantity of each material (models without a schedule).",
    "Consommation de matière par opération de fabrication de module.":
        "Material consumption per module manufacturing operation.",
    "Capacité des ressources renouvelables de l'usine (main-d'œuvre, machines).":
        "Capacity of the factory's renewable resources (labour, machines).",
    "Capacité de production (taille de lot) par type de module.": "Production capacity (batch size) per module type.",
    "Capacité de stockage à l'usine par type de module.": "Factory storage capacity per module type.",
    "Stock initial de modules finis à l'usine et coût de stockage.":
        "Initial stock of finished modules at the factory and storage cost.",
    "Durée de chaque opération de fabrication, par module.": "Duration of each manufacturing operation, by module.",
    "Précédences entre opérations de fabrication.": "Precedences between manufacturing operations.",
    "Ressources d'usine utilisées par chaque opération.": "Factory resources used by each operation.",
    "Flotte : capacité (modules) et coût d'un voyage vers chaque site.":
        "Fleet: capacity (modules) and cost of a trip to each site.",
    "Temps de trajet usine ↔ site (périodes).": "Factory ↔ site travel time (periods).",
    "Quels véhicules peuvent transporter quels modules.": "Which vehicles can carry which modules.",
    "Temps de chargement et de déchargement par module.": "Loading and unloading time per module.",
    "Modules requis par chaque activité de montage.": "Modules required by each assembly activity.",
    "Modes d'exécution des activités de montage : durée et coût par mode.":
        "Execution modes of assembly activities: duration and cost per mode.",
    "Précédences entre activités de montage, par site.": "Precedences between assembly activities, by site.",
    "Ressources renouvelables de montage disponibles sur chaque site.":
        "Renewable assembly resources available at each site.",
    "Ressources non renouvelables disponibles sur chaque site.": "Non-renewable resources available at each site.",
    "Ressources renouvelables de montage utilisées, par activité et mode.":
        "Renewable assembly resources used, by activity and mode.",
    "Ressources non renouvelables de montage consommées, par activité et mode.":
        "Non-renewable assembly resources consumed, by activity and mode.",
    "Paramètres globaux (pondération, bornes de normalisation).": "Global parameters (weighting, normalisation bounds).",
    "Latitude et longitude des nœuds du réseau (pour la carte ; ignorée par le modèle).":
        "Latitude and longitude of the network nodes (for the map; ignored by the model).",

    # --- 2. scénarios
    "Chaque ligne est une perturbation. Plusieurs lignes portant le même nom de scénario se cumulent "
    "(ex. retard + stock tampon).":
        "Each row is a disruption. Several rows with the same scenario name are combined "
        "(e.g. delay + buffer stock).",
    "Bibliothèque de scénarios": "Scenario library",
    "(nouveau, vide)": "(new, empty)",
    "Ajouter une perturbation ou une série de sensibilité": "Add a disruption or a sensitivity series",
    "Type": "Type",
    "Cible : {x}": "Target: {x}",
    "Sites (perte d'équipe)": "Sites (crew loss)",
    "Début de fenêtre (période)": "Window start (period)",
    "Fin de fenêtre (période, 0 = horizon)": "Window end (period, 0 = horizon)",
    "Ampleur : {x} (plusieurs valeurs séparées par « ; » = une série)":
        "Magnitude: {x} (several values separated by \";\" = a series)",
    "Probabilité par livraison": "Probability per delivery",
    "Nom du scénario (la valeur d'ampleur est ajoutée)": "Scenario name (the magnitude value is appended)",
    "Ajouter aussi un stock tampon au même scénario": "Also add a buffer stock to the same scenario",
    "Tampon (unités ; plusieurs valeurs « ; » = croisement)": "Buffer (units; several values \";\" = cross product)",
    "Ajouter au tableau": "Add to the table",
    "Scénario": "Scenario",
    "Cible": "Target",
    "Séparer plusieurs cibles par « ; ». Vide = toutes.": "Separate several targets with \";\". Empty = all.",
    "Uniquement pour site_crew_loss": "Only for site_crew_loss",
    "Début": "Start",
    "Fin": "End",
    "Ampleur": "Magnitude",
    "« {s} » : cible inconnue dans l'instance : {b}": "\"{s}\": target not found in the instance: {b}",
    "{n} scénarios, {l} lignes.": "{n} scenarios, {l} rows.",
    "Enregistrer la bibliothèque sous": "Save the library as",
    "Référence des perturbations": "Disruption reference",
    "Effet": "Effect",
    # perturbations
    "Retard de livraison fournisseur": "Supplier delivery delay",
    "matière (ex. acier)": "material (e.g. steel)",
    "périodes de retard": "periods of delay",
    "Décale de N périodes les livraisons de la matière prévues dans la fenêtre.":
        "Shifts the material deliveries planned in the window by N periods.",
    "Fournisseur peu fiable (retards aléatoires)": "Unreliable supplier (random delays)",
    "matière": "material",
    "retard maximal (périodes)": "maximum delay (periods)",
    "Chaque livraison de la fenêtre est retardée avec la probabilité « prob », "
    "d'un nombre de périodes tiré entre 1 et N (dépend de la graine).":
        "Each delivery in the window is delayed with probability \"prob\", by a number of periods drawn "
        "between 1 and N (depends on the seed).",
    "Livraison partielle": "Partial delivery",
    "fraction perdue (0 à 1)": "fraction lost (0 to 1)",
    "Retire la fraction indiquée des quantités livrées dans la fenêtre (1 = annulée).":
        "Removes the given fraction of the quantities delivered in the window (1 = cancelled).",
    "Stock tampon (sécurité)": "Buffer (safety) stock",
    "unités ajoutées": "units added",
    "Ajoute des unités au stock initial (son coût n'est pas compté par le modèle).":
        "Adds units to the initial stock (its cost is not counted by the model).",
    "Perte de capacité à l'usine": "Factory capacity loss",
    "ressource usine (labor, machine)": "factory resource (labor, machine)",
    "Retire une fraction de la ressource renouvelable d'usine pendant la fenêtre.":
        "Removes a fraction of the factory renewable resource during the window.",
    "Perte d'équipe sur site": "On-site crew loss",
    "ressource de montage (Operators…)": "assembly resource (Operators…)",
    "Retire une fraction de la ressource de montage sur les sites de la colonne « site » "
    "(tout l'horizon).":
        "Removes a fraction of the assembly resource at the sites in the \"site\" column (whole horizon).",
    "Allongement des trajets": "Longer travel times",
    "site (vide = tous)": "site (empty = all)",
    "hausse relative (0,5 = +50 %)": "relative increase (0.5 = +50%)",
    "Multiplie par (1 + N) les temps de trajet vers/depuis le site.":
        "Multiplies the travel times to/from the site by (1 + N).",
    "Véhicule indisponible": "Vehicle unavailable",
    "véhicule": "vehicle",
    "Rend le véhicule inutilisable sur tout l'horizon.": "Makes the vehicle unusable over the whole horizon.",
    "Capacité de stockage sur site": "On-site storage capacity",
    "multiplicateur (0,5 = moitié)": "multiplier (0.5 = half)",
    "Multiplie la capacité de stockage des modules sur le site.": "Multiplies the module storage capacity at the site.",
    "Décalage d'échéance": "Deadline shift",
    "site": "site",
    "périodes (+ = plus tard)": "periods (+ = later)",
    "Ajoute N périodes à l'échéance contractuelle du site.": "Adds N periods to the site's contractual deadline.",

    # --- 3. lancer
    "L'instance a des modifications non enregistrées : le modèle utilisera le fichier enregistré. "
    "Enregistrez-la d'abord (BUILD › « Tables d'entrée »).":
        "The instance has unsaved changes: the model will use the saved file. Save it first (BUILD › \"Input tables\").",
    "Objectif": "Objective",
    "Variante du modèle": "Model variant",
    "Minimiser la durée (avec calendrier de livraisons)": "Minimise duration (with delivery schedule)",
    "Minimiser le coût (avec calendrier de livraisons)": "Minimise cost (with delivery schedule)",
    "Minimiser la durée sous budget maximal (C ≤ ε)": "Minimise duration under a maximum budget (C ≤ ε)",
    "Minimiser le coût sous délai maximal (T ≤ ε)": "Minimise cost under a maximum lead time (T ≤ ε)",
    "Budget maximal ε (coût)": "Maximum budget ε (cost)",
    "Délai maximal ε (périodes)": "Maximum lead time ε (periods)",
    "Sur l'instance 10 sites, la minimisation du coût repousse les montages vers "
    "la fin : un délai maximal inférieur à ~900 périodes donne des plans infaisables.":
        "On the 10-site instance, cost minimisation pushes assembly towards the end: a maximum lead time "
        "below ~900 periods gives infeasible plans.",
    "Cette variante ne lit pas le calendrier de livraisons : les perturbations de livraison "
    "(retard, fournisseur peu fiable, livraison partielle) ne sont pas utilisables.":
        "This variant does not read the delivery schedule: delivery disruptions (delay, unreliable supplier, "
        "partial delivery) cannot be used.",
    "Effort de calcul": "Computing effort",
    "Préréglage": "Preset",
    "Test rapide (≈ 20 s / optimisation)": "Quick test (≈ 20 s / optimisation)",
    "Standard (≈ 10 min / optimisation)": "Standard (≈ 10 min / optimisation)",
    "Approfondi (≈ 1 h ou plus / optimisation)": "Thorough (≈ 1 h or more / optimisation)",
    "Personnalisé": "Custom",
    "Population": "Population",
    "Générations": "Generations",
    "Arrêt si stagnation (générations)": "Stop on stagnation (generations)",
    "Horizon (périodes)": "Horizon (periods)",
    "Graines (répétitions)": "Seeds (repetitions)",
    "Plusieurs graines séparées par des espaces : chaque graine relance le GA.":
        "Several seeds separated by spaces: each seed reruns the GA.",
    "Modes de montage libres (le choix du mode devient un levier)":
        "Free assembly modes (the choice of mode becomes a lever)",
    "Désactivé = FORCE_FASTEST_ASSEMBLY_MODES (mode le plus rapide imposé).":
        "Unchecked = FORCE_FASTEST_ASSEMBLY_MODES (fastest mode imposed).",
    "Durées indicatives sur l'instance 10 sites avec calendrier de livraisons (≈ 0,5 s par décodage).":
        "Indicative times on the 10-site instance with delivery schedule (≈ 0.5 s per decoding).",
    "Scénarios": "Scenarios",
    "Scénarios de scen_B.xlsx (modifiables dans BUILD › « Scénarios »).": "Scenarios from scen_B.xlsx (editable in BUILD › \"Scenarios\").",
    "Exclus (perturbations de livraison) : ": "Excluded (delivery disruptions): ",
    "Scénarios à évaluer (vide = plan de base seulement)": "Scenarios to evaluate (empty = base plan only)",
    "Replanifier après chaque perturbation (comparer absorption et adaptation)":
        "Replan after each disruption (compare absorption and adaptation)",
    "Sans replanification, seul le plan existant est décodé sur les données perturbées "
    "(rapide). Avec, le GA est relancé pour chaque scénario (une optimisation de plus "
    "par scénario et par graine).":
        "Without replanning, only the existing plan is decoded on the disrupted data (fast). With replanning, "
        "the GA is rerun for each scenario (one more optimisation per scenario and per seed).",
    "Graines : entiers séparés par des espaces.": "Seeds: integers separated by spaces.",
    "**{n} optimisation(s)** à lancer ({g} graine(s) × (plan de base{r})).":
        "**{n} optimisation(s)** to run ({g} seed(s) × (base plan{r})).",
    " + {k} réoptimisations": " + {k} re-optimisations",
    "Nom de l'exécution": "Run name",
    "Lancer": "Run",
    "Calcul lancé. Il continue même si vous fermez la page ; suivez-le ci-dessous ou dans EXPLORE › « Suivi des exécutions ».":
        "Run started. It continues even if you close the page; follow it below or in EXPLORE › \"Run monitor\".",
    "Démarrage…": "Starting…",
    "Suivi : {ex}": "Progress: {ex}",
    "{etape} · génération {g}/{n} · {m:.1f} min": "{etape} · generation {g}/{n} · {m:.1f} min",
    "Arrêter le calcul": "Stop the run",
    "Terminé en {m:.1f} min. Voir ANALYZE › « Tables de résultats ».":
        "Finished in {m:.1f} min. See ANALYZE › \"Output tables\".",
    "Statut : {s} {err}": "Status: {s} {err}",
    "Journal du modèle": "Model log",

    # --- 4. résultats
    "Aucun résultat pour l'instant. Lancez le modèle dans EXPLORE › « Lancer le modèle ».": "No results yet. Run the model in EXPLORE › \"Run the model\".",
    "En cours : ": "Running: ",
    "Exécution": "Run",
    "{mod} · instance {inst} · pop {pop}, {gen} générations, graines {gr} · modes libres : {ml} · "
    "durée {d:.1f} min":
        "{mod} · instance {inst} · pop {pop}, {gen} generations, seeds {gr} · free modes: {ml} · "
        "duration {d:.1f} min",
    "oui": "yes",
    "non": "no",
    "Vue d'ensemble": "Overview",
    "Comparaison des scénarios": "Scenario comparison",
    "Tableaux": "Tables",
    "Comparer des exécutions": "Compare runs",
    "Durée totale T (plan de base)": "Total duration T (base plan)",
    "{v:.0f} périodes": "{v:.0f} periods",
    "Moyenne sur les graines": "Mean over seeds",
    "Coût total C (plan de base)": "Total cost C (base plan)",
    "Plans de base faisables": "Feasible base plans",
    "Scénarios évalués": "Scenarios evaluated",
    "Stock usine": "Factory stock",
    "Stock site": "Site stock",
    "Montage": "Assembly",
    "Pénalités de retard": "Delay penalties",
    "Décomposition du coût du plan de base": "Cost breakdown of the base plan",
    "Plan de base": "Base plan",
    "Sans replanification (absorption)": "Without replanning (absorption)",
    "Avec replanification (adaptation)": "With replanning (adaptation)",
    "Faisable": "Feasible",
    "T moyen": "Mean T",
    "ΔT vs base": "ΔT vs base",
    "ΔT %": "ΔT %",
    "C moyen": "Mean C",
    "ΔC vs base": "ΔC vs base",
    "ΔC %": "ΔC %",
    "Plans infaisables (T et C non interprétables) : ": "Infeasible plans (T and C not interpretable): ",
    "graine": "seed",
    "Cette exécution ne contient que le plan de base.": "This run only contains the base plan.",
    "Indicateur": "Indicator",
    "Écart de durée ΔT (périodes)": "Duration gap ΔT (periods)",
    "Écart de coût ΔC": "Cost gap ΔC",
    "Écart de durée ΔT (%)": "Duration gap ΔT (%)",
    "Écart de coût ΔC (%)": "Cost gap ΔC (%)",
    "{ind} par rapport au plan de base, par scénario": "{ind} relative to the base plan, by scenario",
    "Barres d'erreur : écart-type entre graines de T ou de C.": "Error bars: standard deviation of T or C across seeds.",
    "Valeur de la replanification : gain de durée": "Value of replanning: duration gain",
    "Valeur de la replanification : gain de coût": "Value of replanning: cost gain",
    "Gain = indicateur sans replanification − indicateur avec replanification "
    "(positif = la réoptimisation aide).":
        "Gain = indicator without replanning − indicator with replanning (positive = re-optimisation helps).",
    "Graine": "Seed",
    "**T = {t:.0f} périodes · C = {c:,.0f}**": "**T = {t:.0f} periods · C = {c:,.0f}**",
    "plan infaisable": "infeasible plan",
    "Usine : production par module": "Factory: production by module",
    "Transport : voyages par véhicule": "Transport: trips by vehicle",
    "qté": "qty",
    "départ {a}, arrivée {b}, retour {c}": "departure {a}, arrival {b}, return {c}",
    "Échéance": "Deadline",
    "échéance": "deadline",
    "Gris clair : retour du véhicule à vide. Trait rouge : échéance du site.":
        "Light grey: empty return of the vehicle. Red tick: site deadline.",
    "Télécharger l'ordonnancement de ce plan (Excel)": "Download this plan's schedule (Excel)",
    "ordonnancement": "schedule",
    "Plans à comparer": "Plans to compare",
    "fin": "end",
    "Date de fin par site et échéance": "Completion date by site and deadline",
    "Télécharger resultats.xlsx": "Download resultats.xlsx",
    "Compare les plans de base de plusieurs exécutions (ex. min durée vs min coût, "
    "instance d'origine vs instance modifiée, modes libres ou imposés).":
        "Compares the base plans of several runs (e.g. min duration vs min cost, original vs modified "
        "instance, free or imposed modes).",
    "Exécutions": "Runs",
    "Modes libres": "Free modes",
    "Pénalités retard": "Delay penalties",
    "Voyages": "Trips",
    "{k} du plan de base": "{k} of the base plan",

    # --- 5. carte
    "5. Carte du réseau et des flux": "5. Network and flow map",
    "Afficher": "Show",
    "Flux d'un plan calculé": "Flows of a computed plan",
    "Réseau seul (données de l'instance)": "Network only (instance data)",
    "Aucun plan calculé : lancez le modèle (EXPLORE › « Lancer le modèle ») ou affichez le réseau seul.":
        "No computed plan: run the model (EXPLORE › \"Run the model\") or show the network only.",
    "Coordonnées des nœuds": "Node coordinates",
    "Pour les modifier : BUILD › « Réseau (coordonnées) ».":
        "To edit them: BUILD › \"Network (coordinates)\".",
    "Coordonnées par défaut (hypothèses, région Montréal–Québec) : la carte illustre la structure du réseau, "
    "pas les distances réelles. Modifiez-les dans BUILD › « Réseau (coordonnées) ».":
        "Default coordinates (assumptions, Montreal–Quebec City region): the map shows the network structure, "
        "not real distances. Edit them in BUILD › \"Network (coordinates)\".",
    "Période affichée (faire glisser pour suivre les flux dans le temps)":
        "Period shown (drag to follow the flows over time)",
    "Les flux affichés sont cumulés jusqu'à cette période ; les points sont les "
    "véhicules en route à cette période.":
        "The flows shown are cumulative up to this period; the dots are the vehicles on the road in this period.",
    "Affichage": "View",
    "Vue 3D avec icônes": "3D view with icons",
    "Vue 2D": "2D view",
    "Fond": "Background",
    "Carte (connexion Internet)": "Map (Internet connection)",
    "Sans fond de carte (hors ligne)": "No background map (offline)",
    "Chaque chantier est un bâtiment qui monte avec l'avancement du montage (part des activités "
    "terminées à la période affichée) ; l'enveloppe grise représente le bâtiment terminé. "
    "Épaisseur des arcs : quantités livrées. Survoler un élément pour le détail. Clic droit + "
    "glisser (ou Ctrl + glisser) pour tourner la vue. Fond de carte © OpenStreetMap, © CARTO.":
        "Each construction site is a building that rises with assembly progress (share of activities finished "
        "in the period shown); the grey envelope is the finished building. Arc width: quantities delivered. "
        "Hover over an item for details. Right-click + drag (or Ctrl + drag) to rotate the view. "
        "Base map © OpenStreetMap, © CARTO.",
    "Épaisseur des liens : quantité livrée (fournisseurs → usine : part du calendrier "
    "d'approvisionnement de l'instance ; usine → sites : modules livrés par le plan, ou modules "
    "requis en mode réseau seul). Survoler les points au milieu des liens pour le détail. Fond de "
    "carte © OpenStreetMap, © CARTO (nécessite une connexion Internet).":
        "Link width: quantity delivered (suppliers → factory: share of the instance's supply schedule; "
        "factory → sites: modules delivered by the plan, or required modules in network-only mode). Hover over "
        "the dots in the middle of the links for details. Base map © OpenStreetMap, © CARTO (needs an Internet "
        "connection).",
    "{n} → usine<br>{q:,.0f} / {qt:,.0f} unités livrées": "{n} → factory<br>{q:,.0f} / {qt:,.0f} units delivered",
    " à t = {t}": " at t = {t}",
    "(calendrier de l'instance)": "(instance schedule)",
    "usine → {n}<br>{q:,.0f} modules livrés à t = {t} / {tot:,.0f}<br>{v} voyages · coût transport {c:,.0f}<br>":
        "factory → {n}<br>{q:,.0f} modules delivered at t = {t} / {tot:,.0f}<br>{v} trips · transport cost "
        "{c:,.0f}<br>",
    "usine → {n}<br>{q:,.0f} modules requis": "factory → {n}<br>{q:,.0f} required modules",
    "temps de trajet : {x} périodes": "travel time: {x} periods",
    "Véhicule chargé (aller)": "Loaded vehicle (outbound)",
    "Véhicule à vide (retour)": "Empty vehicle (return)",
    "Fournisseurs": "Suppliers",
    "Fournisseur {m} ({v})": "Supplier {m} ({v})",
    "Sites de montage": "Assembly sites",
    "{n}<br>{q:,.0f} modules requis": "{n}<br>{q:,.0f} required modules",
    "fin du montage": "assembly end",
    "Pas commencé": "Not started",
    "En cours": "In progress",
    "Terminé à temps": "Finished on time",
    "Terminé en retard": "Finished late",
    "Libellé": "Label",
    "Temps de trajet": "Travel time",
    "Modules livrés (t)": "Modules delivered (t)",
    "1re arrivée": "First arrival",
    "Dernière arrivée": "Last arrival",
    "Fin du montage": "Assembly end",
    "État à t": "Status at t",
    "Marge": "Slack",
    # éditeur de coordonnées
    "Localisation de chaque nœud du réseau (usine, fournisseurs de matières, sites de montage), "
    "utilisée par la carte (ANALYZE › « Carte du réseau »). Le modèle n'utilise pas ces coordonnées : il travaille avec "
    "les temps de trajet de la feuille travel_times.":
        "Location of each network node (factory, material suppliers, assembly sites), used by the map (ANALYZE › \"Network map\"). "
        "The model does not use these coordinates: it works with the travel times of the travel_times sheet.",
    "L'instance ne contient pas encore de coordonnées. Les valeurs proposées sont des "
    "**hypothèses plausibles** (région Montréal–Québec, usine à Drummondville, sites rangés du plus "
    "proche au plus éloigné selon les temps de trajet). Remplacez-les par les vraies localisations.":
        "The instance does not contain coordinates yet. The proposed values are **plausible assumptions** "
        "(Montreal–Quebec City region, factory in Drummondville, sites ordered from nearest to farthest by "
        "travel time). Replace them with the real locations.",
    "Coordonnées reprises d'un enregistrement précédent (donnees/coordonnees/). Enregistrez-les dans "
    "l'instance pour qu'elles voyagent avec le fichier Excel.":
        "Coordinates taken from an earlier save (donnees/coordonnees/). Save them in the instance so that they "
        "travel with the Excel file.",
    "Nœud": "Node",
    "Libellé affiché": "Displayed label",
    "Astuce : dans Google Maps, un clic droit sur un lieu affiche « latitude, longitude ».":
        "Tip: in Google Maps, right-clicking a place shows \"latitude, longitude\".",
    "Enregistrer les coordonnées dans cette instance": "Save the coordinates in this instance",
    "Latitude ou longitude manquante pour : ": "Missing latitude or longitude for: ",
    "Coordonnées enregistrées dans la feuille « {f} » de {i} (les autres feuilles ne changent pas).":
        "Coordinates saved in the \"{f}\" sheet of {i} (the other sheets are unchanged).",
    "Revenir aux hypothèses par défaut": "Back to the default assumptions",
    # vue 3D
    "Fournisseur (acier, métal)": "Supplier (steel, metal)",
    "Fournisseur (béton)": "Supplier (concrete)",
    "Chantier à venir": "Upcoming site",
    "Chantier en cours": "Site in progress",
    "Chantier terminé": "Finished site",
    "Camion chargé": "Loaded truck",
    "Camion à vide (retour)": "Empty truck (return)",
    "Bâtiments 3D :": "3D buildings:",
    "<b>{n} → usine</b><br>{q:,.0f} / {qt:,.0f} unités livrées": "<b>{n} → factory</b><br>{q:,.0f} / {qt:,.0f} units delivered",
    "<b>usine → {n}</b><br>": "<b>factory → {n}</b><br>",
    "{q:,.0f} modules livrés à t = {t} / {tot:,.0f}": "{q:,.0f} modules delivered at t = {t} / {tot:,.0f}",
    "{q:,.0f} modules requis": "{q:,.0f} required modules",
    "<b>{n}</b><br>État : {e}<br>Avancement : {a}/{b} activités ({p:.0f} %)":
        "<b>{n}</b><br>Status: {e}<br>Progress: {a}/{b} activities ({p:.0f}%)",
    "Échéance : {x:.0f}": "Deadline: {x:.0f}",
    "Fin du montage : {x:.0f}": "Assembly end: {x:.0f}",
    "<b>{n}</b><br>{q:,.0f} unités au calendrier": "<b>{n}</b><br>{q:,.0f} units in the schedule",

    # --- 6. tableau de bord
    "6. Tableau de bord": "6. Dashboard",
    "Indicateurs et analyses du mémoire de Y. Hamouda (chapitres 5 à 7 : tableaux 6.4, 6.5 et 7.4, "
    "figures 6.9 à 6.14, 7.11 et 7.12), recalculés à partir des plans produits par le modèle. "
    "Comparez deux plans, par exemple Min-coût et Min-durée comme dans le mémoire.":
        "Indicators and analyses from Y. Hamouda's thesis (chapters 5 to 7: tables 6.4, 6.5 and 7.4, figures "
        "6.9 to 6.14, 7.11 and 7.12), recomputed from the plans produced by the model. Compare two plans, for "
        "example Min-cost and Min-duration as in the thesis.",
    "Aucun plan calculé. Lancez le modèle dans EXPLORE › « Lancer le modèle » (idéalement une fois en Min-coût et une fois en Min-durée).":
        "No computed plan. Run the model in EXPLORE › \"Run the model\" (ideally once in Min-cost and once in Min-duration).",
    "**Plan B** (comparaison, facultatif)": "**Plan B** (comparison, optional)",
    "(aucun)": "(none)",
    "Min-durée": "Min-duration",
    "Min-coût": "Min-cost",
    "plan de base": "base plan",
    "sans replanification": "without replanning",
    "avec replanification": "with replanning",
    "Indicateurs clés": "Key indicators",
    "Coûts": "Costs",
    "Production": "Production",
    "Assemblage": "Assembly",
    "Ressources critiques": "Critical resources",
    "Espace durée–coût": "Duration–cost space",
    "Enseignements": "Insights",
    # indicateurs (clés internes en français)
    "Coût total C": "Total cost C",
    "Durée totale T (périodes)": "Total duration T (periods)",
    "Lots de production": "Production batches",
    "Voyages (chargements par module)": "Trips (loads per module)",
    "Départs de véhicules": "Vehicle departures",
    "Fin de la production": "End of production",
    "Dernière livraison sur site": "Last delivery on site",
    "Stock sur site": "On-site stock",
    "Utilisation moyenne {r} (%)": "Mean utilisation {r} (%)",
    "Modes d'assemblage": "Assembly modes",
    "Marge minimale sur échéance": "Minimum slack on deadlines",
    "Sites en retard": "Late sites",
    "Solutions faisables dans l'archive": "Feasible solutions in the archive",
    "Amplitude de l'archive": "Archive range",
    "{x:.2f} % du coût": "{x:.2f}% of cost",
    "Plan faisable": "Feasible plan",
    "{d:+d} points": "{d:+d} points",
    "nouveau": "new",
    "Écart B vs A": "Gap B vs A",
    "Comme les tableaux 6.4 et 7.4 du mémoire. Les « voyages » comptent un chargement par type de module "
    "(même convention que le mémoire) ; les « départs » comptent les départs de véhicules. Utilisation "
    "moyenne = ressource consommée / capacité sur [1, T].":
        "As in tables 6.4 and 7.4 of the thesis. \"Trips\" count one load per module type (same convention as "
        "the thesis); \"departures\" count vehicle departures. Mean utilisation = resource consumed / capacity "
        "over [1, T].",
    "Archive du GA et profils de ressources non disponibles pour cette exécution (exécution antérieure à cette "
    "version) : relancez-la pour les obtenir.":
        "GA archive and resource profiles not available for this run (run made with an earlier version): "
        "rerun it to get them.",
    "Poste de coût": "Cost item",
    "Décomposition du coût total par poste": "Total cost breakdown by item",
    "Rapport des coûts B / A : **{x:.2f}** (1,86 dans le mémoire pour Min-durée / Min-coût sur l'instance 10 sites).":
        "Cost ratio B / A: **{x:.2f}** (1.86 in the thesis for Min-duration / Min-cost on the 10-site instance).",
    "Nombre de lots de production par type de module": "Number of production batches by module type",
    "Horizon de chaque phase (début → fin)": "Horizon of each phase (start → end)",
    "Comme les figures 6.10 et 6.11 : Min-coût étale la production au rythme des chantiers (JIT), Min-durée la "
    "concentre en début d'horizon et constitue un stock.":
        "As in figures 6.10 and 6.11: Min-cost spreads production at the pace of the sites (JIT), Min-duration "
        "concentrates it at the start of the horizon and builds up stock.",
    "Voyages par type de module": "Trips by module type",
    "Départs par véhicule (affectation de la flotte)": "Departures by vehicle (fleet allocation)",
    "{p} : {n} voyages entre t = {a:.0f} et t = {b:.0f}, soit **{r:.2f} voyage/période** ; coût transport {c:,.0f} $":
        "{p}: {n} trips between t = {a:.0f} and t = {b:.0f}, i.e. **{r:.2f} trips/period**; transport cost "
        "${c:,.0f}",
    "Échéance contractuelle": "Contractual deadline",
    "Fin du montage par site et échéance": "Assembly end by site and deadline",
    "Modes d'exécution des activités de montage": "Execution modes of the assembly activities",
    "Comme la figure 6.13 et la section 7.5 : Min-durée bascule vers les modes rapides, Min-coût vers les modes "
    "économiques et consomme les marges sur échéance.":
        "As in figure 6.13 and section 7.5: Min-duration switches to fast modes, Min-cost to economical modes "
        "and uses up the slack on deadlines.",
    "Plan analysé": "Plan analysed",
    "Profils de ressources non enregistrés pour cette exécution (antérieure à cette version). Relancez-la pour "
    "obtenir cette analyse.":
        "Resource profiles not saved for this run (made with an earlier version). Rerun it to get this analysis.",
    "Utilisation des ressources renouvelables de l'usine (% de la capacité)":
        "Utilisation of the factory's renewable resources (% of capacity)",
    "stock": "stock",
    "Stock de matières à l'usine (% des quantités approvisionnées)":
        "Material stock at the factory (% of the quantities supplied)",
    "Matière": "Material",
    "Approvisionnée sur [1, T]": "Supplied over [1, T]",
    "Consommée": "Consumed",
    "Part consommée (%)": "Share consumed (%)",
    "Stock minimal": "Minimum stock",
    "Rupture": "Stock-out",
    "Lieu": "Location",
    "Ressource": "Resource",
    "Capacité": "Capacity",
    "Utilisation max (%)": "Max utilisation (%)",
    "Utilisation moyenne en activité (%)": "Mean utilisation when active (%)",
    "Périodes saturées": "Saturated periods",
    "**Ressources critiques** (classées par nombre de périodes à pleine capacité)":
        "**Critical resources** (ranked by number of periods at full capacity)",
    "Comme les sections 5.3.4, 7.3.2 et 7.6.3 : une ressource saturée sur de nombreuses périodes limite le "
    "parallélisme ; elle ne détermine la durée que si elle se trouve sur le chemin critique (comparer la fin de "
    "la production à T).":
        "As in sections 5.3.4, 7.3.2 and 7.6.3: a resource saturated over many periods limits parallelism; it "
        "only drives the duration if it lies on the critical path (compare the end of production with T).",
    "Archive": "Archive",
    "Plans de base (toutes exécutions)": "Base plans (all runs)",
    "Plans non dominés": "Non-dominated plans",
    "Espace durée–coût : archives du GA et plans de base": "Duration–cost space: GA archives and base plans",
    "Coût total C ($)": "Total cost C ($)",
    "Comme les figures 6.14 et 7.12. Pour tracer un front de Pareto (section 5.4), lancez dans EXPLORE › « Lancer le modèle » les "
    "variantes « sous contrainte » avec plusieurs valeurs de ε entre les deux extrêmes : chaque plan de base "
    "s'ajoute à ce graphique et la ligne relie les plans non dominés.":
        "As in figures 6.14 and 7.12. To trace a Pareto front (section 5.4), run the \"constrained\" variants in "
        "EXPLORE › \"Run the model\" with several values of ε between the two extremes: each base plan is added to this chart and the "
        "line joins the non-dominated plans.",
    "Texte généré automatiquement à partir des indicateurs, sur le modèle de la section 7.6.5 du mémoire. À "
    "vérifier et à nuancer avant toute citation.":
        "Text generated automatically from the indicators, following section 7.6.5 of the thesis. Check and "
        "qualify it before quoting it.",
    "- **{n}** : T = {t:.0f} périodes, C = {c:,.0f} $": "- **{n}**: T = {t:.0f} periods, C = ${c:,.0f}",
    ". La production se termine à t = {fp:.0f} ({r:.0f} % de T)": ". Production ends at t = {fp:.0f} ({r:.0f}% of T)",
    " : l'usine n'est pas le goulot, la durée dépend surtout de la coordination transport–montage.":
        ": the factory is not the bottleneck; the duration depends mainly on transport–assembly coordination.",
    " : la production pèse sur la durée totale.": ": production weighs on the total duration.",
    " Marge la plus faible sur une échéance : {m} périodes.": " Smallest slack on a deadline: {m} periods.",
    "- Les deux plans encadrent l'espace de décision : **{r}** est le scénario d'urgence ({dt:.0f} périodes de "
    "moins), **{l}** le scénario économique ({dc:,.0f} $ de moins, soit {p:.1f} % du plus cher).":
        "- The two plans bracket the decision space: **{r}** is the rush scenario ({dt:.0f} periods shorter), "
        "**{l}** the economical scenario (${dc:,.0f} cheaper, i.e. {p:.1f}% of the more expensive one).",
    "- L'écart de {dt:.0f} périodes délimite la **zone de négociation** du délai avec le client. Un plan "
    "intermédiaire s'obtient avec les variantes sous contrainte : « Min-coût sous délai » avec ε entre {t1:.0f} "
    "et {t2:.0f} périodes, ou « Min-durée sous budget » avec ε entre {c1:,.0f} et {c2:,.0f} $.":
        "- The {dt:.0f}-period gap defines the **negotiation zone** for the lead time with the client. An "
        "intermediate plan can be obtained with the constrained variants: \"Min-cost under lead time\" with ε "
        "between {t1:.0f} and {t2:.0f} periods, or \"Min-duration under budget\" with ε between ${c1:,.0f} and "
        "${c2:,.0f}.",
    "- Un des plans domine l'autre (plus court et moins cher) : **{n}**. Vérifier les paramètres (graines, "
    "générations) avant de comparer.":
        "- One plan dominates the other (shorter and cheaper): **{n}**. Check the parameters (seeds, generations) "
        "before comparing.",
    "- Poste « {lab} » : {d:+,.0f} $ (B − A).": "- \"{lab}\" item: {d:+,.0f} $ (B − A).",
    # --- interface BUILD / EXPLORE / ANALYZE
    "Modélisateur de chaîne hors site": "Off-site supply chain modeler",
    "usine → transport → montage": "factory → transport → assembly",
    "Aller à « Lancer le modèle »": "Go to \"Run the model\"",
    "PROJET (INSTANCE)": "PROJECT (INSTANCE)",
    "Tables d'entrée": "Input tables",
    "Table d'entrée": "Input table",
    "Scénarios de perturbation": "Disruption scenarios",
    "Lancer le modèle": "Run the model",
    "Suivi des exécutions": "Run monitor",
    "Tables de résultats": "Output tables",
    "Carte du réseau": "Network map",
    "Carte du réseau et des flux": "Network and flow map",
    "Tableau de bord": "Dashboard",
    "Autres tables": "Other tables",
    "Importer une instance": "Import an instance",
    "Filtrer": "Filter",
    "Taper pour filtrer": "Type to filter",
    "Lignes sélectionnées (pour dupliquer ou supprimer)": "Selected rows (to duplicate or delete)",
    "Choisir des numéros de ligne": "Choose row numbers",
    "Ajouter": "Add row",
    "Annuler": "Discard",
    "Dupliquer": "Duplicate",
    "Supprimer": "Delete",
    "Importer": "Import",
    "Exporter": "Export",
    "Valider": "Validate",
    "Géocoder": "Geocode",
    "Coordonnées des nœuds : BUILD › Réseau": "Node coordinates: BUILD › Network",
    "Remplacer la table par un fichier CSV ou Excel (mêmes colonnes)":
        "Replace the table with a CSV or Excel file (same columns)",
    "Remplacer la table": "Replace the table",
    "Colonnes manquantes : ": "Missing columns: ",
    "Lignes": "Rows",
    "Colonnes": "Columns",
    "Validation": "Validation",
    "non validée": "not validated",
    "aucun problème": "no issues",
    "{n} avertissement(s)": "{n} warning(s)",
    "modifiée, non enregistrée": "modified, not saved",
    "La table est vide.": "The table is empty.",
    "{n} cellule(s) vide(s) dans la colonne « {c} ».": "{n} empty cell(s) in column \"{c}\".",
    "{n} ligne(s) en double.": "{n} duplicate row(s).",
    "{n} valeur(s) négative(s) dans « {c} ».": "{n} negative value(s) in \"{c}\".",
    "« {c} » : valeurs absentes de {r} : {v}": "\"{c}\": values not found in {r}: {v}",
    "Aucun problème détecté.": "No issues found.",
    "ENREGISTRER L'INSTANCE": "SAVE THE INSTANCE",
    "Aucune exécution lancée pendant cette session.": "No run started during this session.",
    "TOUTES LES EXÉCUTIONS": "ALL RUNS",
    "Statut": "Status",
    "Graines": "Seeds",
    "Durée (min)": "Duration (min)",
    "Terminé": "Finished",
    "Arrêté": "Stopped",
    "Erreur": "Error",
    "Ouvrir les résultats de": "Open the results of",
    "Ouvrir dans ANALYZE": "Open in ANALYZE",
    "Géocoder : trouver la latitude et la longitude à partir du nom du lieu":
        "Geocode: find latitude and longitude from the place name",
    "Recherche chaque lieu sur OpenStreetMap (service Nominatim, connexion Internet requise, environ 1 seconde par "
    "lieu). Le lieu cherché est le texte entre parenthèses du libellé (ex. « site1 (Victoriaville) » → "
    "Victoriaville), sinon le libellé entier.":
        "Looks up each place on OpenStreetMap (Nominatim service, Internet connection required, about 1 second "
        "per place). The place searched is the text in brackets in the label (e.g. \"site1 (Victoriaville)\" → "
        "Victoriaville), otherwise the whole label.",
    "Nœuds à géocoder": "Nodes to geocode",
    "Préciser la région (ajouté à chaque recherche)": "Region (added to each search)",
    "introuvable": "not found",
    "{n} nœud(s) géocodé(s). Vérifiez sur la carte, puis enregistrez les coordonnées dans l'instance.":
        "{n} node(s) geocoded. Check them on the map, then save the coordinates in the instance.",
    "Échec du géocodage : ": "Geocoding failed: ",
    # --- Launch Pad
    "Nouvelle exécution": "New run",
    "Modèle": "Model",
    "Options": "Options",
    "Cherche le plan le plus court en respectant le calendrier de livraisons des matières.":
        "Finds the shortest plan that respects the material delivery schedule.",
    "Cherche le plan le moins coûteux en respectant le calendrier de livraisons des matières.":
        "Finds the cheapest plan that respects the material delivery schedule.",
    "Plan le plus court dont le coût ne dépasse pas ε (sans calendrier de livraisons).":
        "Shortest plan whose cost does not exceed ε (no delivery schedule).",
    "Plan le moins coûteux dont la durée ne dépasse pas ε (sans calendrier de livraisons).":
        "Cheapest plan whose duration does not exceed ε (no delivery schedule).",
    "(optimiser un nouveau plan de base)": "(optimise a new base plan)",
    "Aucun plan de base réutilisable": "No reusable base plan",
    "Pour repartir d’un plan existant (replanification sans réoptimiser le plan de base), lancez d’abord ce modèle "
    "sur cette instance : les exécutions faites avec cette version enregistrent leur plan de base.":
        "To start from an existing plan (replanning without re-optimising the base plan), first run this model on "
        "this instance: runs made with this version store their base plan.",
    "Un plan de base existant évite de le réoptimiser : seuls les scénarios sont évalués (et réoptimisés si la "
    "replanification est cochée).":
        "An existing base plan is not re-optimised: only the scenarios are evaluated (and re-optimised if "
        "replanning is checked).",
    "Horizon du modèle": "Model horizon",
    "Horizon": "Horizon",
    "Période de début": "Start period",
    "Période de fin (horizon)": "End period (horizon)",
    "Le modèle commence toujours à la période 1.": "The model always starts at period 1.",
    "Tout sélectionner": "Select all",
    "Rechercher": "Search",
    "Aucun scénario : composez-en dans BUILD › « Scénarios ».": "No scenario: build some in BUILD › \"Scenarios\".",
    "Résumé": "Summary",
    "existant": "existing",
    "à optimiser": "to optimise",
    "graines": "seeds",
    "générations": "generations",
    "Optimisations à lancer": "Optimisations to run",
    "Une par graine pour le plan de base, plus une par scénario et par graine avec replanification.":
        "One per seed for the base plan, plus one per scenario and per seed with replanning.",
    "Durée estimée : ≈ {m:.0f} min (≈ {s:.0f} s par optimisation, plus le décodage des scénarios).":
        "Estimated time: ≈ {m:.0f} min (≈ {s:.0f} s per optimisation, plus scenario decoding).",
    # --- changements de design ---
    "Changements de design": "Design changes",
    "Adapter le design du projet à la disponibilité des modules : déclarez ce qui est disponible, définissez des substitutions (autre type de module, passage du volumétrique aux panneaux, quantités), vérifiez l'impact, puis créez une variante du fichier d'entrée à lancer et comparer. Le fichier d'origine n'est jamais modifié.":
        "Adapt the project design to module availability: declare what is available, define substitutions (another module type, volumetric to panelised, quantities), check the impact, then create a variant of the input file to run and compare. The original file is never modified.",
    "1. Disponibilité des modules": "1. Module availability",
    "Requis = somme de req_modules ; production estimée = (requis − stock initial) ÷ capacité de production. HYPOTHÈSE : prod_capacity est lue en unités par période. Cochez « Disponible » et saisissez une quantité maximale si un fournisseur ou l'usine ne peut livrer qu'une partie.":
        "Required = sum of req_modules; estimated production = (required − initial stock) ÷ production capacity. ASSUMPTION: prod_capacity is read as units per period. Tick “Available” and enter a maximum quantity if a supplier or the plant can only deliver part of it.",
    "Horizon de production visé (périodes)": "Target production horizon (periods)",
    "2. Règles de changement de design": "2. Design change rules",
    "Une ligne = un changement, appliqué dans l'ordre. « Substituer » remplace « Part % » des unités du module source par des modules cibles (Ratio = unités cibles par unité remplacée, ex. 4 panneaux de mur + 1 panneau de plancher pour un module volumétrique). « Modifier la quantité » multiplie la part choisie par Ratio 1. Le facteur de montage multiplie la durée d'assemblage de l'activité touchée (assembly_params). Ratios et facteur = HYPOTHÈSES saisies par vous.":
        "One row = one change, applied in order. “Substitute” replaces “Share %” of the source module's units with target modules (Ratio = target units per replaced unit, e.g. 4 wall panels + 1 floor panel for one volumetric module). “Change quantity” multiplies the chosen share by Ratio 1. The assembly factor multiplies the assembly duration of the affected activity (assembly_params). Ratios and factor = ASSUMPTIONS you enter.",
    "✨ Proposer automatiquement": "✨ Propose automatically",
    "➕ Volumétrique → panneaux": "➕ Volumetric → panels",
    "Tout effacer": "Clear all",
    "Règles et disponibilités enregistrées automatiquement dans donnees/design/{s}.json.":
        "Rules and availability saved automatically in donnees/design/{s}.json.",
    "3. Impact sur le projet": "3. Impact on the project",
    "4. Créer la variante de design": "4. Create the design variant",
    "Écrit un nouveau fichier dans donnees/ avec req_modules et assembly_params modifiés et une feuille « design_changes » (journal). Les coordonnées et tracés du modèle d'origine sont copiés. La maquette BIM d'exemple est copiée telle quelle : régénérez-la dans BUILD › Maquettes BIM.":
        "Writes a new file in donnees/ with the modified req_modules and assembly_params and a “design_changes” sheet (log). The original model's coordinates and routes are copied. The sample BIM model is copied as is: regenerate it in BUILD › BIM models.",
    "Nom de la variante": "Variant name",
    "Variante de design de {s} : {n} règle(s)": "Design variant of {s}: {n} rule(s)",
    "Créer la variante": "Create the variant",
    "Télécharger (.xlsx)": "Download (.xlsx)",
    "Ouvrez un modèle qui contient la feuille req_modules.": "Open a model that contains the req_modules sheet.",
    "Des modifications non enregistrées des tables d'entrée sont prises en compte ici.":
        "Unsaved edits to the input tables are taken into account here.",
    "Tous les modules requis sont disponibles dans l'horizon visé.": "All required modules are available within the target horizon.",
    "Ajoute des substitutions pour les modules ⛔ / ⚠️ vers un module disponible de même famille ou catégorie, sinon vers des panneaux.":
        "Adds substitutions for ⛔ / ⚠️ modules towards an available module of the same family or category, otherwise towards panels.",
    "Aucune substitution possible : aucun module disponible n'a de marge.": "No substitution possible: no available module has spare quantity.",
    "Ajoute un modèle de règle : 1 module volumétrique = 4 panneaux de mur + 1 panneau de plancher, montage × 1,5 (HYPOTHÈSES).":
        "Adds a rule template: 1 volumetric module = 4 wall panels + 1 floor panel, assembly × 1.5 (ASSUMPTIONS).",
    "Aucune règle active : ajoutez une règle ou utilisez « Proposer automatiquement ».":
        "No active rule: add a rule or use “Propose automatically”.",
    "Requis avant": "Required before",
    "Requis après": "Required after",
    "Max disponible": "Max available",
    "Périodes après": "Periods after",
    "État avant": "Status before",
    "État après": "Status after",
    "Besoin en {m} supérieur au disponible (available_nonrenewable) : le modèle trouvera un plan infaisable, sauf si vous ajoutez des livraisons dans les tables d'entrée de la variante.":
        "Need for {m} exceeds availability (available_nonrenewable): the model will return an infeasible plan unless you add deliveries in the variant's input tables.",
    "Durées de montage (assembly_params, tous modes) : {a:.0f} → {b:.0f} périodes cumulées.":
        "Assembly durations (assembly_params, all modes): {a:.0f} → {b:.0f} cumulative periods.",
    "Journal des règles appliquées ({n}) et lignes de req_modules modifiées": "Log of applied rules ({n}) and changed req_modules rows",
    "Corrigez les règles marquées ⛔ avant de créer la variante.": "Fix the rules marked ⛔ before creating the variant.",
    "Variante créée : donnees/{n}. Lancez-la dans EXPLORE puis comparez-la au modèle d'origine dans ANALYZE.":
        "Variant created: donnees/{n}. Run it in EXPLORE, then compare it with the original model in ANALYZE.",
    "Ouvrir la variante": "Open the variant",
    "(tous)": "(all)",
    "(toutes)": "(all)",
    "Besoin avant": "Need before",
    "Besoin après": "Need after",
    "Disponible": "Available",
    "État": "Status",
    "Un modèle porte déjà ce nom : choisissez-en un autre.": "A model already has this name: choose another one.",
    "Règle {i} : aucun module cible.": "Rule {i}: no target module.",
    "Règle {i} : aucune ligne de req_modules ne correspond ({m}, {s}, {a}).": "Rule {i}: no req_modules row matches ({m}, {s}, {a}).",
    "Proposition : {m} insuffisant ({e:.0f} u.), {c} de même famille/catégorie.":
        "Proposal: {m} short ({e:.0f} u.), {c} of the same family/category.",
    "Catégorie": "Category",
    "Requis": "Required",
    "Stock initial": "Initial stock",
    "Capacité / période": "Capacity / period",
    "Périodes de production estimées": "Estimated production periods",
    "Quantité disponible (max)": "Available quantity (max)",
    "Actif": "Active",
    "Module source": "Source module",
    "Part %": "Share %",
    "Cible 1": "Target 1",
    "Ratio 1": "Ratio 1",
    "Cible 2": "Target 2",
    "Ratio 2": "Ratio 2",
    "Facteur montage": "Assembly factor",
    "Motif": "Reason",
    "Règle {i} : le module cible {c} n'est pas dans le catalogue du fichier (prod_capacity, operation_time…).":
        "Rule {i}: target module {c} is not in the file's catalogue (prod_capacity, operation_time…).",
    "Aucun véhicule ne peut transporter {m} (vehicle_module_mapping).": "No vehicle can carry {m} (vehicle_module_mapping).",
    "Vide = pas de limite déclarée": "Empty = no declared limit",
    "Passage en panneaux (ratios et facteur = HYPOTHÈSES)": "Switch to panels (ratios and factor = ASSUMPTIONS)",
    "{fe} : ligne ({s}, {m}) ajoutée par copie — à vérifier.": "{fe}: row ({s}, {m}) added by copy — to check.",
    "Proposition : passer {m} en panneaux (ratios et facteur de montage = HYPOTHÈSES à ajuster).":
        "Proposal: switch {m} to panels (ratios and assembly factor = ASSUMPTIONS to adjust).",
    "non disponible, {q:.0f} requis": "not available, {q:.0f} required",
    "{q:.0f} requis pour {lim:.0f} possibles": "{q:.0f} required for {lim:.0f} possible",
    "{p:.1f} périodes de production > horizon {h}": "{p:.1f} production periods > horizon {h}",
    "avant": "before",
    "après": "after",
    "volumétrique": "volumetric",
    "cellule (salle de bain)": "pod (bathroom)",
    "panneau de mur": "wall panel",
    "panneau de plancher": "floor panel",
    "toit": "roof",
    "Substituer": "Substitute",
    "Modifier la quantité": "Change quantity",
    # --- comparaison et résilience ---
    "durée": "duration",
    "coût": "cost",
    "**Absorption** : le plan de base absorbe {a} perturbation(s) sur {n} (perte de {c} ≤ {s} % sans replanifier).":
        "**Absorption**: the base plan absorbs {a} disruption(s) out of {n} ({c} loss ≤ {s} % without re-planning).",
    "**Perturbation la plus pénalisante** : {sc} ({p} de {c} sans replanification, {q} avec).":
        "**Most damaging disruption**: {sc} ({p} {c} without re-planning, {q} with).",
    "**Robustesse du constat** : {g} graine(s), GA {p}×{G}. Avec une seule graine ou un petit GA, les écarts de quelques % peuvent venir de l'aléa de l'algorithme : relancez avec plus de graines avant de conclure.":
        "**Strength of the evidence**: {g} seed(s), GA {p}×{G}. With a single seed or a small GA, differences of a few % may come from the algorithm's randomness: rerun with more seeds before concluding.",
    "Perte de {c} par perturbation, par rapport au plan de base (%)": "{c} loss per disruption, relative to the base plan (%)",
    "Carte de résilience : perte de durée × perte de coût (flèche = effet de la replanification)":
        "Resilience map: duration loss × cost loss (arrow = effect of re-planning)",
    "Décalage de la date de fin de chaque site (périodes) — {p}": "Shift of each site's finish date (periods) — {p}",
    "Écart de coût par poste par rapport au plan de base ($) — {p}": "Cost difference by item relative to the base plan ($) — {p}",
    "Perte de {c} par perturbation, par exécution / variante (%)": "{c} loss per disruption, by run / variant (%)",
    "Comparaison et résilience": "Comparison and resilience",
    "Compare le plan de base, le plan existant sous perturbation (absorption) et le plan réoptimisé (adaptation), pour une ou plusieurs exécutions (par ex. un modèle et sa variante de design), et en tire des conclusions sur la résilience de la chaîne.":
        "Compares the base plan, the existing plan under disruption (absorption) and the re-optimised plan (adaptation), for one or more runs (e.g. a model and its design variant), and draws conclusions on supply chain resilience.",
    "Exécutions à comparer": "Runs to compare",
    "Critère": "Criterion",
    "**Adaptation** : quand il y a une perte, la replanification en récupère en moyenne {m} ; elle est la plus utile pour {sc} ({b} récupérés). {k} perturbation(s) adaptée(s) (≥ {s} %).":
        "**Adaptation**: when there is a loss, re-planning recovers {m} of it on average; it is most useful for {sc} ({b} recovered). {k} disruption(s) adapted (≥ {s} %).",
    "**Vulnérabilités** : {l} — ni absorbées ni récupérées par la replanification ; ce sont les leviers à renforcer en priorité (stocks tampons, capacité de réserve, fournisseurs ou véhicules de secours).":
        "**Vulnerabilities**: {l} — neither absorbed nor recovered by re-planning; these are the levers to strengthen first (buffer stocks, reserve capacity, backup suppliers or vehicles).",
    "**Coûts** : sans replanification, la hausse de coût vient surtout du poste « {p} » ({v} en moyenne par perturbation).":
        "**Costs**: without re-planning, the cost increase comes mainly from “{p}” ({v} on average per disruption).",
    "Perte de durée T (%)": "Duration loss T (%)",
    "Perte de coût C (%)": "Cost loss C (%)",
    "Activités d'assemblage terminées (%)": "Assembly activities completed (%)",
    "Aucune exécution avec des scénarios de perturbation. Définissez des scénarios dans BUILD › « Scénarios de perturbation », puis lancez le modèle dans EXPLORE.":
        "No run with disruption scenarios. Define scenarios in BUILD › “Disruption scenarios”, then run the model in EXPLORE.",
    "Choisissez au moins une exécution.": "Choose at least one run.",
    "Seuils de classement": "Classification thresholds",
    "Absorbée si la perte sans replanification ≤ (%)": "Absorbed if the loss without re-planning ≤ (%)",
    "Adaptée si la replanification récupère ≥ (%) de la perte": "Adapted if re-planning recovers ≥ (%) of the loss",
    "Absorbée : le plan existant encaisse la perturbation. Adaptée : la replanification récupère l'essentiel de la perte. Partiellement adaptée : elle en récupère une partie. Vulnérable : aucune récupération, ou plan infaisable.":
        "Absorbed: the existing plan withstands the disruption. Adapted: re-planning recovers most of the loss. Partially adapted: it recovers part of it. Vulnerable: no recovery, or infeasible plan.",
    "Les exécutions choisies n'ont pas de plan de base comparable.": "The chosen runs have no comparable base plan.",
    "Exécution détaillée dans les onglets": "Run detailed in the tabs",
    "Perturbations testées": "Disruptions tested",
    "Absorbées": "Absorbed",
    "Perte moyenne sans replanif.": "Mean loss without re-planning",
    "Perte moyenne avec replanif.": "Mean loss with re-planning",
    "Récupération moyenne": "Mean recovery",
    "Critère : {c}. Perte = écart au plan de base ; performance retenue = base ÷ perturbé (1 = aucune perte). Récupération plafonnée à 100 % (au-delà, le plan réoptimisé fait mieux que le plan de base, signe que le GA peut encore l'améliorer). Retard d'un site = fin après l'échéance de site_parameters.":
        "Criterion: {c}. Loss = difference from the base plan; retained performance = base ÷ disrupted (1 = no loss). Recovery capped at 100 % (beyond that, the re-optimised plan beats the base plan, a sign that the GA can still improve it). A site is late when it finishes after its site_parameters deadline.",
    "Orange : on garde le plan existant (absorption). Bleu : on réoptimise (adaptation). L'écart entre les deux barres est la valeur de la replanification. Traits : min–max sur les graines.":
        "Orange: the existing plan is kept (absorption). Blue: the plan is re-optimised (adaptation). The gap between the two bars is the value of re-planning. Whiskers: min–max over seeds.",
    "Chaque perturbation est placée selon sa perte de durée et de coût. La flèche va du plan existant au plan réoptimisé : vers le bas à gauche, la replanification améliore les deux ; en diagonale, elle échange de la durée contre du coût.":
        "Each disruption is placed by its duration and cost loss. The arrow goes from the existing plan to the re-optimised plan: down-left, re-planning improves both; diagonally, it trades duration for cost.",
    "Plan": "Plan",
    "Conclusions générées à partir des indicateurs (critère : {c}). Elles décrivent les résultats obtenus ; leur portée dépend des scénarios testés et du nombre de graines.":
        "Conclusions generated from the indicators (criterion: {c}). They describe the results obtained; their scope depends on the scenarios tested and the number of seeds.",
    "Indicateurs (.xlsx)": "Indicators (.xlsx)",
    "Conclusions (.md)": "Conclusions (.md)",
    "**Sites les plus exposés** (retard moyen de fin sans replanification) : {l}.":
        "**Most exposed sites** (mean finish delay without re-planning): {l}.",
    "Perte de performance": "Performance loss",
    "{g} graine(s)": "{g} seed(s)",
    "Part de la perte (sans replanification) récupérée par la replanification.": "Share of the loss (without re-planning) recovered by re-planning.",
    "Perturbation": "Disruption",
    "Classement": "Classification",
    "Perte sans replanif.": "Loss without re-planning",
    "Perte avec replanif.": "Loss with re-planning",
    "Récupération": "Recovery",
    "Performance retenue (sans → avec)": "Retained performance (without → with)",
    "Sites en retard (base / sans / avec)": "Late sites (base / without / with)",
    "Faisable (sans / avec)": "Feasible (without / with)",
    "Plans détaillés absents pour cette exécution.": "No detailed plans for this run.",
    "Périmètre": "Scope",
    "Rouge : le site finit plus tard qu'au plan de base ; bleu : plus tôt (moyenne sur les graines). Les colonnes très rouges sont les sites où la perturbation se propage.":
        "Red: the site finishes later than in the base plan; blue: earlier (mean over seeds). Deep red columns are the sites where the disruption propagates.",
    "Sélectionnez au moins deux exécutions en haut de page (par ex. le modèle d'origine et sa variante de design, lancés avec les mêmes scénarios) pour les comparer.":
        "Select at least two runs at the top of the page (e.g. the original model and its design variant, run with the same scenarios) to compare them.",
    "Durée T": "Duration T",
    "Coût C": "Cost C",
    "Triangle de résilience : la zone orange est la performance perdue quand on garde le plan existant. Plus elle est petite et plus la courbe rejoint vite le plan de base, plus la chaîne est résiliente.":
        "Resilience triangle: the orange area is the performance lost when the existing plan is kept. The smaller it is and the faster the curve rejoins the base plan, the more resilient the chain.",
    "Plans insuffisants pour tracer la courbe.": "Not enough plans to draw the curve.",
    "Aucune perturbation commune aux exécutions choisies.": "No disruption common to the chosen runs.",
    "Δ fin (pér.)": "Δ finish (per.)",
    "Courbe de résilience : avancement du montage — {sc}": "Resilience curve: assembly progress — {sc}",
    "Perte cumulée — {p}": "Cumulative loss — {p}",
    "Base : durée T": "Base: duration T",
    "Base : coût C": "Base: cost C",
    "Perte moy. sans replanif.": "Mean loss without re-planning",
    "Perte moy. avec replanif.": "Mean loss with re-planning",
    "Pire perte": "Worst loss",
    "Vulnérables": "Vulnerable",
    "Sur {n} perturbation(s) communes, **{r}** est la plus robuste (perte moyenne sans replanification {p}).":
        "Over {n} common disruption(s), **{r}** is the most robust (mean loss without re-planning {p}).",
    "Tous les sites": "All sites",
    "Aire entre la courbe du plan de base et la courbe perturbée, en « activités-périodes » (1 = toutes les activités en retard d'une période).":
        "Area between the base-plan curve and the disrupted curve, in “activity-periods” (1 = all activities one period late).",
    "Compromis : **{r}** a le meilleur plan de base mais pas la meilleure robustesse — efficacité et résilience ne vont pas forcément ensemble.":
        "Trade-off: **{r}** has the best base plan but not the best robustness — efficiency and resilience do not necessarily go together.",
    "{d:+.0f} périodes à la fin": "{d:+.0f} periods at the end",
    "Conclusions sur la résilience": "Conclusions on resilience",
    "Absorbée": "Absorbed",
    "Adaptée": "Adapted",
    "Partiellement adaptée": "Partially adapted",
    "Vulnérable": "Vulnerable",
    "Synthèse": "Summary",
    "Pertes par perturbation": "Losses by disruption",
    "Carte de résilience": "Resilience map",
    "Courbe de résilience": "Resilience curve",
    "Sites exposés": "Exposed sites",
    "Comparer les exécutions": "Compare runs",
    "Conclusions": "Conclusions",
    "Avec replanification, c'est **{r}** qui perd le moins ({p}) : la variante la plus robuste n'est pas forcément la plus adaptable.":
        "With re-planning, **{r}** loses the least ({p}): the most robust variant is not necessarily the most adaptable.",
    # --- BIM : retard et indicateurs ---
    "Échéance du site": "Site deadline",
    "Fin prévue du montage": "Planned assembly finish",
    "Retard du projet": "Project delay",
    "Pénalité de retard estimée": "Estimated delay penalty",
    "Le site {s} finit à t = {f:.0f}, soit {r:.0f} période(s) après son échéance ({e:.0f}).":
        "Site {s} finishes at t = {f:.0f}, {r:.0f} period(s) after its deadline ({e:.0f}).",
    "Avancement à t = {t}": "Progress at t = {t}",
    "Éléments montés / en cours": "Elements installed / in progress",
    "Glissement de la fin du site": "Site finish slippage",
    "Activités retardées": "Delayed activities",
    "Glissement moyen": "Mean slippage",
    "Activité la plus retardée": "Most delayed activity",
    "Choisissez un plan perturbé (scénario) pour comparer chaque activité au plan de base.":
        "Choose a disrupted plan (scenario) to compare each activity with the base plan.",
    "Retards par activité": "Delays by activity",
    "Fin du montage du site − échéance (site_parameters), si positif.": "Site assembly finish − deadline (site_parameters), if positive.",
    "Retard × coût de retard par période (site_parameters.delay_cost).": "Delay × delay cost per period (site_parameters.delay_cost).",
    "Le site {s} finit à t = {f:.0f}, dans les délais (marge de {m:.0f} période(s)).":
        "Site {s} finishes at t = {f:.0f}, on time ({m:.0f} period(s) of slack).",
    "Part des éléments de la maquette montés.": "Share of the model's elements installed.",
    "Écart à l'avancement prévu": "Gap to planned progress",
    "Indice de performance des délais (SPI)": "Schedule performance index (SPI)",
    "Activités restantes": "Remaining activities",
    "Périodes restantes": "Remaining periods",
    "Fin du plan affiché − fin du plan de base.": "Finish of the displayed plan − finish of the base plan.",
    "Plan affiché": "Displayed plan",
    "Courbe d'avancement du montage du site {s} (% des activités terminées)": "Assembly progress curve of site {s} (% of activities completed)",
    "Mode": "Mode",
    "Début (plan de base)": "Start (base plan)",
    "Fin (plan de base)": "Finish (base plan)",
    "Glissement": "Slippage",
    "Plan de base : fin t = {f:.0f} · glissement {d:+.0f}": "Base plan: finish t = {f:.0f} · slippage {d:+.0f}",
    "{d:.0f} pér. de retard": "{d:.0f} per. late",
    "marge de {m:.0f} pér.": "{m:.0f} per. of slack",
    "Avancement du plan affiché − avancement du plan de base à la même période.":
        "Progress of the displayed plan − progress of the base plan at the same period.",
    "Avancement réel ÷ avancement prévu (plan de base) à t. < 1 : en retard ; > 1 : en avance.":
        "Actual progress ÷ planned progress (base plan) at t. < 1: behind; > 1: ahead.",
    "Plan de base (prévu)": "Base plan (planned)",
    "en retard (monté dans le plan de base à cette date)": "late (installed in the base plan by this date)",
    "à l'heure ou en avance": "on time or early",
    "retard de 1 à 5 périodes": "1 to 5 periods late",
    "retard de plus de 5 périodes": "more than 5 periods late",
    "{n} éléments en retard": "{n} elements late",
    "Retard par activité": "Delay by activity",
    # --- Gantt interactif ---
    "Tout afficher": "Show all",
    "Tout déplier": "Expand all",
    "Tout replier": "Collapse all",
    "Glisser pour se déplacer · Ctrl + molette pour zoomer · cliquer une barre pour sa fiche · ▸ devant une ligne pour la déplier.":
        "Drag to pan · Ctrl + wheel to zoom · click a bar for its details · ▸ before a row to expand it.",
    "Retours à vide": "Empty returns",
    "Montage : activités par site (▸ pour déplier un site)": "Assembly: activities by site (▸ to expand a site)",
    "Montage du site {s} : une ligne par activité": "Assembly at site {s}: one row per activity",
    "Vue d'ensemble du plan": "Plan overview",
    "Aucune production dans ce plan.": "No production in this plan.",
    "Usine : lots de production par module (étiquette = quantité)": "Factory: production batches by module (label = quantity)",
    "Aucun transport dans ce plan.": "No transport in this plan.",
    "Destinations": "Destinations",
    "Destinations (vide = toutes)": "Destinations (empty = all)",
    "Transport : voyages par véhicule ({n} voyages)": "Transport: trips by vehicle ({n} trips)",
    "Aucune activité de montage dans ce plan.": "No assembly activity in this plan.",
    "mode {m}": "mode {m}",
    "Afficher le plan de base en fantôme (comparaison)": "Show the base plan as a ghost (comparison)",
    "départ": "departure",
    "arrivée": "arrival",
    "retour": "return",
    "périodes": "periods",
    "plan de base (fantôme)": "base plan (ghost)",
    "Toutes les destinations": "All destinations",
    "retour à vide": "empty return",
    "Montage {s}": "Assembly {s}",
    "fin {t}": "finish {t}",
    "soulignée en rouge : finit après le plan de base": "red underline: finishes later than the base plan",
    "fin T = {t}": "finish T = {t}",
    "échéance d'un site (trait rouge) ; barre soulignée de rouge = site en retard": "site deadline (red line); bar underlined in red = late site",
    "glissement": "slippage",
    "échéance {t}": "deadline {t}",
    "quantité": "quantity",
    "lot(s)": "batch(es)",
    "éléments": "items",
    "Livraisons vers {s}": "Deliveries to {s}",
    "retard de {r} pér. sur l'échéance": "{r} per. past the deadline",
    # --- tableau de bord (style Power BI) ---
    "Avancement du montage (% des activités terminées)": "Assembly progress (% of activities completed)",
    "Avec un filtre, seuls les coûts rattachés à un site et à une date sont répartis (montage, transport) ; les stocks et pénalités restent au niveau du projet.":
        "With a filter, only costs tied to a site and a date are allocated (assembly, transport); inventory and penalties stay at project level.",
    "B vs A": "B vs A",
    "Chaîne usine → transport → chantiers · instance {i}": "Factory → transport → sites chain · instance {i}",
    "Cliquez sur un site (ou encadrez-en plusieurs) pour filtrer tous les visuels. ⚠ = au moins un plan dépasse l'échéance.":
        "Click a site (or box-select several) to filter every visual. ⚠ = at least one plan misses the deadline.",
    "Comme la figure 6.13 et la section 7.5 : Min-durée bascule vers les modes rapides, Min-coût vers les modes économiques et consomme les marges sur échéance. Marge négative en rouge.":
        "As in figure 6.13 and section 7.5: Min-time switches to fast modes, Min-cost to economical modes and uses up the deadline slack. Negative slack in red.",
    "Comme les figures 6.10 et 6.11 : Min-coût étale la production au rythme des chantiers (JIT), Min-durée la concentre en début d'horizon et constitue un stock. La production n'est pas rattachée à un site : seul le filtre de périodes s'applique.":
        "As in figures 6.10 and 6.11: Min-cost spreads production at the pace of the sites (JIT), Min-time concentrates it early and builds inventory. Production is not tied to a site: only the period filter applies.",
    "Comme les tableaux 6.4 et 7.4 du mémoire. Les « voyages » comptent un chargement par type de module (même convention que le mémoire) ; les « départs » comptent les départs de véhicules. Utilisation moyenne = ressource consommée / capacité sur [1, T]. Indicateurs du projet entier (sans filtre).":
        "As in tables 6.4 and 7.4 of the thesis. \"Trips\" count one load per module type (same convention as the thesis); \"departures\" count vehicle departures. Average utilisation = resource used / capacity over [1, T]. Whole-project indicators (no filter).",
    "Coût de montage + transport par site (périmètre)": "Assembly + transport cost by site (scope)",
    "Coût filtré": "Filtered cost",
    "montage + transport": "assembly + transport",
    "Coûts imputables au périmètre filtré": "Costs attributable to the filtered scope",
    "Durée totale T": "Total duration T",
    "Départs par type de véhicule (périmètre)": "Departures by vehicle type (scope)",
    "Effacer": "Clear",
    "Fenêtre de périodes": "Period window",
    "Fin du montage, échéance et marge par site": "Assembly finish, deadline and slack by site",
    "Lots (fenêtre)": "Batches (window)",
    "Modules livrés sur les chantiers par période": "Modules delivered to sites per period",
    "Modules livrés sur les chantiers (par tranche de {n} périodes)": "Modules delivered to sites (per {n}-period bucket)",
    "Modules produits (cumul)": "Modules produced (cumulative)",
    "Par défaut : A = dernière exécution Min-coût, B = dernière exécution Min-durée, comme dans le mémoire.":
        "By default: A = latest Min-cost run, B = latest Min-time run, as in the thesis.",
    "Part de chaque poste (% du coût total)": "Share of each cost item (% of total cost)",
    "Plan A": "Plan A",
    "Plan B (comparaison, facultatif)": "Plan B (comparison, optional)",
    "Plans comparés (A et B)": "Compared plans (A and B)",
    "Ressources critiques (classées par nombre de périodes à pleine capacité)": "Critical resources (ranked by number of periods at full capacity)",
    "Réinitialiser les filtres": "Reset filters",
    "Valeurs du plan A ; flèche verte = B meilleur que A (plus bas), rouge = moins bon. Les tuiles « périmètre » et « fenêtre » suivent les filtres ; coût et durée totaux portent sur le projet entier. Mini-courbes : A en bleu, B en orange.":
        "Plan A values; green arrow = B better than A (lower), red = worse. \"Scope\" and \"window\" tiles follow the filters; total cost and duration cover the whole project. Sparklines: A in blue, B in orange.",
    "Voyages (filtre)": "Trips (filtered)",
    "chargements par module": "loads per module",
    "filtre croisé (clic sur un graphique) : <b>{s}</b> — double-cliquez sur le graphique pour l'effacer":
        "cross-filter (chart click): <b>{s}</b> — double-click the chart to clear it",
    "fin à t = {t:.0f}": "ends at t = {t:.0f}",
    "marge min.": "min. slack",
    "projet entier": "whole project",
    "pér.": "per.",
    "périmètre : <b>{n} / {N}</b> sites · périodes <b>{a} → {b}</b>": "scope: <b>{n} / {N}</b> sites · periods <b>{a} → {b}</b>",
    "Indicateurs détaillés": "Detailed indicators",
    "Exporter (CSV)": "Export (CSV)",
    "modules": "modules",
    "- Absorbées par le plan (|ΔT| < 1 %) : {l}.": "- Absorbed by the plan (|ΔT| < 1%): {l}.",
    "- Avec replanification, l'écart passe à {d:+.1f} % : la réoptimisation récupère {r:.0f} % de la perte.": "- With rescheduling, the gap becomes {d:+.1f}%: re-optimisation recovers {r:.0f}% of the loss.",
    "- Perturbation la plus pénalisante sans replanification : **{s}** ({d:+.1f} % de durée).": "- Most damaging disruption without rescheduling: **{s}** ({d:+.1f}% duration).",
    "0 = replanification dès la période 1 (information parfaite, comme le mémoire).": "0 = rescheduling from period 1 (perfect information, as in the thesis).",
    "Activités": "Activities",
    "Aucun fichier dans scenarios/ : composez des scénarios dans BUILD › « Scénarios ».": "No file in scenarios/: build scenarios in BUILD › \"Scenarios\".",
    "Aucun résultat pour l'instant : lancez un calcul à l'étape 4.": "No results yet: start a run at step 4.",
    "Aucune instance dans donnees/ : ajoutez un fichier Excel dans la Bibliothèque de modèles.": "No instance in donnees/: add an Excel file in the Model library.",
    "Avec moins de 3 graines, aucun intervalle de confiance ne peut être calculé.": "With fewer than 3 seeds, confidence intervals are unreliable.",
    "Calcul lancé. Il continue même si vous fermez la page. Passez à l'étape « Conclusions » quand il est terminé.": "Run started. It keeps going even if you close the page. Go to the \"Conclusions\" step when it has finished.",
    "Ce modèle n'a pas de calendrier de livraisons : scénarios exclus : ": "This model has no delivery calendar: excluded scenarios: ",
    "Cette exécution ne contient que le plan de base : T = {t:.0f}, C = {c:,.0f} $.": "This run only contains the base plan: T = {t:.0f}, C = ${c:,.0f}.",
    "Choisissez les données du projet (dans la barre latérale, « Modèle ouvert ») et l'objectif à optimiser.": "Choose the project data (in the sidebar, \"Open model\") and the objective to optimise.",
    "Choisissez les perturbations à tester. Le plan de base est toujours calculé ; chaque scénario est ensuite comparé à ce plan.": "Choose the disruptions to test. The base plan is always computed; each scenario is then compared with it.",
    "Cinq étapes, des valeurs par défaut raisonnables et une aide ⓘ sur chaque paramètre. Les pages BUILD / EXPLORE / ANALYZE restent disponibles pour aller plus loin.": "Five steps, sensible defaults and ⓘ help on every parameter. The BUILD / EXPLORE / ANALYZE pages remain available to go further.",
    "Graines : entiers séparés par des espaces (ex. 1 2 3).": "Seeds: integers separated by spaces (e.g. 1 2 3).",
    "Instance": "Instance",
    "Les valeurs par défaut conviennent pour une première analyse. Passez la souris sur ⓘ pour le rôle de chaque paramètre.": "The defaults are fine for a first analysis. Hover over ⓘ to see what each parameter does.",
    "Matières : ": "Materials: ",
    "Modules": "Modules",
    "Objectif (modèle de Y. Hamouda)": "Objective (Y. Hamouda's model)",
    "Parcours guidé": "Guided workflow",
    "Pas de plan de base dans cette exécution.": "No base plan in this run.",
    "Perturbation connue à la période t (replanification en cours de projet)": "Disruption known at period t (mid-project rescheduling)",
    "Pour aller plus loin": "Go further",
    "Précédent": "Previous",
    "Préréglage du calcul": "Computation preset",
    "Replanification à partir de t =": "Rescheduling from t =",
    "Scénarios à lancer": "Scenarios to run",
    "Écarts moyens au plan de base (même graine) ; ± = demi-largeur de l'intervalle de confiance à 95 % entre graines (loi de Student), affichée à partir de 2 graines.": "Mean gaps to the base plan (same seed); ± = half-width of the 95% confidence interval across seeds (Student's t), shown from 2 seeds.",
    "élite": "elite",
    "Assistant pas à pas : modèle, scénarios, paramètres, lancement, conclusions.": "Step-by-step assistant: model, scenarios, parameters, run, conclusions.",
    "temps restant estimé ≈ {r}": "estimated time left ≈ {r}",
    "étape {k}/{n}": "step {k}/{n}",
    "Le fichier Excel d'entrée (sites, usine, flotte, matières, activités de montage). Chaque modification s'enregistre sous un nouveau nom ; l'original n'est jamais écrasé.": "The input Excel file (sites, factory, fleet, materials, assembly activities). Every change is saved under a new name; the original is never overwritten.",
    "Objectif optimisé par le GA de Y. Hamouda : durée totale T ou coût total C. Les variantes « avec calendrier de livraisons » respectent les livraisons échelonnées des matières (feuille initial_nonrenewable) ; les variantes « sous contrainte » imposent un budget ou un délai maximal ε.": "Objective optimised by Y. Hamouda's GA: total duration T or total cost C. The \"with delivery calendar\" variants follow the staggered material deliveries (initial_nonrenewable sheet); the \"constrained\" variants impose a maximum budget or deadline ε.",
    "Taille de l'optimisation. « Rapide » sert à vérifier que tout fonctionne (résultats peu fiables). « Mémoire » reprend les paramètres du tableau 6.1 du mémoire (population 100, 300 générations, élite 15) : comptez plusieurs heures par optimisation sur l'instance 10 sites.": "Size of the optimisation. \"Quick\" checks that everything works (unreliable results). \"Thesis\" uses the parameters of table 6.1 of the thesis (population 100, 300 generations, elite 15): expect several hours per optimisation on the 10-site instance.",
    "Nombre de plans candidats évalués à chaque génération. Plus elle est grande, plus la recherche est large (et lente).": "Number of candidate plans evaluated at each generation. Larger means a wider (and slower) search.",
    "Nombre d'itérations du GA. Le calcul s'arrête plus tôt si la meilleure solution ne s'améliore plus (stagnation).": "Number of GA iterations. The run stops earlier if the best solution no longer improves (stagnation).",
    "Arrêt anticipé : nombre de générations sans amélioration après lequel le GA s'arrête.": "Early stop: number of generations without improvement after which the GA stops.",
    "Chaque graine relance le GA avec un autre tirage aléatoire. Avec 3 graines ou plus, les résultats sont donnés en moyenne avec un intervalle de confiance à 95 %.": "Each seed reruns the GA with another random draw. With 3 seeds or more, results are given as means with a 95% confidence interval.",
    "Coché : le GA choisit le mode d'exécution de chaque activité de montage (rapide et cher, ou lent et économique). Décoché : le mode le plus rapide est imposé (réglage d'origine du modèle min_time).": "Checked: the GA chooses the execution mode of each assembly activity (fast and expensive, or slow and cheap). Unchecked: the fastest mode is imposed (original setting of the min_time model).",
    "Dernière période que le modèle peut utiliser. Trop courte, les plans deviennent infaisables ; l'instance 10 sites demande environ 900 périodes.": "Last period the model may use. Too short and plans become infeasible; the 10-site instance needs about 900 periods.",
    "Borne de la contrainte : budget maximal (C ≤ ε) ou délai maximal (T ≤ ε).": "Constraint bound: maximum budget (C ≤ ε) or maximum duration (T ≤ ε).",
    "Avec replanification, le GA est relancé sur les données perturbées (capacité d'adaptation). Sans, le plan existant est seulement redécodé (capacité d'absorption). Cocher pour comparer les deux.": "With rescheduling, the GA is rerun on the disrupted data (adaptive capacity). Without, the existing plan is only re-decoded (absorptive capacity). Check to compare both.",
    "Période à laquelle la perturbation est connue. Ce qui a commencé avant reste figé ; seul le reste du projet est replanifié. 0 = replanification dès la période 1 (information parfaite).": "Period at which the disruption becomes known. What started before stays frozen; only the rest of the project is rescheduled. 0 = rescheduling from period 1 (perfect information).",
    "Perturbations appliquées au plan de base (retard fournisseur, perte de capacité, trajets allongés…). Un scénario peut combiner plusieurs perturbations.": "Disruptions applied to the base plan (supplier delay, capacity loss, longer trips…). A scenario can combine several disruptions.",
    "Reprendre le plan de base d'une exécution antérieure évite de le réoptimiser : seuls les scénarios sont évalués.": "Reusing the base plan of an earlier run avoids re-optimising it: only the scenarios are evaluated.",
    "Rapide : test de l'outil (pop. 10 × 5 générations, 1 graine)": "Quick: tool test (pop. 10 × 5 generations, 1 seed)",
    "Standard (pop. 30 × 40 générations, 3 graines)": "Standard (pop. 30 × 40 generations, 3 seeds)",
    "Mémoire : paramètres du tableau 6.1 de Y. Hamouda (pop. 100 × 300 générations, élite 15, 5 graines)": "Thesis: Y. Hamouda's table 6.1 parameters (pop. 100 × 300 generations, elite 15, 5 seeds)",
    "Modèle et données": "Model and data",
    "Paramètres": "Parameters",
    "Lancement": "Run",
    "Fichier de scénarios": "Scenario file",
    "Bibliothèque de perturbations (Monte-Carlo)": "Disruption library (Monte Carlo)",
    "Orange : on garde le plan existant (absorption). Bleu : on réoptimise (adaptation). L'écart entre les deux barres est la valeur de la replanification. Traits : intervalle de confiance à 95 % entre graines.": "Orange: the existing plan is kept (absorption). Blue: the plan is re-optimised (adaptation). The gap between the two bars is the value of rescheduling. Whiskers: 95% confidence interval across seeds.",
    "Barres d'erreur : intervalle de confiance à 95 % de la moyenne entre graines (loi de Student). Un intervalle qui contient 0 signifie que l'effet n'est pas établi avec ce nombre de graines.": "Error bars: 95% confidence interval of the mean across seeds (Student's t). An interval containing 0 means the effect is not established with this number of seeds.",
    "Demi-largeur de l'intervalle de confiance à 95 % entre graines (vide avec une seule graine).": "Half-width of the 95% confidence interval across seeds (empty with a single seed).",
    "± IC 95 % (ΔC %)": "± 95% CI (ΔC %)",
    "± IC 95 % (ΔT %)": "± 95% CI (ΔT %)",
    "1. Paramètres du calcul": "1. Run parameters",
    "2. Plan de base": "2. Base plan",
    "3. Pertes par perturbation ({c})": "3. Losses by disruption ({c})",
    "4. Distribution Monte-Carlo": "4. Monte Carlo distribution",
    "Avec replanif.": "With resched.",
    "Calendrier de livraisons des matières : celui de la feuille initial_nonrenewable de l'instance.": "Material delivery calendar: the one in the instance's initial_nonrenewable sheet.",
    "Classe": "Class",
    "Durée totale T = {t} périodes ; coût total C = {c} (moyenne sur {n} graine(s)).": "Total duration T = {t} periods; total cost C = {c} (mean over {n} seed(s)).",
    "Exécution : ": "Run: ",
    "Généré le : ": "Generated on: ",
    "Hypothèses à valider": "Assumptions to validate",
    "Imprimer / enregistrer en PDF": "Print / save as PDF",
    "Instance : ": "Instance: ",
    "Le modèle GA-SSGS de Y. Hamouda est utilisé sans modification ; les perturbations sont appliquées aux données lues par sa fonction read_excel_data.": "Y. Hamouda's GA-SSGS model is used unchanged; disruptions are applied to the data read by its read_excel_data function.",
    "Modes de montage libres": "Free assembly modes",
    "Modèle : ": "Model: ",
    "Montant": "Amount",
    "Ouvrez le fichier dans un navigateur puis « Imprimer › Enregistrer en PDF ».": "Open the file in a browser, then \"Print › Save as PDF\".",
    "Pas de scénario de perturbation dans cette exécution.": "No disruption scenario in this run.",
    "Perte avec replanif. (%)": "Loss with resched. (%)",
    "Perte de {c} par perturbation (%)": "{c} loss by disruption (%)",
    "Perte sans replanif. (%)": "Loss without resched. (%)",
    "Perte sans replanification sur les tirages (%)": "Loss without rescheduling across draws (%)",
    "Population × générations": "Population × generations",
    "Rapport PDF (page à imprimer)": "PDF report (printable page)",
    "Rapport Word (.docx)": "Word report (.docx)",
    "Rapport Word indisponible : installez python-docx (pip install python-docx).": "Word report unavailable: install python-docx (pip install python-docx).",
    "Rapport d'analyse de résilience": "Resilience analysis report",
    "Rapport impossible pour cette exécution : {e}": "Report not available for this run: {e}",
    "Replanification": "Rescheduling",
    "Replanification dès la période 1 : information parfaite sur la perturbation (borne optimiste de la valeur de la replanification).": "Rescheduling from period 1: perfect information on the disruption (optimistic bound on the value of rescheduling).",
    "Replanification à t = {t} : les activités de montage commencées avant t gardent leur mode et leur date ; la production et le transport déjà engagés ne sont pas figés explicitement (ils suivent le montage). À valider avec Y. Hamouda.": "Rescheduling at t = {t}: assembly activities started before t keep their mode and date; production and transport already committed are not explicitly frozen (they follow assembly). To be validated with Y. Hamouda.",
    "Récupération (%)": "Recovery (%)",
    "Sans replanif.": "Without resched.",
    "Sans replanification = le plan existant (mêmes priorités) est redécodé sur les données perturbées ; avec replanification = nouvelle optimisation par le GA.": "Without rescheduling = the existing plan (same priorities) is re-decoded on the disrupted data; with rescheduling = new GA optimisation.",
    "Scénarios Monte-Carlo : types de perturbation tirés du corpus (Yang et al., 2021 ; Wuni et al., 2020 ; Nesarnobari et al., 2024) ; probabilités et ampleurs = hypothèses de départ à calibrer.": "Monte Carlo scenarios: disruption types drawn from the corpus (Yang et al., 2021; Wuni et al., 2020; Nesarnobari et al., 2024); probabilities and magnitudes = starting assumptions to calibrate.",
    "Texte généré automatiquement par l'outil d'aide à la décision ; à vérifier et à nuancer avant toute citation.": "Text generated automatically by the decision-support tool; check and qualify before quoting.",
    "{n} graine(s) seulement : les intervalles de confiance ne sont pas disponibles ou peu fiables.": "Only {n} seed(s): confidence intervals are unavailable or unreliable.",
    "{n} tirages : perte médiane {p50} %, P90 {p90} %, P95 {p95} %, probabilité d'une perte > 5 % : {pr} %.": "{n} draws: median loss {p50}%, P90 {p90}%, P95 {p95}%, probability of a loss > 5%: {pr}%.",
    "Écart au plan de base de même graine. ± = demi-largeur de l'intervalle de confiance à 95 % entre graines (« — » avec une seule graine).": "Gap to the base plan with the same seed. ± = half-width of the 95% confidence interval across seeds (\"—\" with a single seed).",
    "0 = tout l'horizon ou un seul événement selon le type.": "0 = whole horizon or a single event, depending on the type.",
    "Ampleur max": "Max magnitude",
    "Ampleur min": "Min magnitude",
    "Chaque ligne relie une source d'incertitude du corpus à une perturbation du modèle. Les sources justifient le type de perturbation ; les probabilités et ampleurs par défaut sont des hypothèses à calibrer (avis d'experts, données de projets).": "Each row links a source of uncertainty from the corpus to a model disruption. The sources justify the type of disruption; default probabilities and magnitudes are assumptions to calibrate (expert opinion, project data).",
    "Chaque tirage devient un scénario MC_001, MC_002… Le calcul coûte une optimisation par tirage et par graine si la replanification est cochée.": "Each draw becomes a scenario MC_001, MC_002… The run costs one optimisation per draw and seed if rescheduling is checked.",
    "Durée (périodes)": "Duration (periods)",
    "Enregistrer comme fichier de scénarios": "Save as a scenario file",
    "Enregistrer sous (scenarios/…xlsx)": "Save as (scenarios/…xlsx)",
    "Enregistré : {f}": "Saved: {f}",
    "Fenêtre des débuts (périodes)": "Start window (periods)",
    "Graine du tirage": "Draw seed",
    "HYPOTHÈSE à calibrer : faible 0,10 · moyenne 0,25 · élevée 0,40.": "ASSUMPTION to calibrate: low 0.10 · medium 0.25 · high 0.40.",
    "Les perturbations datées commencent à une période tirée entre 1 et cette valeur.": "Dated disruptions start at a period drawn between 1 and this value.",
    "Nombre de tirages": "Number of draws",
    "Prob. par livraison": "Prob. per delivery",
    "Probabilité par scénario": "Probability per scenario",
    "Source (corpus)": "Source (corpus)",
    "Source d'incertitude": "Source of uncertainty",
    "Voir les scénarios tirés": "See the drawn scenarios",
    "{n} scénarios tirés : {k} sans événement, {m:.1f} événements en moyenne.": "{n} scenarios drawn: {k} without any event, {m:.1f} events on average.",
    "Distribution de la perte de {c} sur les tirages Monte-Carlo (%)": "Distribution of the {c} loss across Monte Carlo draws (%)",
    "Effet moyen de chaque événement sur la perte sans replanification (points de %)": "Mean effect of each event on the loss without rescheduling (% points)",
    "Max": "Max",
    "Moyenne": "Mean",
    "P(perte > 10 %)": "P(loss > 10%)",
    "P(perte > 5 %)": "P(loss > 5%)",
    "Pas de perte calculable sur ces tirages.": "No computable loss on these draws.",
    "Rapport en un clic (Word / PDF)": "One-click report (Word / PDF)",
    "Scénarios MC_… tirés dans la bibliothèque de perturbations : chaque tirage combine les événements survenus selon leurs probabilités. Les pertes sont rapportées au plan de base.": "MC_… scenarios drawn from the disruption library: each draw combines the events that occurred according to their probabilities. Losses are relative to the base plan.",
    "Tirages": "Draws",
    "perte moyenne avec / sans l'événement": "mean loss with / without the event",
    "présent dans {n} tirages": "present in {n} draws",
    "tirages": "draws",
    "Écart entre la perte moyenne des tirages où l'événement survient et celle des autres tirages : une lecture descriptive, pas un effet causal isolé (les événements se cumulent).": "Difference between the mean loss of draws where the event occurs and that of the other draws: a descriptive reading, not an isolated causal effect (events add up).",
    "Dernière période de disponibilité. Vide = tout l'horizon.": "Last period of availability. Empty = whole horizon.",
    "Disponibilités lues dans la feuille module_availability du fichier d'entrée (elles remplacent les valeurs saisies ici auparavant).": "Availability read from the module_availability sheet of the input file (it replaces values entered here earlier).",
    "Disponible à partir de (période)": "Available from (period)",
    "Feuille module_availability ajoutée aux tables d'entrée (non enregistrée).": "module_availability sheet added to the input tables (not saved).",
    "Jusqu'à (période)": "Until (period)",
    "La feuille est ajoutée aux tables d'entrée ; enregistrez ensuite l'instance sous un nouveau nom (BUILD › « Tables d'entrée »). Le modèle de Y. Hamouda l'ignore : elle sert aux changements de design et à la validation.": "The sheet is added to the input tables; then save the instance under a new name (BUILD › \"Input tables\"). Y. Hamouda's model ignores it: it is used for design changes and validation.",
    "Module": "Module",
    "Première période où l'usine ou le fournisseur peut fournir ce module. Vide = dès la période 1.": "First period at which the factory or supplier can provide this module. Empty = from period 1.",
    "Écrire ces disponibilités dans le fichier d'entrée (feuille module_availability)": "Write this availability to the input file (module_availability sheet)",
    "Appliquer au calendrier": "Apply to the calendar",
    "Bibliothèque de perturbations du corpus et tirage Monte-Carlo": "Corpus disruption library and Monte Carlo draws",
    "Intervalle (périodes)": "Interval (periods)",
    "Nombre de livraisons": "Number of deliveries",
    "Première livraison (période)": "First delivery (period)",
    "Quantité totale": "Total quantity",
    "Remplace les lignes de cette matière par {n} livraisons de {q} unités aux périodes {t}.": "Replaces this material's rows with {n} deliveries of {q} units at periods {t}.",
    "Échelonner les livraisons d'une matière": "Stagger a material's deliveries",
    "Monte-Carlo": "Monte Carlo",
    "Disponibilité des modules (facultatif) : disponible (1/0), quantité maximale, période de début et de fin. Lue par « Changements de design » ; ignorée par le modèle de Y. Hamouda.": "Module availability (optional): available (1/0), maximum quantity, start and end period. Read by \"Design changes\"; ignored by Y. Hamouda's model.",
    "Délai d'approvisionnement long ou incertain": "Long or uncertain material lead time",
    "Mauvaise performance d'un fournisseur (livraison partielle)": "Poor supplier performance (partial delivery)",
    "Panne ou indisponibilité de machines à l'usine": "Factory machine breakdown or unavailability",
    "Manque de main-d'œuvre qualifiée à l'usine": "Lack of skilled factory workers",
    "Transport longue distance, congestion": "Long-distance transport, congestion",
    "Panne de grue / engin de levage sur un chantier": "Crane / hoisting equipment failure on a site",
    "Intempéries sévères (équipes de montage réduites)": "Severe weather (reduced assembly crews)",
    "Aire de stockage sur site trop petite": "On-site storage area too small",
    "Mode sombre": "Dark mode",
    "Thème sombre pour l'interface et les graphiques (cartes 3D et maquette BIM inchangées).": "Dark theme for the interface and charts (3D maps and BIM model unchanged).",
    "Un fichier attendu est introuvable : {f}": "An expected file is missing: {f}",
    "Vérifiez qu'il n'a pas été déplacé ou renommé (dossiers donnees/, scenarios/, resultats/).": "Check that it has not been moved or renamed (donnees/, scenarios/, resultats/ folders).",
    "Une feuille, une colonne ou une valeur attendue manque : {k}": "An expected sheet, column or value is missing: {k}",
    "Validez les tables d'entrée (BUILD › « Tables d'entrée » › Valider) ; l'instance n'a peut-être pas le format du modèle de Y. Hamouda.": "Validate the input tables (BUILD › \"Input tables\" › Validate); the instance may not follow Y. Hamouda's model format.",
    "Accès refusé à un fichier : {f}": "Access denied to a file: {f}",
    "Fermez le fichier s'il est ouvert dans Excel, puis réessayez.": "Close the file if it is open in Excel, then try again.",
    "Mémoire insuffisante pour ce calcul ou cet affichage.": "Not enough memory for this computation or display.",
    "Réduisez le nombre de scénarios, de graines ou la taille du GA.": "Reduce the number of scenarios, seeds or the GA size.",
    "Une valeur n'a pas le bon format (texte au lieu d'un nombre ?) : {m}": "A value has the wrong format (text instead of a number?): {m}",
    "Corrigez la cellule dans les tables d'entrée, puis enregistrez l'instance.": "Fix the cell in the input tables, then save the instance.",
    "Une feuille du fichier Excel est absente : {m}": "A sheet of the Excel file is missing: {m}",
    "Le fichier d'entrée doit contenir les feuilles du modèle de Y. Hamouda.": "The input file must contain the sheets of Y. Hamouda's model.",
    "Une erreur inattendue est survenue ({n}) : {m}": "An unexpected error occurred ({n}): {m}",
    "Rechargez la page ; si l'erreur revient, envoyez le détail technique ci-dessous.": "Reload the page; if the error comes back, send the technical details below.",
    "Activités de montage décalées": "Assembly activities shifted",
    "Activités qui finissent après leur fin au plan de base.": "Activities that finish later than in the base plan.",
    "Coût C (scénario)": "Cost C (scenario)",
    "Durée T (scénario)": "Duration T (scenario)",
    "Début base": "Base start",
    "Début scénario": "Scenario start",
    "Fin base": "Base finish",
    "Fin du montage par site : plan de base (○) → scénario (●)": "Assembly finish by site: base plan (○) → scenario (●)",
    "Fin scénario": "Scenario finish",
    "Ligne jumelle : chaque ligne du scénario est suivie d'une ligne « ↳ plan de base » avec la bande d'écart de fin (+ rouge, − vert). Fantôme : superposition en pointillés. Écarts seulement : bandes de glissement sans les barres du plan de base.": "Twin row: each scenario row is followed by a “↳ base plan” row with the finish-gap band (+ red, − green). Ghost: dashed overlay. Gaps only: slip bands without the base-plan bars.",
    "Plan de base : C = {c}": "Base plan: C = {c}",
    "Plan de base : T = {t}": "Base plan: T = {t}",
    "Plan de base dans le Gantt": "Base plan in the Gantt",
    "Plan de base · montage {s}": "Base plan · assembly {s}",
    "Retard base": "Base delay",
    "Retard scénario": "Scenario delay",
    "Rouge : le site finit plus tard qu'au plan de base ; vert : plus tôt ; trait noir : échéance.": "Red: the site finishes later than in the base plan; green: earlier; black tick: deadline.",
    "Sites qui finissent plus tard": "Sites finishing later",
    "plan de base T = {t}": "base plan T = {t}",
    "pér. vs base": "per. vs base",
    "scénario": "scenario",
    "Écart au plan de base": "Gap to base plan",
    "Δ fin vs base": "Δ finish vs base",
    "Présentation": "Display",
    "Trait pointillé gris : plan de base (bande grise = intervalle de confiance à 95 % entre graines). Chaque point est la moyenne d'un scénario ; le segment le relie au plan de base, sa longueur est l'écart. À droite du trait = plus long ou plus cher que le plan de base.": "Grey dashed line: base plan (grey band = 95 % confidence interval across seeds). Each dot is a scenario mean; the segment links it to the base plan and its length is the gap. Right of the line = longer or more expensive than the base plan.",
    "plan de base {v}": "base plan {v}",
    "fin base": "base finish",
    "référence": "reference",
    "Ligne jumelle sous chaque ligne (base en gris + écart)": "Twin row under each row (base in grey + gap)",
    "Fantôme superposé (pointillés)": "Ghost overlay (dashed)",
    "Écarts seulement (bandes de glissement)": "Gaps only (slip bands)",
    "Masqué": "Hidden",
    "Écart au plan de base (barres)": "Gap to base plan (bars)",
    "Valeurs, avec le plan de base en référence": "Values, with the base plan as reference",
    "fin plus tardive que le plan de base (+)": "later finish than base plan (+)",
    "fin plus précoce (−)": "earlier finish (−)",
    "plan de base (ligne ↳)": "base plan (↳ row)",
    "glissement de la fin par rapport au plan de base (+)": "finish slip vs base plan (+)",
    "fin plan de base → scénario": "base-plan finish → scenario",
    "Plan de base de : {g}": "Base plan of: {g}",
    "Instance du problème : classeur Excel qui décrit le réseau usine → transport → chantiers (sites et échéances contractuelles, capacités de production et de stockage, flotte, ressources renouvelables et non renouvelables, activités de montage multimodes et leurs précédences). Toute modification est enregistrée sous un nouveau nom : l'instance d'origine n'est jamais écrasée.": "Problem instance: Excel workbook describing the factory → transport → site network (sites and contractual deadlines, production and storage capacities, fleet, renewable and non-renewable resources, multi-mode assembly activities and their precedences). Every change is saved under a new name: the original instance is never overwritten.",
    "Variante du modèle GA-SSGS de Y. Hamouda (planification intégrée production–transport–assemblage, multi-projets). Min-durée : minimise le makespan global T (fin du dernier chantier). Min-coût : minimise le coût total C (stock usine + transport + stock sur site + assemblage + pénalités de retard). Les variantes « avec calendrier de livraisons » respectent l'approvisionnement échelonné des ressources non renouvelables (feuille initial_nonrenewable). Les variantes « sous contrainte » appliquent la méthode ε-contrainte : un objectif est optimisé, l'autre est borné par ε.": "Variant of Y. Hamouda's GA-SSGS model (integrated, multi-project production–transportation–assembly planning). Min-duration minimises the global makespan T (completion of the last site). Min-cost minimises total cost C (factory inventory + transport + on-site inventory + assembly + tardiness penalties). Variants “with delivery schedule” comply with the staggered supply of non-renewable resources (initial_nonrenewable sheet). “Constrained” variants apply the ε-constraint method: one objective is optimised, the other is bounded by ε.",
    "Paramétrage de la métaheuristique. « Rapide » : vérification du fonctionnement (solutions de faible qualité). « Standard » : compromis qualité / temps de calcul. « Mémoire » : paramètres du tableau 6.1 de Y. Hamouda (population 100, 300 générations, élitisme 15) ; plusieurs heures par optimisation sur l'instance 10 sites.": "Metaheuristic settings. “Quick”: functional check (low-quality solutions). “Standard”: quality / computing-time trade-off. “Thesis”: parameters of Y. Hamouda's table 6.1 (population 100, 300 generations, elitism 15); several hours per optimisation on the 10-site instance.",
    "Taille de la population du GA : nombre de chromosomes (vecteurs de priorités des activités, modes et véhicules) évalués à chaque génération. Chaque chromosome est transformé en calendrier réalisable par le décodeur SSGS. Une population plus grande diversifie l'exploration de l'espace de recherche, au prix d'un temps de calcul proportionnel.": "GA population size: number of chromosomes (priority vectors for activities, modes and vehicles) evaluated at each generation. Each chromosome is turned into a feasible schedule by the SSGS decoder. A larger population diversifies the search, at a proportional computing cost.",
    "Nombre maximal de générations (itérations) du GA : sélection par tournoi, croisement BLX-α, mutation gaussienne et recherche locale périodique sur les meilleurs individus. Le calcul s'arrête plus tôt en cas de stagnation.": "Maximum number of GA generations (iterations): tournament selection, BLX-α crossover, Gaussian mutation and periodic local search on the best individuals. The run stops earlier on stagnation.",
    "Critère d'arrêt anticipé : nombre de générations consécutives sans amélioration de la meilleure fonction d'évaluation (fitness) au-delà duquel le GA s'arrête (convergence présumée).": "Early-stopping criterion: number of consecutive generations without improvement of the best fitness after which the GA stops (assumed convergence).",
    "Graines du générateur pseudo-aléatoire. Le GA étant stochastique, chaque graine donne une réplication indépendante de l'optimisation. Avec 3 graines ou plus, les écarts sont rapportés en moyenne avec un intervalle de confiance à 95 % (loi de Student) ; un effet dont l'intervalle contient 0 n'est pas établi.": "Pseudo-random generator seeds. The GA is stochastic, so each seed is an independent replication of the optimisation. With 3 seeds or more, gaps are reported as means with a 95 % confidence interval (Student's t); an effect whose interval contains 0 is not established.",
    "Problème multimode (MRCPSP) : chaque activité de montage peut être exécutée en mode MO1 (rapide, coûteux, plus de ressources), MO2 (standard) ou MO3 (économique, plus long). Coché : le GA choisit le mode de chaque activité (compromis durée–coût). Décoché : le mode le plus rapide est imposé (FORCE_FASTEST_ASSEMBLY_MODES, réglage d'origine de la variante Min-durée).": "Multi-mode problem (MRCPSP): each assembly activity can run in mode MO1 (fast, costly, more resources), MO2 (standard) or MO3 (economical, longer). Checked: the GA chooses each activity's mode (time–cost trade-off). Unchecked: the fastest mode is imposed (FORCE_FASTEST_ASSEMBLY_MODES, the original setting of the Min-duration variant).",
    "Horizon de planification H : dernière période utilisable par le décodeur. Un horizon trop court rend les calendriers infaisables (activités non ordonnançables, pénalité de violation) ; l'instance 10 sites demande environ 900 périodes.": "Planning horizon H: last period available to the decoder. Too short a horizon makes schedules infeasible (activities cannot be scheduled, violation penalty); the 10-site instance needs about 900 periods.",
    "Borne ε de la méthode ε-contrainte : budget maximal (C ≤ ε) pour la variante Min-durée sous budget, ou délai maximal (makespan T ≤ ε) pour la variante Min-coût sous délai. Une borne trop serrée rend le problème infaisable.": "Bound ε of the ε-constraint method: maximum budget (C ≤ ε) for Min-duration under budget, or maximum lead time (makespan T ≤ ε) for Min-cost under deadline. Too tight a bound makes the problem infeasible.",
    "Sans replanification : le calendrier de référence (plan de base) est redécodé tel quel sur les données perturbées ; l'écart mesure la capacité d'absorption (robustesse). Avec replanification : le GA est relancé sur les données perturbées ; l'écart restant mesure la capacité d'adaptation (réordonnancement réactif). Cocher pour comparer les deux.": "Without rescheduling: the reference schedule (base plan) is re-decoded as is on the disrupted data; the gap measures absorptive capacity (robustness). With rescheduling: the GA is rerun on the disrupted data; the remaining gap measures adaptive capacity (reactive rescheduling). Check to compare both.",
    "Date de détection de la perturbation (replanification en cours de projet, rolling horizon). Les activités de montage commencées avant t sont figées (date de début et mode) ; les autres ne peuvent débuter avant t. 0 = réordonnancement dès la période 1, avec information parfaite.": "Disruption detection time (mid-project rescheduling, rolling horizon). Assembly activities started before t are frozen (start date and mode); the others cannot start before t. 0 = rescheduling from period 1, with perfect information.",
    "Scénarios de perturbation appliqués au plan de base : défaillance ou retard fournisseur, livraison partielle, perte de capacité de production, indisponibilité d'équipe ou d'équipement de levage, allongement des délais de transport, capacité de stockage sur site réduite… Un scénario peut combiner plusieurs perturbations.": "Disruption scenarios applied to the base plan: supplier failure or delay, partial delivery, loss of production capacity, unavailable crew or hoisting equipment, longer transport lead times, reduced on-site storage capacity… A scenario may combine several disruptions.",
    "Réutiliser le plan de base (chromosome optimisé sans perturbation) d'une exécution antérieure évite de le réoptimiser : seuls les scénarios sont évalués, ce qui garantit aussi une référence identique pour comparer plusieurs séries de scénarios.": "Reusing the base plan (chromosome optimised without disruption) of an earlier run avoids re-optimising it: only the scenarios are evaluated, which also guarantees an identical reference when comparing several scenario sets.",
    "Paramètres de projet par site (chantier) : échéance contractuelle d_p et coût unitaire de retard par période (pénalité de retard = retard × coût unitaire).": "Project parameters per site: contractual deadline d_p and unit tardiness cost per period (tardiness penalty = delay × unit cost).",
    "Capacité de stockage sur site par type de module (aire d'entreposage temporaire avant la pose).": "On-site storage capacity per module type (temporary laydown area before installation).",
    "Coût unitaire de stockage d'un module sur site, par période (coût de possession).": "Unit on-site holding cost of a module per period.",
    "Calendrier d'approvisionnement des ressources non renouvelables (acier, béton…) : quantité livrée à chaque période (période 1 = stock initial). Utilisé par les variantes « avec calendrier de livraisons » ; un retard ou une rupture fournisseur s'y modélise.": "Supply schedule of non-renewable resources (steel, concrete…): quantity delivered in each period (period 1 = initial stock). Used by the “with delivery schedule” variants; supplier delays or shortfalls are modelled here.",
    "Stock initial (quantité totale disponible) de chaque ressource non renouvelable de production, pour les variantes sans calendrier de livraisons.": "Initial stock (total available quantity) of each non-renewable production resource, for the variants without a delivery schedule.",
    "Consommation unitaire de ressource non renouvelable (matière) par opération de fabrication de chaque module (nomenclature matières).": "Unit consumption of non-renewable resource (material) per manufacturing operation of each module (bill of materials).",
    "Disponibilité par période des ressources renouvelables de l'usine (main-d'œuvre, machines) partagées entre les lignes de préfabrication.": "Per-period availability of the factory's renewable resources (labour, machines) shared by the prefabrication lines.",
    "Capacité maximale de production par type de module : taille de lot maximale (modules par lot, lots sans chevauchement sur une même ligne).": "Maximum production capacity per module type: maximum batch size (modules per batch, non-overlapping batches on a line).",
    "Capacité maximale de stockage en usine par type de module (modules finis en attente d'expédition).": "Maximum factory storage capacity per module type (finished modules awaiting shipment).",
    "Stock initial de modules finis à l'usine et coût unitaire de stockage en usine par période.": "Initial stock of finished modules at the factory and unit factory holding cost per period.",
    "Durée de chaque opération de fabrication du module (gamme opératoire) ; la durée d'un lot est la longueur du chemin critique de ces opérations.": "Duration of each manufacturing operation of the module (routing); a batch's duration is the critical-path length of these operations.",
    "Relations de précédence (fin-début) entre opérations de fabrication d'un même module.": "Finish-to-start precedence relations between manufacturing operations of a module.",
    "Consommation de ressources renouvelables de l'usine par chaque opération de fabrication.": "Factory renewable resource consumption of each manufacturing operation.",
    "Flotte de transport : capacité de chaque véhicule (modules par voyage, ex. remorque, camion léger) et coût d'un voyage vers chaque site.": "Transport fleet: capacity of each vehicle (modules per trip, e.g. trailer, light truck) and cost of a trip to each site.",
    "Temps de trajet (délai de transport) entre l'usine et chaque site, en périodes.": "Travel time (transport lead time) between the factory and each site, in periods.",
    "Compatibilité véhicule–module : quels véhicules peuvent transporter quels modules (gabarit, modules volumétriques ou panneaux).": "Vehicle–module compatibility: which vehicles can carry which modules (size, volumetric modules or panels).",
    "Temps unitaires de chargement à l'usine et de déchargement sur site, par module.": "Unit loading time at the factory and unloading time on site, per module.",
    "Besoins en modules : quantité de chaque module requise par activité de montage (le module doit être livré sur site avant le début de l'activité).": "Module requirements: quantity of each module required by each assembly activity (the module must be delivered on site before the activity starts).",
    "Modes d'exécution des activités de montage (MRCPSP) : durée et coût de chaque activité selon le mode MO1 (rapide), MO2 (standard) ou MO3 (économique).": "Execution modes of assembly activities (MRCPSP): duration and cost of each activity in mode MO1 (fast), MO2 (standard) or MO3 (economical).",
    "Réseau de précédences (fin-début) entre activités de montage de chaque site.": "Finish-to-start precedence network between the assembly activities of each site.",
    "Ressources renouvelables d'assemblage disponibles sur chaque site (opérateurs, équipements de levage, autres équipements) : capacité par période.": "Renewable assembly resources available on each site (operators, hoisting equipment, other equipment): capacity per period.",
    "Stock initial des ressources non renouvelables d'assemblage sur chaque site.": "Initial stock of non-renewable assembly resources on each site.",
    "Consommation de ressources renouvelables d'assemblage par activité et par mode d'exécution.": "Renewable assembly resource consumption per activity and execution mode.",
    "Consommation de ressources non renouvelables d'assemblage par activité et par mode d'exécution.": "Non-renewable assembly resource consumption per activity and execution mode.",
    "Paramètres globaux du modèle (pondérations, bornes de normalisation).": "Global model parameters (weights, normalisation bounds).",
    "Disponibilité déclarée des modules (facultatif) : disponible (1/0), quantité maximale, fenêtre de disponibilité (début, fin). Lue par « Changements de design » ; ignorée par le modèle de Y. Hamouda.": "Declared module availability (optional): available (1/0), maximum quantity, availability window (start, end). Read by “Design changes”; ignored by Y. Hamouda's model.",
    "Coordonnées géographiques (latitude, longitude) des nœuds du réseau logistique : usine, fournisseurs, chantiers. Servent à la carte ; ignorées par le modèle.": "Geographic coordinates (latitude, longitude) of the logistics network nodes: factory, suppliers, sites. Used for the map; ignored by the model.",
    "Minimise le makespan global T sous le calendrier d'approvisionnement des ressources non renouvelables (livraisons échelonnées).": "Minimises the global makespan T under the supply schedule of non-renewable resources (staggered deliveries).",
    "Minimise le coût total C (stocks, transport, assemblage, pénalités de retard) sous le calendrier d'approvisionnement des ressources non renouvelables.": "Minimises total cost C (inventories, transport, assembly, tardiness penalties) under the supply schedule of non-renewable resources.",
    "ε-contrainte : minimise le makespan T sous un budget maximal C ≤ ε (stock initial de matières, sans calendrier de livraisons).": "ε-constraint: minimises makespan T under a maximum budget C ≤ ε (initial material stock, no delivery schedule).",
    "ε-contrainte : minimise le coût total C sous un délai maximal T ≤ ε (stock initial de matières, sans calendrier de livraisons).": "ε-constraint: minimises total cost C under a maximum lead time T ≤ ε (initial material stock, no delivery schedule).",
    "Retard d'approvisionnement : décale de N périodes les livraisons de la ressource non renouvelable prévues dans la fenêtre (rupture temporaire chez le fournisseur).": "Supply delay: shifts by N periods the non-renewable resource deliveries planned in the window (temporary supplier disruption).",
    "Fiabilité fournisseur : chaque livraison de la fenêtre est retardée avec la probabilité « prob », d'un délai tiré entre 1 et N périodes (variabilité du délai d'approvisionnement ; dépend de la graine).": "Supplier reliability: each delivery in the window is delayed with probability “prob”, by a lead time drawn between 1 and N periods (supply lead-time variability; seed-dependent).",
    "Livraison incomplète : retire la fraction indiquée des quantités livrées dans la fenêtre (1 = livraison annulée).": "Incomplete delivery: removes the given fraction of the quantities delivered in the window (1 = cancelled delivery).",
    "Stock de sécurité (tampon) : ajoute des unités de matière au stock initial ; son coût de possession n'est pas compté par le modèle.": "Safety (buffer) stock: adds material units to the initial stock; its holding cost is not counted by the model.",
    "Perte de capacité de production : retire une fraction de la ressource renouvelable d'usine (main-d'œuvre, machines) pendant la fenêtre (panne, absentéisme).": "Production capacity loss: removes a fraction of the factory's renewable resource (labour, machines) during the window (breakdown, absenteeism).",
    "Indisponibilité de ressources d'assemblage : retire une fraction de la ressource renouvelable de chantier (opérateurs, équipement de levage) sur les sites de la colonne « site », sur tout l'horizon (pénurie de main-d'œuvre qualifiée, panne de grue, intempéries).": "Assembly resource unavailability: removes a fraction of the on-site renewable resource (operators, hoisting equipment) on the sites of the “site” column, over the whole horizon (skilled-labour shortage, crane breakdown, bad weather).",
    "Allongement du délai de transport : multiplie par (1 + N) les temps de trajet vers et depuis le site (congestion, restrictions routières, détour).": "Longer transport lead time: multiplies by (1 + N) the travel times to and from the site (congestion, road restrictions, detour).",
    "Indisponibilité d'un véhicule de la flotte sur tout l'horizon (panne, réaffectation).": "One fleet vehicle unavailable over the whole horizon (breakdown, reassignment).",
    "Contrainte d'espace sur chantier : multiplie la capacité de stockage des modules sur le site (0,5 = moitié), ce qui limite les livraisons anticipées.": "On-site space constraint: multiplies the site's module storage capacity (0.5 = half), which limits early deliveries.",
    "Modification de l'échéance contractuelle du site : + N = échéance repoussée, − N = avancée.": "Change of the site's contractual deadline: + N = postponed, − N = brought forward.",
    "Taille de la population": "Population size",
    "Nombre de générations": "Number of generations",
    "Graines (réplications)": "Seeds (replications)",
    "Arrêt après stagnation (générations sans amélioration)": "Stop after stagnation (generations without improvement)",
    "Horizon de planification H (dernière période)": "Planning horizon H (last period)",
    "Réordonnancer après chaque perturbation (comparer absorption et adaptation)": "Reschedule after each disruption (compare absorption and adaptation)",
    "Date de détection t de la perturbation (réordonnancement en cours de projet)": "Disruption detection time t (mid-project rescheduling)",
    "Modes d'exécution libres (multimode : le choix du mode devient un levier)": "Free execution modes (multi-mode: mode choice becomes a lever)",
    "Horizon de planification": "Planning horizon",
    "Activité récente": "Recent activity",
    "Aide et glossaire du modèle": "Help and model glossary",
    "Aide à la décision pour la chaîne d'approvisionnement de la construction hors site : planification intégrée production → transport → assemblage (modèle GA-SSGS de Y. Hamouda) et résilience face aux perturbations.": "Decision support for the off-site construction supply chain: integrated production → transport → assembly planning (Y. Hamouda's GA-SSGS model) and resilience to disruptions.",
    "Aucune activité pour l'instant.": "No activity yet.",
    "Bienvenue": "Welcome",
    "Ouvrir le modèle": "Open model",
    "Pour bien démarrer": "Getting started",
    "Première connexion ? Commencez par le **Parcours guidé** : il choisit les données, les scénarios et les paramètres avec vous, lance le calcul et résume les conclusions.": "First time here? Start with the **Guided workflow**: it picks the data, scenarios and parameters with you, runs the computation and summarises the conclusions.",
    "Quoi de neuf dans l'outil ?": "What's new in the tool?",
    "Scénarios de perturbation du corpus": "Disruption scenarios from the literature",
    "Voir les résultats": "View results",
    "Accueil": "Home",
    "Résilience": "Resilience",
    "Maquette BIM": "BIM model",
    "Bibliothèque des instances": "Instance library",
    "Pas à pas, en 5 étapes": "Step by step, in 5 steps",
    "GA-SSGS et scénarios": "GA-SSGS and scenarios",
    "Absorption, adaptation": "Absorption, adaptation",
    "Indicateurs du plan": "Plan indicators",
    "Avancement 4D par site": "4D progress by site",
    "Cliquez sur une table à gauche pour l'ouvrir.": "Click a table on the left to open it.",
    "Fermer la table": "Close table",
    "{n} tables": "{n} tables",
    "{n} tables dans {g} domaines · instance {i}": "{n} tables in {g} domains · instance {i}",
    "- **Référence (budget)** : le plan de base de la même graine ; **réalisé** : le plan du scénario.\n- **Lots de travail** : chaque activité de montage (coût du mode retenu, réparti linéairement entre début et fin) et chaque voyage de transport (coût réparti entre départ et arrivée). La VA d'un voyage est valorisée au coût unitaire du plan de base pour le couple site × module.\n- **Ce que le modèle ne chiffre pas lot par lot** : la production en usine (aucun coût par lot) et les coûts de stockage (seulement des totaux par plan). Avec l'option « stockage », ces totaux sont répartis dans le temps au prorata d'un stock reconstitué (arrivées − consommation estimée par l'avancement du montage du site ; en usine : production − expéditions) : c'est une **hypothèse**.\n- **Pénalité de retard** (DelayCost) : exclue, ce n'est pas du travail ; elle apparaît dans le coût C du scénario.\n- **Coûts réels** : ce sont les coûts calculés par le modèle pour le plan perturbé, pas une comptabilité de chantier. Pour un suivi réel, remplacer CR par les coûts engagés et l'avancement par les relevés.": "- **Baseline (budget)**: the baseline plan of the same seed; **actual**: the scenario plan.\n- **Work packages**: each assembly activity (cost of the selected mode, spread linearly between start and finish) and each transport trip (cost spread between departure and arrival). The EV of a trip is valued at the baseline unit cost of its site × module pair.\n- **What the model does not cost package by package**: factory production (no cost per lot) and storage costs (only plan totals). With the “storage” option, these totals are spread over time in proportion to a reconstructed inventory (arrivals − consumption estimated from the site's assembly progress; at the factory: production − shipments): this is an **assumption**.\n- **Delay penalty** (DelayCost): excluded, it is not work; it appears in the scenario cost C.\n- **Actual costs**: these are the costs computed by the model for the disrupted plan, not site accounting. For real monitoring, replace AC with committed costs and progress with field measurements.",
    "Avancement (VA / BAC)": "Percent complete (EV / BAC)",
    "Budget (au plan de base) du travail réellement accompli dans le scénario à cette date.": "Baseline budget of the work actually completed in the scenario at this date.",
    "Budget du travail que le plan de base prévoyait d'avoir réalisé à la date d'analyse.": "Budget of the work the baseline plan expected to have completed by the status date.",
    "Budget à l'achèvement (BAC)": "Budget at completion (BAC)",
    "CR — coût réel": "AC — actual cost",
    "Courbes en S de la valeur acquise (cumul, $)": "Earned value S-curves (cumulative, $)",
    "Courbes pour": "Curves for",
    "Coût engagé à cette date dans le scénario (coûts calculés par le modèle).": "Cost incurred by this date in the scenario (costs computed by the model).",
    "Coût réel (CR)": "Actual cost (AC)",
    "Coût total du plan de base pour le périmètre choisi.": "Total baseline cost for the selected scope.",
    "Coûts pris en compte": "Costs included",
    "Date d'analyse (période)": "Status date (period)",
    "Délai acquis (ES)": "Earned schedule (ES)",
    "Délai puis coût : 🟢 ≥ 1 ; 🟡 0,90–1 ; 🔴 < 0,90": "Schedule then cost: 🟢 ≥ 1; 🟡 0.90–1; 🔴 < 0.90",
    "Estimation à l'achèvement (EAC = BAC / IPC)": "Estimate at completion (EAC = BAC / CPI)",
    "IPC": "CPI",
    "IPC = VA / CR. Supérieur à 1 : sous le budget ; inférieur à 1 : dépassement.": "CPI = EV / AC. Above 1: under budget; below 1: over budget.",
    "IPD": "SPI",
    "IPD = VA / VP. Supérieur à 1 : en avance ; inférieur à 1 : en retard. Revient à 1 en fin de projet : lire aussi le délai acquis.": "SPI = EV / PV. Above 1: ahead of schedule; below 1: behind. Returns to 1 at project end: also read the earned schedule.",
    "IPD en temps (ES / t)": "Time-based SPI (ES / t)",
    "Indicateurs par site à la période {t}": "Indicators by site at period {t}",
    "Indice de performance des coûts (IPC)": "Cost performance index (CPI)",
    "Indice de performance des délais (IPD)": "Schedule performance index (SPI)",
    "Le travail accompli a coûté exactement son budget (IPC = 1).": "The work performed cost exactly its budget (CPI = 1).",
    "Le travail accompli a coûté moins que son budget (IPC = {i}, VC = {vc}).": "The work performed cost less than its budget (CPI = {i}, CV = {vc}).",
    "Le travail accompli a coûté plus que son budget (IPC = {i}, VC = {vc}) : **dépassement de coûts**. À ce rythme, le coût final estimé (EAC = BAC / IPC) serait {eac} pour un budget de {bac}.": "The work performed cost more than its budget (CPI = {i}, CV = {vc}): **cost overrun**. At this rate, the estimate at completion (EAC = BAC / CPI) would be {eac} for a budget of {bac}.",
    "Montage + transport": "Assembly + transport",
    "Montage + transport + stockage (réparti, approx.)": "Assembly + transport + storage (spread, approx.)",
    "Montage et transport sont chiffrés activité par activité et voyage par voyage par le modèle. Les coûts de stockage ne sont connus qu'en total : ils sont répartis dans le temps au prorata d'un profil de stock reconstitué (hypothèse).": "The model costs assembly activity by activity and transport trip by trip. Storage costs are only known as totals: they are spread over time in proportion to a reconstructed inventory profile (assumption).",
    "Méthode et limites": "Method and limitations",
    "Négative : dépassement de budget.": "Negative: over budget.",
    "Négative : retard par rapport au plan de base (exprimé en dollars de travail).": "Negative: behind the baseline plan (expressed in dollars of work).",
    "Par défaut : la période où le retard en valeur (VA − VP) est le plus grand.": "Default: the period where the value lag (EV − PV) is largest.",
    "Projet": "Project",
    "Projet (tous les sites)": "Project (all sites)",
    "Période à laquelle le plan de base prévoyait d'avoir acquis la VA actuelle. Retard en périodes = date d'analyse − ES.": "Period by which the baseline plan expected to have earned the current EV. Delay in periods = status date − ES.",
    "Stock en usine": "Factory inventory",
    "Télécharger le tableau (CSV)": "Download table (CSV)",
    "Télécharger les courbes (CSV)": "Download curves (CSV)",
    "VA — travail acquis": "EV — earned value",
    "VP — plan de base": "PV — baseline plan",
    "Valeur acquise (VA)": "Earned value (EV)",
    "Valeur planifiée (VP)": "Planned value (PV)",
    "Variance de coût (VC = VA − CR)": "Cost variance (CV = EV − AC)",
    "Variance de délai (VD = VA − VP)": "Schedule variance (SV = EV − PV)",
    "Variante temporelle de l'IPD (earned schedule) : ne revient pas artificiellement à 1 en fin de projet.": "Time-based variant of the SPI (earned schedule): does not artificially return to 1 at project end.",
    "date d'analyse": "status date",
    "À la période {t}, l'avancement est conforme au plan de base (IPD = 1).": "At period {t}, progress matches the baseline plan (SPI = 1).",
    "À la période {t}, le projet a réalisé {p} % du travail prévu par le plan de base (IPD = {i}) : il est **en retard**. Le travail acquis correspond à ce que le plan de base prévoyait d'avoir fait à la période {es} (retard ≈ {r} périodes).": "At period {t}, the project has completed {p}% of the work planned by the baseline (SPI = {i}): it is **behind schedule**. The earned work matches what the baseline expected by period {es} (delay ≈ {r} periods).",
    "À la période {t}, le projet est **en avance** sur le plan de base (IPD = {i}).": "At period {t}, the project is **ahead** of the baseline plan (SPI = {i}).",
    "Valeur acquise (EVM)": "Earned value (EVM)",
    "VP": "PV",
    "VA": "EV",
    "CR": "AC",
    "VC": "CV",
    "VD": "SV",
    "IPC = VA / CR": "CPI = EV / AC",
    "IPD = VA / VP": "SPI = EV / PV",
    "EAC = BAC / IPC": "EAC = BAC / CPI",
    "coût final prévu si l'efficacité des coûts observée se maintient.": "forecast final cost if the observed cost efficiency continues.",
    "Activités de montage terminées (%)": "Assembly activities completed (%)",
    "Aucune contrainte violée (ressources, stocks, précédences, horizon).": "No violated constraint (resources, inventories, precedences, horizon).",
    "Cette courbe sert de valeur planifiée (VP) pour l'analyse de la valeur acquise des scénarios (Tables de résultats › Gantt › 💰 Valeur acquise). Le stockage, connu seulement en total, est réparti selon un stock reconstitué (hypothèse).": "This curve is the planned value (PV) used in the earned value analysis of scenarios (Result tables › Gantt › 💰 Earned value). Storage, only known as a total, is spread over a reconstructed inventory (assumption).",
    "Cette exécution ne contient pas de plan de base.": "This run contains no baseline plan.",
    "Compare les plans de base de plusieurs exécutions (ex. min durée vs min coût, instance d'origine vs variante de design, modes libres ou imposés).": "Compares the baseline plans of several runs (e.g. min duration vs min cost, original instance vs design variant, free or imposed modes).",
    "Comparer des plans de base": "Compare baseline plans",
    "Courbe en S": "S-curve",
    "Courbe en S du budget du plan de base (montage + transport + stockage)": "Baseline budget S-curve (assembly + transport + storage)",
    "Coût": "Cost",
    "Coût cumulé prévu (VP)": "Planned cumulative cost (PV)",
    "Coût de montage": "Assembly cost",
    "Coût de transport": "Transport cost",
    "Disponible (stock initial + livraisons)": "Available (initial stock + deliveries)",
    "Durée moyenne d'un trajet": "Average trip duration",
    "Début du montage": "Assembly start",
    "Décomposition du coût du plan de base (graine {g})": "Baseline cost breakdown (seed {g})",
    "Fenêtre de montage par site et échéance": "Assembly window by site and deadline",
    "Feuilles : synthèse par graine, coûts par poste, sites, production, transport, montage.": "Sheets: summary by seed, costs by item, sites, production, transport, assembly.",
    "Fin de la production en usine : période {f}.": "Factory production ends at period {f}.",
    "Instance {i} · objectif {o} · population {p}, {g} générations": "Instance {i} · objective {o} · population {p}, {g} generations",
    "Lots": "Lots",
    "Makespan : fin du dernier chantier.": "Makespan: completion of the last site.",
    "Marge (échéance − fin)": "Slack (deadline − finish)",
    "Modules livrés": "Modules delivered",
    "Modules livrés cumulés par site": "Cumulative modules delivered by site",
    "Modules transportés": "Modules transported",
    "Montage (début → fin)": "Assembly (start → finish)",
    "Moyenne sur {n} graines : T = {t} ± {it} · C = {c} ± {ic} (IC 95 %, loi de Student). L'écart entre graines mesure la variabilité du GA, pas une incertitude des données.": "Mean over {n} seeds: T = {t} ± {it} · C = {c} ± {ic} (95 % CI, Student's t). The spread between seeds measures GA variability, not data uncertainty.",
    "Ordonnancement (Gantt)": "Schedule (Gantt)",
    "Plan de base par graine (réplications du GA)": "Baseline plan by seed (GA replications)",
    "Plans de base dans l'espace durée–coût": "Baseline plans in the duration–cost space",
    "Poste": "Item",
    "Production en usine par module": "Factory production by module",
    "Périodes actives": "Active periods",
    "Quantité": "Quantity",
    "Ressources": "Resources",
    "Ressources non renouvelables (matières)": "Non-renewable resources (materials)",
    "Ressources renouvelables (usine et sites), les plus sollicitées d'abord": "Renewable resources (factory and sites), most used first",
    "Résultats du plan de base": "Baseline plan results",
    "Tout ce que le modèle produit sans perturbation : le plan optimisé sur les données nominales, qui sert de référence aux scénarios.": "Everything the model produces without disruption: the plan optimised on nominal data, which is the reference for scenarios.",
    "Transport par type de véhicule": "Transport by vehicle type",
    "Type de véhicule": "Vehicle type",
    "Télécharger les résultats du plan de base (Excel)": "Download baseline plan results (Excel)",
    "Usine et transport": "Factory and transport",
    "Utilisation moyenne quand active (%)": "Average use when active (%)",
    "Véhicules utilisés": "Vehicles used",
    "{n} site(s) sur {s} finissent après leur échéance ; marge négative = retard pénalisé.": "{n} of {s} site(s) finish after their deadline; negative slack = penalised delay.",
    "Résultats sans perturbation": "Results without disruption",
    "1. Remplir la feuille « scenarios » : une ligne par perturbation. Les lignes d'exemple (EX…) peuvent être modifiées ou supprimées.": "1. Fill in the “scenarios” sheet: one row per disruption. The example rows (EX…) can be edited or deleted.",
    "1. Téléchargez le modèle ; 2. remplissez la feuille « scenarios » (une ligne par perturbation) ; 3. déposez le fichier ci-dessous et importez-le.": "1. Download the template; 2. fill in the “scenarios” sheet (one row per disruption); 3. drop the file below and import it.",
    "2. Garder les en-têtes de la ligne 1 (codes en anglais ; les libellés français sont aussi acceptés).": "2. Keep the headers in row 1 (English codes; French labels are also accepted).",
    "3. Dans l'outil : BUILD › Scénarios de perturbation › Importer depuis Excel, puis choisir Remplacer ou Ajouter au tableau.": "3. In the tool: BUILD › Disruption scenarios › Import from Excel, then choose Replace or Add to the table.",
    "Choisir un code dans la liste (feuille « Perturbations »).": "Choose a code from the list (“Perturbations” sheet).",
    "Cibles": "Targets",
    "Cibles proposées pour le modèle : {m}.": "Targets listed for model: {m}.",
    "Classeur avec la feuille « scenarios » à remplir (listes déroulantes, exemples), un mode d'emploi, la liste des perturbations et les cibles du modèle ouvert.": "Workbook with the “scenarios” sheet to fill in (drop-down lists, examples), instructions, the list of disruptions and the targets of the open model.",
    "Colonne": "Column",
    "Colonne obligatoire absente : « {c} ».": "Required column missing: “{c}”.",
    "Colonnes ignorées : {c}.": "Ignored columns: {c}.",
    "Corrigez les erreurs dans le fichier puis déposez-le à nouveau.": "Fix the errors in the file, then drop it again.",
    "Crée scenarios/<nom du fichier>.xlsx pour le retrouver au lancement.": "Creates scenarios/<file name>.xlsx so it can be selected at launch.",
    "Enregistrer aussi dans la bibliothèque": "Also save to the library",
    "Fichier de scénarios (.xlsx)": "Scenario file (.xlsx)",
    "Fichier illisible : {e}": "Unreadable file: {e}",
    "Importer des scénarios de perturbation": "Import disruption scenarios",
    "Importer des scénarios depuis Excel (modèle à télécharger)": "Import scenarios from Excel (downloadable template)",
    "Ligne {l} : ampleur vide.": "Row {l}: empty magnitude.",
    "Ligne {l} : cible inconnue dans le modèle ouvert : {b}.": "Row {l}: target unknown in the open model: {b}.",
    "Ligne {l} : la fin de fenêtre ({t}) précède le début ({f}).": "Row {l}: window end ({t}) is before start ({f}).",
    "Ligne {l} : nom de scénario manquant.": "Row {l}: missing scenario name.",
    "Ligne {l} : perturbation inconnue « {p} ».": "Row {l}: unknown disruption “{p}”.",
    "Ligne {l} : probabilité vide pour delivery_random_delay (0,5 par défaut).": "Row {l}: empty probability for delivery_random_delay (default 0.5).",
    "Ligne {l} : site inconnu : {b}.": "Row {l}: unknown site: {b}.",
    "Ligne {l} : « {c} » n'est pas un nombre ({v}).": "Row {l}: “{c}” is not a number ({v}).",
    "Mode d'emploi": "Instructions",
    "Mode d'import": "Import mode",
    "Perturbation inconnue": "Unknown disruption",
    "Probabilité entre 0 et 1.": "Probability between 0 and 1.",
    "Période entière ≥ 1.": "Whole period ≥ 1.",
    "Remplacer le tableau": "Replace the table",
    "Télécharger le modèle Excel": "Download the Excel template",
    "modele_scenarios": "scenario_template",
    "{n} scénarios, {l} lignes lues dans « {f} ».": "{n} scenarios, {l} rows read from “{f}”.",
    "… et {n} autres erreurs.": "… and {n} more errors.",
    "Enregistré sous scenarios/{f}.": "Saved as scenarios/{f}.",
    "{l} lignes importées ({n} scénarios).": "{l} rows imported ({n} scenarios).",
    "Nom du scénario. Plusieurs lignes au même nom se cumulent (ex. retard + stock tampon) et forment un seul scénario.": "Scenario name. Several rows with the same name add up (e.g. delay + buffer stock) and form a single scenario.",
    "Code de la perturbation (liste déroulante ; voir la feuille « Perturbations »).": "Disruption code (drop-down list; see the “Perturbations” sheet).",
    "Ce qui est touché : matière, ressource d'usine ou de montage, véhicule ou site selon la perturbation (feuille « Cibles »). Plusieurs cibles séparées par « ; ». Vide = toutes.": "What is affected: material, factory or assembly resource, vehicle or site depending on the disruption (“Targets” sheet). Several targets separated by “;”. Empty = all.",
    "Seulement pour site_crew_loss : site(s) touché(s), séparés par « ; ».": "Only for site_crew_loss: affected site(s), separated by “;”.",
    "Première période de la fenêtre de perturbation (entier ≥ 1). Vide = 1.": "First period of the disruption window (integer ≥ 1). Empty = 1.",
    "Dernière période de la fenêtre (entier). Vide = jusqu'à l'horizon.": "Last period of the window (integer). Empty = until the horizon.",
    "Intensité : périodes de retard, fraction perdue (0,5 = 50 %), unités de stock tampon… selon la perturbation (feuille « Perturbations »).": "Intensity: periods of delay, fraction lost (0.5 = 50 %), buffer stock units… depending on the disruption (“Perturbations” sheet).",
    "Seulement pour delivery_random_delay : probabilité qu'une livraison soit retardée (0 à 1).": "Only for delivery_random_delay: probability that a delivery is delayed (0 to 1).",
    "Prob.": "Prob.",
    # --- bibliothèque de modèles ---
    'Données valides': 'Valid data',
    '{n} erreur(s) dans les données': '{n} data error(s)',
    'Modèles': 'Models',
    "Chaque instance de données est un modèle : ouvrez-en un pour le modifier (BUILD), le calculer (EXPLORE) et analyser ses résultats (ANALYZE). Sélectionnez un ou plusieurs modèles, puis utilisez la barre d'actions.": 'Each data instance is a model: open one to edit it (BUILD), compute it (EXPLORE) and analyse its results (ANALYZE). Select one or more models, then use the action bar.',
    'Rechercher par nom': 'Search by name',
    'Tri': 'Sort',
    'Vue': 'View',
    'Seulement les modèles sélectionnés': 'Selected models only',
    'Aucun modèle ne correspond à la recherche.': 'No model matches the search.',
    "Icône d'état : ✅ données valides · ⚠️ avertissements · ⛔ erreurs (détail avec « Valider les données »).": 'Status icon: ✅ valid data · ⚠️ warnings · ⛔ errors (details with "Validate data").',
    'Sélection : {s}': 'Selection: {s}',
    'un modèle « {n} » existe déjà': 'a model "{n}" already exists',
    'File des exécutions': 'Run status queue',
    'Aucune exécution récente.': 'No recent runs.',
    'Ouvrir la sélection': 'Open selection',
    'Sélectionnez un seul modèle.': 'Select a single model.',
    'Description': 'Description',
    'À partir de': 'Based on',
    'Tables vides (garder seulement la structure des feuilles)': 'Empty tables (keep only the sheet structure)',
    'Créer le modèle': 'Create model',
    'Renommer': 'Rename',
    'Nouveau nom': 'New name',
    'Appliquer': 'Apply',
    'Les fichiers Excel et leurs données liées (coordonnées, maquettes BIM, tracés routiers) seront supprimés définitivement. Les exécutions déjà calculées sont conservées.': 'The Excel files and their linked data (coordinates, BIM models, road routes) will be permanently deleted. Runs already computed are kept.',
    'Je confirme la suppression': 'I confirm the deletion',
    'Supprimer définitivement': 'Delete permanently',
    "Fichier Excel d'instance (.xlsx) ou archive exportée par cet outil (.zip, avec coordonnées, maquettes BIM et tracés).": 'Instance Excel file (.xlsx) or archive exported by this tool (.zip, with coordinates, BIM models and routes).',
    'Valider les données': 'Validate data',
    "aucun fichier .xlsx à la racine de l'archive": 'no .xlsx file at the root of the archive',
    '{k} exécution(s) · dernière : {s}': '{k} run(s) · last: {s}',
    'Aucune exécution': 'No runs',
    'Modèle GA-SSGS · {s} sites · {a} activités · {m} modules': 'GA-SSGS model · {s} sites · {a} activities · {m} modules',
    'Nouveau': 'New',
    'Archive .zip : modèle, coordonnées, maquettes BIM et tracés routiers (réimportable).': '.zip archive: model, coordinates, BIM models and road routes (re-importable).',
    'Cartes': 'Cards',
    'Liste': 'List',
    'NOM': 'NAME',
    'CHEMIN': 'PATH',
    'DERNIÈRE MODIFICATION': 'LAST MODIFIED',
    'SITES': 'SITES',
    'EXÉCUTIONS': 'RUNS',
    'OUVERT': 'OPEN',
    'Nouveau modèle': 'New model',
    'Nom invalide.': 'Invalid name.',
    'Renommer « {n} »': 'Rename "{n}"',
    'Télécharger le fichier Excel du modèle.': "Download the model's Excel file.",
    'Télécharger les fichiers Excel des modèles sélectionnés (.zip).': 'Download the Excel files of the selected models (.zip).',
    'Supprimer {k} modèle(s) ?': 'Delete {k} model(s)?',
    'Importer un modèle': 'Import a model',
    'Une archive réimportable par modèle sélectionné.': 'One re-importable archive per selected model.',
    'aucune': 'none',
    'Ouvrir': 'Open',
    'Ce nom existe déjà.': 'This name already exists.',
    'Import impossible : {e}': 'Import failed: {e}',
    'Aucun problème détecté dans les {n} feuilles.': 'No problem found in the {n} sheets.',
    '… et {n} autre(s).': '… and {n} more.',
    'Chemin': 'Path',
    'Dernière mise à jour': 'Last updated',
    'Sélectionné': 'Selected',
    'Sélectionner': 'Select',
    'Validation des données de « {n} »': 'Data validation of "{n}"',
    'coordonnées': 'coordinates',
    'tracés OSRM': 'OSRM routes',
    'Bibliothèque de modèles': 'Model library',
    'MODÈLES': 'MODELS',
    'MODÈLE OUVERT': 'OPEN MODEL',
    'Modèles récents': 'Recent models',
    'Nom (A → Z)': 'Name (A → Z)',
    'Plus anciens': 'Oldest first',
    # --- carte : routes et flux ---
    "Par défaut, chaque liaison suit le plus court chemin sur un réseau autoroutier simplifié du Québec (A-10, A-15, A-20, A-30, A-35, A-40, A-50, A-55, A-73), sans Internet : c'est une approximation. Le bouton calcule les tracés routiers exacts avec OSRM (données OpenStreetMap, Internet requis) et les garde dans donnees/routes/ ; ils sont recalculés si vous déplacez un nœud.": 'By default, each link follows the shortest path on a simplified Québec highway network (A-10, A-15, A-20, A-30, A-35, A-40, A-50, A-55, A-73), with no Internet: this is an approximation. The button computes the exact road routes with OSRM (OpenStreetMap data, Internet needed) and keeps them in donnees/routes/; they are recomputed if you move a node.',
    'Calculer les tracés routiers exacts (OSRM)': 'Compute exact road routes (OSRM)',
    'Pas': 'Step',
    "Chaque chantier est un bâtiment qui monte avec l'avancement du montage (part des activités terminées à la période affichée) ; l'enveloppe grise représente le bâtiment terminé. Les flux suivent les routes : épaisseur = quantités livrées jusqu'à la période, flèches = sens (orange : matières vers l'usine ; bleu : modules vers les chantiers), points animés = flux en cours (camions chargés, livraisons à venir). Survoler une route pour le détail. Clic droit + glisser (ou Ctrl + glisser) pour tourner la vue. Fond de carte © OpenStreetMap, © CARTO.": 'Each construction site is a building that rises with assembly progress (share of activities finished at the displayed period); the grey envelope is the finished building. Flows follow the roads: width = quantities delivered up to the period, arrows = direction (orange: materials to the factory; blue: modules to the sites), moving dots = flows in progress (loaded trucks, upcoming deliveries). Hover a road for details. Right-drag (or Ctrl + drag) to rotate the view. Basemap © OpenStreetMap, © CARTO.',
    "Les liens suivent les routes. Épaisseur : quantité livrée (fournisseurs → usine : part du calendrier d'approvisionnement de l'instance ; usine → sites : modules livrés par le plan, ou modules requis en mode réseau seul). Petits points : flux en cours. Survoler les points au milieu des liens pour le détail. Fond de carte © OpenStreetMap, © CARTO (nécessite une connexion Internet).": 'Links follow the roads. Width: quantity delivered (suppliers → factory: share of the instance supply schedule; factory → sites: modules delivered by the plan, or required modules in network-only mode). Small dots: flows in progress. Hover the dots in the middle of the links for details. Basemap © OpenStreetMap, © CARTO (Internet needed).',
    "Pour les fournisseurs, « En route » = quantités livrées dans les prochaines périodes (calendrier de l'instance) ; pour les chantiers, modules dans les camions chargés.": 'For suppliers, "On the road" = quantities delivered in the next periods (instance schedule); for sites, modules in loaded trucks.',
    'Tracés routiers ({a}/{b} exacts, OSRM)': 'Road routes ({a}/{b} exact, OSRM)',
    'Revenir au réseau simplifié': 'Back to the simplified network',
    'Fait avancer la période automatiquement pour animer les flux.': 'Advances the period automatically to animate the flows.',
    'Nombre de périodes par image pendant la lecture.': 'Number of periods per frame during playback.',
    'Route : {d:.0f} km · ~{h:.1f} h': 'Road: {d:.0f} km · ~{h:.1f} h',
    'Liaison': 'Link',
    'Flux': 'Flow',
    'Distance (km)': 'Distance (km)',
    'Durée route (h)': 'Road time (h)',
    'Axes': 'Highways',
    'Tracé': 'Route source',
    'Livré à t': 'Delivered at t',
    'En route à t': 'On the road at t',
    'Liaisons : routes et flux': 'Links: routes and flows',
    '{n} tracé(s) non calculé(s) (connexion Internet ?) : {e}': '{n} route(s) not computed (Internet connection?): {e}',
    '{n} tracé(s) calculé(s).': '{n} route(s) computed.',
    'Pause': 'Pause',
    'Lecture': 'Play',
    'matières → usine': 'materials → factory',
    'modules → chantier': 'modules → site',
    'usine': 'factory',
    'modules': 'modules',
    '{q:,.0f} / {qt:,.0f} {u} livrés': '{q:,.0f} / {qt:,.0f} {u} delivered',
    'tracé : {s}': 'route: {s}',
    'temps de trajet (modèle) : {x} périodes': 'travel time (model): {x} periods',
    'en route : {x:,.0f} {u}': 'on the road: {x:,.0f} {u}',
    'réseau simplifié': 'simplified network',
    'direct': 'direct line',
    # --- module BIM (IFC) ---
    "Génère, pour chaque site sans maquette, un ensemble modulaire IFC4 à partir de la feuille req_modules : trois ailes de hauteurs différentes (murs-rideaux à meneaux et auvent d'entrée ; fenêtres en bandeau ; fenêtres percées avec lames et balcons), toits en croupe avec débord. Panneaux de plancher → dalles, panneaux de mur → façades, modules volumétriques à l'intérieur. Un Pset « GA_SSGS » (Activite, Module, Origine) fait le lien avec le modèle.": 'Generates, for each site without a model, an IFC4 modular complex from the req_modules sheet: three wings of different heights (curtain walls with mullions and an entrance canopy; ribbon windows; punched windows with louvres and balconies), hip roofs with overhangs. Floor panels → slabs, wall panels → façades, volumetric modules inside. A "GA_SSGS" Pset (Activite, Module, Origine) links it to the model.',
    'Éléments montés dans leurs couleurs réelles': 'Assembled elements in their real colours',
    'monté (couleurs de la maquette)': 'assembled (model colours)',
    'Éléments-modules (Pset Module)': 'Module elements (Module Pset)',
    'Compare les éléments de la maquette aux modules requis par le modèle pour chaque activité : un écart signale une maquette et une instance qui ne décrivent pas le même ouvrage. Les fenêtres, portes, toiture et fondations ajoutées comptent dans « Éléments IFC », pas dans « Éléments-modules ».': 'Compares the model\'s elements with the modules the optimisation model requires for each activity: a gap means the BIM model and the instance do not describe the same building. Added windows, doors, roof and foundations count in "IFC elements", not in "Module elements".',
    "Génère, pour chaque site sans maquette, un bâtiment modulaire IFC4 à partir de la feuille req_modules : panneaux de plancher → dalles, panneaux de mur → façades percées de fenêtres (porte au rez-de-chaussée), modules volumétriques à l'intérieur, plus fondations, toiture à deux pans et pignons. Un Pset « GA_SSGS » (Activite, Module, Origine) fait le lien avec le modèle.": 'Generates, for each site without a model, an IFC4 modular building from the req_modules sheet: floor panels → slabs, wall panels → façades with windows (entrance door on the ground floor), volumetric modules inside, plus foundations, a gable roof and gable walls. A "GA_SSGS" Pset (Activite, Module, Origine) links it to the model.',
    "Une maquette IFC (IFC2x3, IFC4 ou IFC4x3) par site. Les fichiers sont rangés dans donnees/bim/{d}/ ; l'instance Excel n'est pas modifiée.": 'One IFC model (IFC2x3, IFC4 or IFC4x3) per site. Files are stored in donnees/bim/{d}/; the Excel instance is not modified.',
    'Lien éléments IFC ↔ activités du modèle': 'Link between IFC elements and model activities',
    "Chaque élément est rattaché à une activité d'assemblage du site. Ordre de priorité : cette table (si enregistrée) > propriété « Activite » / « Activity » d'un Pset de l'IFC > répartition automatique (éléments triés par étage, répartis sur les activités au prorata des modules requis).": 'Each element is attached to one assembly activity of the site. Priority: this table (if saved) > an "Activite" / "Activity" property in an IFC Pset > automatic split (elements sorted by storey, spread over the activities in proportion to the required modules).',
    'Site': 'Site',
    'Enregistrer le lien': 'Save the link',
    'Maquette BIM (IFC)': 'BIM model (IFC)',
    'Maquettes BIM (IFC)': 'BIM models (IFC)',
    "Exécution (pour l'avancement)": 'Run (for progress)',
    'Couleurs': 'Colours',
    'Activité : {a}': 'Activity: {a}',
    'Clic gauche + glisser : tourner · molette : zoom · clic droit + glisser : déplacer · cliquer un élément pour sa fiche. Géométrie calculée dans le navigateur (web-ifc).': 'Left-drag: rotate · wheel: zoom · right-drag: pan · click an element for its details. Geometry is computed in the browser (web-ifc).',
    'Chargement de la maquette…': 'Loading the model…',
    "L'instance ne contient aucun site.": 'The instance has no site.',
    'Fichier .ifc': '.ifc file',
    "Génère, pour chaque site sans maquette, un bâtiment schématique IFC4 : un élément par unité de module requise (feuille req_modules), empilé dans l'ordre des activités, avec un Pset « GA_SSGS » (Activite, Module) qui fait le lien avec le modèle.": 'Generates, for each site without a model, a schematic IFC4 building: one element per required module unit (req_modules sheet), stacked in activity order, with a "GA_SSGS" Pset (Activite, Module) that links it to the model.',
    'Remplacer aussi les maquettes existantes': 'Also replace existing models',
    "Générer les maquettes d'exemple": 'Generate sample models',
    'Lien enregistré.': 'Link saved.',
    'Revenir au lien automatique': 'Back to automatic link',
    "Aucune maquette IFC pour l'instance {i}. Importez-en une ou générez les maquettes d'exemple dans BUILD › « Maquettes BIM (IFC) ».": 'No IFC model for instance {i}. Import one or generate the sample models in BUILD › "BIM models (IFC)".',
    'Éléments montés': 'Elements assembled',
    'Avancement': 'Progress',
    'Fin du montage du site': 'Site assembly finish',
    'Quantités par étage et par type': 'Quantities by storey and type',
    'Éléments': 'Elements',
    'Quantités par activité': 'Quantities by activity',
    'Schéma {s} · projet « {p} » · {n} étages · {e} éléments': 'Schema {s} · project "{p}" · {n} storeys · {e} elements',
    'Exporter (CSV)': 'Export (CSV)',
    'Compare les éléments de la maquette aux modules requis par le modèle pour chaque activité : un écart signale une maquette et une instance qui ne décrivent pas le même ouvrage.': "Compares the model's elements with the modules the optimisation model requires for each activity: a gap means the BIM model and the instance do not describe the same building.",
    'Associer au site {s}': 'Attach to site {s}',
    '{n} maquette(s) générée(s).': '{n} model(s) generated.',
    'Retirer la maquette de': 'Remove the model of',
    'Retirer': 'Remove',
    'monté': 'assembled',
    'en cours': 'in progress',
    'à venir': 'not started',
    'Module : {m}': 'Module: {m}',
    'Montage : t = {s:.0f} → {f:.0f}': 'Assembly: t = {s:.0f} → {f:.0f}',
    'Aucun élément de cette maquette ne porte de propriété « Activite » : le lien avec les activités est une répartition automatique, à vérifier dans BUILD › « Maquettes BIM (IFC) ».': 'No element of this model carries an "Activite" property: the link to activities is an automatic split, to check in BUILD › "BIM models (IFC)".',
    'Total': 'Total',
    'État à t = {t}': 'Status at t = {t}',
    'Activité': 'Activity',
    'Importer une maquette IFC': 'Import an IFC model',
    "Ce fichier n'est pas un IFC au format STEP (.ifc).": 'This file is not an IFC STEP file (.ifc).',
    'Maquette enregistrée pour {s}.': 'Model saved for {s}.',
    "Maquettes d'exemple": 'Sample models',
    'Source': 'Source',
    '(aucune : maquette seule)': '(none: model only)',
    'Étage': 'Storey',
    'première activité ({a})': 'first activity ({a})',
    'dernière activité ({a})': 'last activity ({a})',
    'Maquette numérique IFC de chaque site et lien de ses éléments avec les activités du modèle (pour la visualisation ; ignorée par le modèle).': "IFC digital model of each site and link of its elements with the model's activities (for visualisation; ignored by the optimisation model).",
    'Fichier': 'File',
    'Schéma': 'Schema',
    'Étages': 'Storeys',
    'Liés par Pset': 'Linked by Pset',
    'Taille (ko)': 'Size (KB)',
    'Avancement du montage': 'Assembly progress',
    'Par module': 'By module',
    'Par activité': 'By activity',
    "Couleurs d'origine (IFC)": 'Original IFC colours',
    'GlobalId': 'GlobalId',
    'Nom': 'Name',
    'ObjectType': 'ObjectType',
    'Module (Pset)': 'Module (Pset)',
    'Activité (Pset)': 'Activity (Pset)',
    'Volume (m³)': 'Volume (m³)',
    'Psets': 'Psets',
    'Activité (lien)': 'Activity (link)',
    'Éléments IFC': 'IFC elements',
    'Modules requis (modèle)': 'Required modules (model)',
}

AIDE_FR = """
**Organisation : trois sections, comme dans un modélisateur de chaîne logistique**

**MODÈLES (page d'accueil)** : bibliothèque des instances, chacune étant un modèle (vue cartes ou liste, recherche,
tri, état des données) ; actions Nouveau, Renommer, Dupliquer, Télécharger, Supprimer, Importer, Exporter,
Valider les données ; « Ouvrir » charge le modèle dans les trois sections ; file des exécutions à droite.

**BUILD (construire le modèle)**

* **Tables d'entrée** : la liste à gauche regroupe les feuilles de l'instance par domaine (sites et échéances,
  fournisseurs et matières, usine, transport, montage) avec leur nombre de lignes ; un filtre permet de
  retrouver une table. À droite, l'éditeur de la table choisie et ses boutons : ajouter une ligne, dupliquer
  ou supprimer les lignes sélectionnées, importer (CSV ou Excel), exporter (CSV), valider (cellules vides,
  doublons, valeurs négatives, sites, modules ou véhicules inconnus). Enregistrer ensuite l'instance sous un
  nouveau nom : l'original n'est jamais écrasé.
* **Réseau (coordonnées)** : latitude et longitude de chaque nœud (usine, fournisseurs, sites), avec aperçu
  sur carte et **géocodage** automatique à partir du nom des villes (OpenStreetMap, connexion Internet).
* **Maquettes BIM (IFC)** : une maquette IFC par site (import d'un fichier .ifc ou maquettes d'exemple
  générées depuis l'instance) et table de lien entre les éléments IFC et les activités d'assemblage.
* **Changements de design** : disponibilité de chaque module (quantité maximale, durée de production
  estimée), règles de substitution (ex. Bedroom_std → Bedroom_fam, volumétrique → panneaux) par site et
  activité, impact sur les quantités et les matières, puis création d'une **variante** du fichier d'entrée.
* **Scénarios de perturbation** : retard ou défaillance fournisseur, perte de capacité, véhicule
  indisponible, trajets plus longs… et séries de sensibilité en une fois.

**EXPLORE (lancer les calculs)**

* **Lancer le modèle** (Launch Pad, aussi accessible par le bouton ▶ de la barre du haut) : modèle et ses
  options, plan de base réutilisable, horizon, scénarios à cocher ; objectif (durée, coût, ou
  l'un sous contrainte de l'autre), effort de calcul, graines, modes de montage, replanification.
* **Suivi des exécutions** : avancement du calcul en cours et liste de toutes les exécutions.

**ANALYZE (analyser les résultats)**

* **Tables de résultats** : indicateurs, comparaison des scénarios, valeur de la replanification, Gantt,
  dates de fin par site, tables complètes et export Excel, comparaison entre exécutions.
* **Carte du réseau** : vue 3D avec icônes (chantiers qui montent avec l'avancement, camions en route) ou
  vue 2D, avec curseur de période.
* **Tableau de bord** : indicateurs et analyses du mémoire de Yassine, avec comparaison de deux plans.
* **Comparaison et résilience** : pertes sans et avec replanification, récupération, courbe de résilience,
  sites exposés et comparaison d'exécutions (ex. modèle et variante de design), avec conclusions générées.
* **Maquette BIM (IFC)** : visionneuse 3D de la maquette de chaque site (calculée dans le navigateur),
  colorée selon l'avancement du montage d'un plan calculé à la période choisie, par module ou par activité ;
  quantités par étage, par type et par activité, comparées aux modules requis par le modèle.

**Glossaire du modèle**

* *Construction hors site / modulaire* : préfabrication en usine de **modules volumétriques** (ex. salle de
  bain, chambre) ou de **panneaux** (murs, planchers), transportés puis assemblés sur chantier.
* *Planification intégrée multi-phases* : production en usine, transport et assemblage sur site sont
  ordonnancés ensemble, pour plusieurs projets (sites) qui partagent l'usine et la flotte.
* *RCPSP multimode (MRCPSP)* : ordonnancement de projet sous contraintes de ressources où chaque activité de
  montage a plusieurs **modes d'exécution** (MO1 rapide, MO2 standard, MO3 économique) de durée, coût et
  consommation de ressources différents.
* *Ressource renouvelable* : capacité disponible à chaque période et restituée après usage (main-d'œuvre,
  machines, opérateurs, équipements de levage). *Ressource non renouvelable* : stock consommé définitivement
  (acier, béton), alimenté par le **calendrier d'approvisionnement**.
* *Précédence fin-début* : une activité ne peut commencer qu'après la fin de ses prédécesseurs.
* *Makespan (T)* : date de fin du dernier chantier. *Coût total (C)* : stock usine + transport + stock sur
  site + assemblage + **pénalités de retard** (retard sur l'échéance contractuelle × coût unitaire).
* *Juste-à-temps (JIT), back-scheduling* : le décodeur charge chaque module le plus tard possible pour
  qu'il arrive au moment du besoin, ce qui réduit le stock sur site.
* *Stock tampon (de sécurité)* : surplus de matière ou de modules qui protège contre un retard
  d'approvisionnement.
* *Méthode ε-contrainte* : on optimise un objectif en bornant l'autre (C ≤ ε ou T ≤ ε).
* *GA-SSGS* : algorithme génétique dont chaque **chromosome** est un vecteur de priorités (activités, modes,
  véhicules), transformé en calendrier réalisable par le **décodeur SSGS** (schéma de génération en série :
  assemblage, puis production au plus tôt, puis transport JIT). Opérateurs : sélection par **tournoi**,
  croisement **BLX-α**, **mutation** gaussienne, **élitisme** (meilleurs individus conservés), recherche
  locale. *Population* : nombre de chromosomes par **génération** ; *stagnation* : générations sans
  amélioration avant l'arrêt ; *graine* : réplication indépendante du GA stochastique.
* *Absorption / adaptation / récupération* : capacités de résilience mesurées par la perte sans
  réordonnancement, la perte après réordonnancement et la part de la perte regagnée.
* *Valeur acquise (EVM)* — Gantt › onglet « 💰 Valeur acquise » : à une **date d'analyse** t, la *valeur
  planifiée* (**VP**) est le budget du travail que le plan de base prévoyait d'avoir fait ; la *valeur acquise*
  (**VA**) est le budget du travail réellement accompli dans le scénario (ex. 50 % d'un lot de 10 000 $ =
  5 000 $) ; le *coût réel* (**CR**) est le coût engagé à t. *Variance de coût* **VC = VA − CR** (négative =
  dépassement) ; *variance de délai* **VD = VA − VP** (négative = retard) ; *indice de performance des coûts*
  **IPC = VA / CR** et *des délais* **IPD = VA / VP** (> 1 favorable, < 1 défavorable) ; *budget à
  l'achèvement* **BAC** ; *estimation à l'achèvement* **EAC = BAC / IPC** ; *délai acquis* **ES** (date où le
  plan de base atteignait la VA actuelle). Ici, les lots chiffrés sont les activités de montage et les voyages
  de transport ; les coûts de stockage ne sont connus qu'en total (répartition approchée en option).

**Les trois plans comparés pour chaque scénario**

* *Plan de base* : optimisé sur les données nominales.
* *Sans replanification (absorption)* : le même plan (mêmes priorités) décodé sur les données perturbées.
* *Avec replanification (adaptation)* : nouvelle optimisation GA sur les données perturbées ; si le GA trouve
  pire que le plan existant, le plan existant est conservé.

**Limites à garder en tête** : information parfaite par défaut (le réordonnancement connaît la perturbation dès t = 1, sauf date de détection t) ;
coût des stocks tampons de matière non compté ; ressources de montage sans calendrier ; le GA est heuristique
(répéter avec plusieurs graines avant de conclure).

**Langue** : le sélecteur en haut de la barre latérale passe l'interface en anglais. Les données, les noms de
feuilles et les fichiers de résultats restent identiques dans les deux langues.
"""

AIDE_EN = """
**Layout: three sections, as in a supply chain modelling tool**

**MODELS (home page)**: library of instances, each one a model (cards or list view, search, sort, data
status); New, Rename, Duplicate, Download, Delete, Import, Export, Validate data actions; "Open" loads the model
into the three sections; run status queue on the right.

**BUILD (build the model)**

* **Input tables**: the list on the left groups the instance sheets by domain (sites and deadlines,
  suppliers and materials, factory, transport, assembly) with their row counts; a filter helps find a
  table. On the right, the editor of the selected table and its buttons: add a row, duplicate or delete the
  selected rows, import (CSV or Excel), export (CSV), validate (empty cells, duplicates, negative values,
  unknown sites, modules or vehicles). Then save the instance under a new name: the original is never
  overwritten.
* **Network (coordinates)**: latitude and longitude of each node (factory, suppliers, sites), with a map
  preview and automatic **geocoding** from the city names (OpenStreetMap, Internet connection).
* **BIM models (IFC)**: one IFC model per site (import an .ifc file or generate sample models from the
  instance) and a table linking the IFC elements to the assembly activities.
* **Design changes**: availability of each module (maximum quantity, estimated production time),
  substitution rules (e.g. Bedroom_std → Bedroom_fam, volumetric → panels) by site and activity, impact on
  quantities and materials, then creation of a **variant** of the input file.
* **Disruption scenarios**: supplier delay or failure, capacity loss, unavailable vehicle, longer trips…
  and sensitivity series in one go.

**EXPLORE (run the computations)**

* **Run the model** (Launch Pad, also reachable with the ▶ button in the top bar): model and its options,
  reusable base plan, horizon, scenario checklist; objective (duration, cost, or one
  constrained by the other), computing effort, seeds, assembly modes, replanning.
* **Run monitor**: progress of the current run and list of all runs.

**ANALYZE (analyse the results)**

* **Output tables**: indicators, scenario comparison, value of replanning, Gantt chart, completion dates by
  site, full tables and Excel export, comparison between runs.
* **Network map**: 3D view with icons (construction sites that rise with progress, trucks on the road) or
  2D view, with a period slider.
* **Dashboard**: indicators and analyses from Yassine's thesis, comparing two plans.
* **Comparison and resilience**: losses with and without re-planning, recovery, resilience curve, exposed
  sites and run comparison (e.g. model and design variant), with generated conclusions.
* **BIM model (IFC)**: 3D viewer of each site's model (computed in the browser), coloured by the assembly
  progress of a computed plan at the chosen period, by module or by activity; quantities by storey, type and
  activity, compared with the modules required by the model.

**Model glossary**

* *Off-site / modular construction*: factory prefabrication of **volumetric modules** (e.g. bathroom pod,
  bedroom) or **panels** (walls, floors), transported then assembled on site.
* *Integrated multi-phase planning*: factory production, transport and on-site assembly are scheduled
  together, for several projects (sites) sharing the factory and the fleet.
* *Multi-mode RCPSP (MRCPSP)*: resource-constrained project scheduling where each assembly activity has
  several **execution modes** (MO1 fast, MO2 standard, MO3 economical) with different duration, cost and
  resource use.
* *Renewable resource*: capacity available each period and released after use (labour, machines,
  operators, hoisting equipment). *Non-renewable resource*: stock consumed for good (steel, concrete), fed by
  the **supply schedule**.
* *Finish-to-start precedence*: an activity can start only after its predecessors finish.
* *Makespan (T)*: completion time of the last site. *Total cost (C)*: factory inventory + transport +
  on-site inventory + assembly + **tardiness penalties** (delay beyond the contractual deadline × unit cost).
* *Just-in-time (JIT), back-scheduling*: the decoder loads each module as late as possible so that it arrives
  when needed, which reduces on-site inventory.
* *Buffer (safety) stock*: surplus material or modules protecting against supply delays.
* *ε-constraint method*: one objective is optimised while the other is bounded (C ≤ ε or T ≤ ε).
* *GA-SSGS*: genetic algorithm whose **chromosomes** are priority vectors (activities, modes, vehicles), turned
  into feasible schedules by the **SSGS decoder** (serial schedule generation scheme: assembly, then
  earliest production, then JIT transport). Operators: **tournament** selection, **BLX-α** crossover, Gaussian
  **mutation**, **elitism** (best individuals kept), local search. *Population*: chromosomes per
  **generation**; *stagnation*: generations without improvement before stopping; *seed*: independent
  replication of the stochastic GA.
* *Absorption / adaptation / recovery*: resilience capacities measured by the loss without rescheduling, the
  loss after rescheduling and the share of the loss regained.
* *Earned value (EVM)* — Gantt › “💰 Earned value” tab: at a **status date** t, *planned value* (**PV**) is the
  budget of the work the baseline expected to have done; *earned value* (**EV**) is the budget of the work
  actually completed in the scenario (e.g. 50 % of a $10,000 package = $5,000); *actual cost* (**AC**) is the
  cost incurred by t. *Cost variance* **CV = EV − AC** (negative = overrun); *schedule variance*
  **SV = EV − PV** (negative = behind); *cost performance index* **CPI = EV / AC** and *schedule performance
  index* **SPI = EV / PV** (> 1 favourable, < 1 unfavourable); *budget at completion* **BAC**; *estimate at
  completion* **EAC = BAC / CPI**; *earned schedule* **ES** (date when the baseline reached the current EV).
  Costed work packages here are assembly activities and transport trips; storage costs are only known as
  totals (approximate spreading as an option). French labels: VP, VA, CR, VC, VD, IPC, IPD.

**The three plans compared for each scenario**

* *Base plan*: optimised on the nominal data.
* *Without replanning (absorption)*: the same plan (same priorities) decoded on the disrupted data.
* *With replanning (adaptation)*: a new GA optimisation on the disrupted data; if the GA finds a worse plan
  than the existing one, the existing plan is kept.

**Limits to keep in mind**: perfect information by default (rescheduling knows the disruption from t = 1 unless a detection time t is set); the cost of
material buffer stocks is not counted; assembly resources have no calendar; the GA is a heuristic (repeat
with several seeds before drawing conclusions).

**Language**: the selector at the top of the sidebar switches the interface between French and English.
Data, sheet names and result files are the same in both languages.
"""


# --- Expérience P1 (integration_p1.py, p1_integration_page.py, Launch Pad) ---------------------------
EN.update({
    "Intégration (P1)": "Integration (P1)",
    "Intégration de la chaîne (P1)": "Supply chain integration (P1)",
    "P1 (QR1) : les capacités de planification intégrée et de coordination améliorent l'intégration de la chaîne d'approvisionnement hors site par la synchronisation des flux et la visibilité des interdépendances. Le plan intégré multi-projets du modèle est comparé à une planification projet par projet et à une planification hiérarchique (production → transport → montage).":
        "P1 (RQ1): integrated planning and coordination capabilities improve offsite supply chain integration through flow synchronisation and visibility of interdependencies. The model's integrated multi-project plan is compared with project-by-project planning and with hierarchical planning (production → transport → assembly).",
    "Expérience": "Experiment",
    "Instance : {i} · {n} situations (plan de base et scénarios de perturbation × graines) · budget : même population et mêmes générations pour chaque décideur.":
        "Instance: {i} · {n} situations (base plan and disruption scenarios × seeds) · budget: same population and generations for each decision-maker.",
    "Planification": "Planning",
    "découplée = 1, intégrée = 0": "decoupled = 1, integrated = 0",
    "Synchronisation (M)": "Synchronisation (M)",
    "Performance (Y)": "Performance (Y)",
    "Aucune expérience P1. Lancez-en une dans EXPLORE › Launch Pad : cochez « Expérience P1 : comparer les façons de planifier ».":
        "No P1 experiment yet. Launch one in EXPLORE › Launch Pad: tick “P1 experiment: compare planning approaches”.",
    "Cette expérience ne contient que le plan intégré.": "This experiment only contains the integrated plan.",
    "Chaque sous-hypothèse compare un plan découplé au plan intégré, situation par situation (même scénario, même graine). Un écart positif signifie que le plan découplé fait moins bien. Le verdict exige un IC 95 % qui exclut 0.":
        "Each sub-hypothesis compares a decoupled plan with the integrated plan, situation by situation (same scenario, same seed). A positive gap means the decoupled plan does worse. A verdict requires a 95% CI that excludes 0.",
    "Portée : le modèle teste le mécanisme de P1 (une décision intégrée synchronise mieux les flux), pas l'existence des capacités dans les organisations. Le plan intégré suppose une information parfaite et un seul décideur : l'écart mesuré est un plafond.":
        "Scope: the model tests the mechanism of P1 (an integrated decision synchronises flows better), not whether organisations have the capabilities. The integrated plan assumes perfect information and a single decision-maker: the measured gap is an upper bound.",
    "Situation": "Situation",
    "L'écart horizontal entre « disponibles à l'usine » et « posés » est le délai usine → pose ; l'aire entre « livrés » et « posés » est le stock sur les sites.":
        "The horizontal gap between “available at the factory” and “installed” is the factory → installation lead time; the area between “delivered” and “installed” is the on-site stock.",
    "Moyennes sur toutes les situations": "Averages over all situations",
    "Familles : production ↔ montage ({a}), transport ↔ montage ({b}) — un lien par couple site × module ; partage de l'usine et des véhicules entre sites ({c} paires). Indicateur structurel, fixé par la façon de planifier.":
        "Families: production ↔ assembly ({a}), transport ↔ assembly ({b}) — one link per site × module pair; factory and vehicle sharing between sites ({c} pairs). Structural indicator, set by the planning approach.",
    "En projet par projet, chaque site croyait disposer seul de l'usine et des véhicules. En moyenne, **{n}** sites finissent plus tard que leur plan local, pour un glissement cumulé de **{g}** périodes.":
        "In project-by-project planning, each site assumed it had the factory and vehicles to itself. On average, **{n}** sites finish later than their local plan, with a cumulative slip of **{g}** periods.",
    "Contraste": "Contrast", "Médiateur M": "Mediator M", "Résultat Y": "Outcome Y",
    "Une barre haute = l'intégration compte beaucoup dans cette situation. Comparez les perturbations qui touchent le goulot (transport, montage) et les autres.":
        "A tall bar = integration matters a lot in this situation. Compare disruptions that hit the bottleneck (transport, assembly) with the others.",
    "Verdict": "Verdict", "Synchronisation": "Synchronisation", "Visibilité": "Visibility", "Médiation": "Mediation",
    "Conditions": "Conditions", "Données": "Data",
    "H1a : performance (découplé − intégré)": "H1a: performance (decoupled − integrated)",
    "H1b : désynchronisation (découplé − intégré ; taux JAT inversé)": "H1b: desynchronisation (decoupled − integrated; JIT rate inverted)",
    "Écart moyen (découplé − intégré)": "Mean gap (decoupled − integrated)",
    "Modules cumulés": "Cumulative modules",
    "Courbes cumulées : plus elles sont serrées, plus les flux sont synchronisés": "Cumulative curves: the closer they are, the more synchronised the flows",
    "Part des interdépendances prises en compte au moment du plan": "Share of interdependencies considered when planning",
    "« jamais » = aucune replanification (le plan existant absorbe la perturbation). Une courbe qui monte avec le délai montre la valeur de la visibilité.":
        "“never” = no rescheduling (the existing plan absorbs the disruption). A curve rising with the delay shows the value of visibility.",
    "Médiation non calculable (données manquantes ou plans infaisables).": "Mediation cannot be computed (missing data or infeasible plans).",
    "Effet indirect a × b = **{i}** (IC bootstrap 95 % [{lo} ; {hi}], {n} situations) · verdict H1c : {v}":
        "Indirect effect a × b = **{i}** (95% bootstrap CI [{lo}; {hi}], {n} situations) · H1c verdict: {v}",
    "a : effet de la planification découplée sur M ; b : effet de M sur Y à planification égale ; c : effet total ; c' : effet direct (hors M). Effets fixes de situation. Dans un modèle déterministe, cette médiation décompose le gain ; elle ne prouve pas une causalité statistique.":
        "a: effect of decoupled planning on M; b: effect of M on Y for the same planning; c: total effect; c': direct effect (excluding M). Situation fixed effects. In a deterministic model, this mediation decomposes the gain; it does not prove statistical causality.",
    "Le plan hiérarchique avec seulement des livraisons juste-à-temps comble **{p}** de l'écart avec le plan intégré sur « {y} » (écart moyen {e}, gain du JAT {g}, {n} situations). Une part proche de 100 % désigne la synchronisation des livraisons comme le canal ; une part faible ou négative indique que l'avantage vient d'ailleurs (production tirée par les besoins, partage de l'usine entre sites).":
        "The hierarchical plan with just-in-time deliveries only closes **{p}** of the gap with the integrated plan on “{y}” (mean gap {e}, JIT gain {g}, {n} situations). A share close to 100% points to delivery synchronisation as the channel; a small or negative share means the advantage comes from elsewhere (demand-pulled production, factory sharing between sites).",
    "Surcroît vs plan intégré (%)": "Excess vs integrated plan (%)",
    "Gain de l'intégration selon la situation": "Value of integration by situation",
    "Exporter (Excel)": "Export (Excel)", "Paramètres de l'expérience : ": "Experiment parameters: ",
    "vs intégré": "vs integrated",
    "H1c (délai usine → pose → durée T) : effet indirect a × b = {i} [{lo} ; {hi}], part médiée {p}. Détail et autres choix dans l'onglet Médiation.":
        "H1c (factory → installation lead time → duration T): indirect effect a × b = {i} [{lo}; {hi}], share mediated {p}. Details and other choices in the Mediation tab.",
    "disponibles à l'usine": "available at the factory", "livrés": "delivered", "posés": "installed",
    "Conflits non anticipés": "Unanticipated conflicts", "jamais": "never",
    "Périodes entre le début de la perturbation et sa détection": "Periods between disruption onset and detection",
    "Perte de durée vs plan de base (%)": "Duration loss vs base plan (%)",
    "effet total": "total effect", "vers la synchronisation": "towards synchronisation", "médiation": "mediation",
    "Délai de détection d'une perturbation (plan intégré)": "Disruption detection delay (integrated plan)",
    "Test de mécanisme": "Mechanism test",
    "Intégré multi-projets": "Integrated multi-project", "Projet par projet": "Project by project",
    "Hiérarchique (production → transport → montage)": "Hierarchical (production → transport → assembly)",
    "Hiérarchique + livraisons juste-à-temps (test de mécanisme)": "Hierarchical + just-in-time deliveries (mechanism test)",
    "Délai usine → pose (périodes)": "Factory → installation lead time (periods)",
    "Attente livraison → montage (périodes)": "Wait delivery → assembly (periods)",
    "Attente usine → départ (périodes)": "Wait factory → dispatch (periods)",
    "Stock moyen à l'usine (modules)": "Average factory stock (modules)",
    "Stock moyen sur les sites (modules)": "Average on-site stock (modules)",
    "Taux juste-à-temps (part livrée ≤ k périodes avant le besoin)": "Just-in-time rate (share delivered ≤ k periods before need)",
    "Conflits non anticipés (glissement total des fins de site)": "Unanticipated conflicts (total slip of site completions)",
    "Durée totale T (périodes)": "Total duration T (periods)", "Coût total C ($)": "Total cost C ($)",
    "Retard total sur les échéances (périodes)": "Total lateness vs deadlines (periods)",
    "Pénalités de retard ($)": "Delay penalties ($)",
    "appuyée": "supported", "nuancée": "mixed", "non appuyée": "not supported",
    "indicative (moins de 3 situations)": "indicative (fewer than 3 situations)",
    "non calculable": "not computable", "non calculable (moins de 5 situations)": "not computable (fewer than 5 situations)",
    "nuancée (effet indirect de sens opposé à l'effet total)": "mixed (indirect effect opposite to the total effect)",
    "Expérience P1 : comparer les façons de planifier (intégré, projet par projet, hiérarchique)":
        "P1 experiment: compare planning approaches (integrated, project by project, hierarchical)",
    "Teste la proposition P1 (QR1) : le plan intégré multi-projets est comparé à une planification projet par projet et à une planification hiérarchique (production → transport → montage), sur le plan de base et sur chaque scénario choisi. Résultats dans ANALYZE › « Intégration (P1) ».":
        "Tests proposition P1 (RQ1): the integrated multi-project plan is compared with project-by-project planning and hierarchical planning (production → transport → assembly), on the base plan and on each selected scenario. Results in ANALYZE › “Integration (P1)”.",
    "Façons de planifier comparées au plan intégré": "Planning approaches compared with the integrated plan",
    "Délais de détection Δ des perturbations (périodes, plan intégré)": "Disruption detection delays Δ (periods, integrated plan)",
    "Le plan intégré est replanifié à t = début de la perturbation + Δ. Un Δ plus long représente une visibilité plus faible.":
        "The integrated plan is rescheduled at t = disruption onset + Δ. A longer Δ represents lower visibility.",
    "Test de mécanisme : plan hiérarchique avec livraisons juste-à-temps": "Mechanism test: hierarchical plan with just-in-time deliveries",
    "Délais : entiers séparés par des espaces.": "Delays: integers separated by spaces.",
    "Le plan hiérarchique demande un modèle « Minimiser la durée ».": "The hierarchical plan requires a “Minimise duration” model.",
    "Hypothèses : priorité entre projets par échéance (projet par projet) ; usine en production poussée et lots maximaux (hiérarchique) ; même population et mêmes générations pour chaque décideur.":
        "Assumptions: project priority by deadline (project by project); push production and maximum lots (hierarchical); same population and generations for each decision-maker.",
})

EN.update({
    "Séquentiel par phases (production, puis transport, puis montage)": "Sequential by phase (production, then transport, then assembly)",
    "Plans isolés additionnés (comme le modèle exact de Y. Hamouda)": "Isolated plans added up (as in Y. Hamouda's exact model)",
    "Indicateur": "Indicator",
    "Fin si les projets sont exécutés l'un après l'autre": "Finish if projects run one after another",
    "Fin si exécutés en parallèle sans conflit": "Finish if run in parallel without conflict",
    "Fin réelle des plans locaux décodés ensemble": "Actual finish of local plans decoded together",
    "Somme des coûts des plans isolés": "Sum of isolated plan costs",
    "Coût réel décodé ensemble": "Actual cost decoded together",
    "Valeur (plan de base)": "Value (base plan)",
    "Les plans isolés supposent l'usine et la flotte réservées à chaque site ; le décodage conjoint montre ce qui arrive quand ils les partagent.":
        "Isolated plans assume the factory and fleet are reserved for each site; joint decoding shows what happens when they share them.",
    "Hypothèses : priorité entre projets par échéance (projet par projet) ; séquentiel par phases selon le modèle exact de Y. Hamouda (aucune livraison avant la fin de toute la production, aucun montage avant la fin du transport vers le site) ; usine en production poussée et lots maximaux (hiérarchique) ; même population et mêmes générations pour chaque décideur.":
        "Assumptions: project priority by deadline (project by project); sequential by phase as in Y. Hamouda's exact model (no delivery before all production ends, no assembly before transport to the site ends); push production and maximum lots (hierarchical); same population and generations for each decision-maker.",
})

EN.update({
    "H1c (délai usine → pose → {y}) : effet indirect a × b = {i} [{lo} ; {hi}], part médiée {p}.":
        "H1c (factory → installation lead time → {y}): indirect effect a × b = {i} [{lo}; {hi}], share mediated {p}.",
    "durée T": "duration T", "coût C": "cost C",
    "Autres médiateurs et résultats : onglet Médiation.": "Other mediators and outcomes: Mediation tab.",
})
