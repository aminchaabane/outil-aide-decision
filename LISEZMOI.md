# Outil d'aide à la décision : interface du modèle GA-SSGS de Yassine

Application web (Streamlit, **bilingue français / anglais** : sélecteur en haut de la barre latérale) qui permet de **modifier les données d'entrée**,
de **composer des scénarios de perturbation**, de **lancer les variantes du modèle** et de
**visualiser les résultats** (indicateurs, comparaisons, Gantt usine → transport → montage).
Le code de Yassine n'est pas modifié : il est importé tel quel depuis `modeles/`.

## Démarrer

Prérequis : Python 3.8 ou plus récent (testé avec Streamlit 1.40, la dernière version disponible
pour Python 3.8, et avec la version récente de Streamlit).

**Python 3.8 sous Windows** : `pip install -r requirements.txt` installe automatiquement des versions
compatibles (Streamlit 1.40, pandas 2.0, numpy 1.24, plotly 5.24). Toutes existent en paquets précompilés
pour Windows, donc aucune compilation n'est nécessaire. Si `pip` est ancien, commencer par
`python -m pip install --upgrade pip`. Python 3.8 n'est plus maintenu : passer à Python 3.11 ou 3.12
quand ce sera possible ; l'outil fonctionne de la même façon.

* Windows : double-cliquer sur `lancer_windows.bat`
* macOS / Linux : `./lancer_mac_linux.sh`
* ou, dans un terminal ouvert dans ce dossier :
  `pip install -r requirements.txt` puis `streamlit run app.py`

L'interface s'ouvre dans le navigateur (http://localhost:8501).

## Les six étapes

| Étape | Ce qu'on y fait |
|---|---|
| **1. Données d'entrée** | Choisir ou importer une instance Excel. Modifier les feuilles, regroupées par domaine : sites et échéances, fournisseurs et matières (calendrier d'approvisionnement avec graphique), usine, transport (flotte, trajets), montage (modes, ressources), **réseau (latitude et longitude de chaque nœud, avec aperçu sur carte ; enregistrées dans la feuille `coordonnees_noeuds` de l'instance, que le modèle ignore)**. Enregistrer sous un nouveau nom : l'original n'est jamais écrasé. |
| **2. Scénarios de perturbation** | Charger ou créer une bibliothèque (scen_A, scen_B…). Tableau modifiable avec menu des 10 types de perturbation. Générateur de **séries de sensibilité** : par ex. retard 10 ; 20 ; 40 ; 80, éventuellement croisé avec plusieurs stocks tampons. Vérification des cibles inconnues dans l'instance. |
| **3. Lancer le modèle** | Objectif : min durée, min coût, min durée sous budget (C ≤ ε), min coût sous délai (T ≤ ε). Effort de calcul (préréglages), graines, horizon, modes de montage libres ou imposés, replanification oui/non, choix des scénarios. Le calcul tourne **en arrière-plan** (on peut fermer la page) avec barre d'avancement, journal et bouton d'arrêt. |
| **4. Résultats** | Vue d'ensemble (T, C, faisabilité, décomposition des coûts, tableau par scénario), comparaison des scénarios (ΔT, ΔC, en valeur ou en %, absorption vs adaptation), **valeur de la replanification**, **Gantt interactif** de n'importe quel plan, dates de fin par site vs échéances, comparaison de plusieurs exécutions (ex. min durée vs min coût, instance d'origine vs modifiée), exports Excel. |
| **5. Carte du réseau** | Fournisseurs → usine → sites sur une carte. Épaisseur des liens selon les quantités livrées, curseur de période pour suivre les flux dans le temps (véhicules en route, chargés ou à vide, et état de chaque site : pas commencé, en cours, terminé à temps ou en retard), tableau par site (livraisons, voyages, fin du montage, marge sur l'échéance). Deux affichages : **Vue 3D avec icônes** (par défaut : usine, fournisseurs d'acier et de béton, chantiers à venir, en cours avec grue ou terminés, camions chargés ou à vide ; chaque chantier est un bâtiment 3D qui monte avec l'avancement du montage, coloré selon son état ; clic droit + glisser pour tourner la vue) et **Vue 2D** (carte plane). Fonctionne aussi sans résultat (« réseau seul »). |
| **6. Tableau de bord** | Indicateurs et analyses du mémoire de Yassine recalculés sur les plans du modèle, avec comparaison de deux plans (ex. Min-coût et Min-durée) : indicateurs clés et écarts (tableaux 6.4 et 7.4), coûts par poste (tableau 6.5), lots de production par module et horizons des phases (fig. 6.10 et 6.11), voyages par module et par véhicule (fig. 6.12), fins de montage et échéances, modes d'exécution (fig. 6.13), ressources critiques et stocks de matières (sections 5.3.4, 7.6.3, 7.6.4), espace durée–coût avec archives du GA et plans non dominés (fig. 6.14, 7.12), enseignements rédigés automatiquement (section 7.6.5). |

## Organisation du dossier

```
app.py               interface (fichier principal, aussi pour Streamlit Community Cloud)
i18n.py              traduction français / anglais (dictionnaire des textes affichés)
README.md            présentation en anglais
carte.py             page « Carte du réseau » et édition des coordonnées
carte3d.py           vue 3D de la carte (pydeck, fourni avec Streamlit : rien à installer)
icones/              icônes des nœuds (PNG) et leurs sources SVG modifiables
tableau_bord.py      page « Tableau de bord »
moteur.py            exécution d'un calcul (appelé par l'interface, ou seul : python moteur.py resultats/<dossier>)
run_scenarios.py     perturbations et indicateurs (banc d'essai du 2026-12-05, réutilisé)
modeles/             les 4 scripts de Yassine, non modifiés
donnees/             instances Excel (input_10_sites_echelonne.xlsx, instance_test.xlsx + celles que vous enregistrez)
donnees/coordonnees/ coordonnées des nœuds pour la carte (une table par instance, créée quand vous l'enregistrez)
scenarios/           bibliothèques de scénarios (scen_A, scen_B, scenarios_exemple + les vôtres)
resultats/           une sous-dossier par exécution : config.json, journal.txt, resultats.xlsx, plans.pkl
```

## Temps de calcul (instance 10 sites, variante avec calendrier de livraisons)

Une optimisation dure environ 20 s en « test rapide » (population 10, 5 générations), environ 5 min
pour 30 × 20 et environ 10 min en « standard » (30 × 40). Avec replanification, il y a une
optimisation de plus par scénario et par graine : 11 scénarios × 3 graines en standard ≈ 6 h.
Commencer par un test rapide, puis relancer en standard ou approfondi les scénarios retenus.

## Points d'attention

* **Tableau de bord** : l'archive du GA et les profils de ressources sont enregistrés depuis le
  11 décembre ; pour une exécution plus ancienne, ces onglets demandent de la relancer. Pour retrouver
  la comparaison du mémoire, lancer une fois « Minimiser le coût » et une fois « Minimiser la durée »
  sur la même instance, puis les choisir comme plans A et B.

* **Carte : coordonnées fictives.** L'instance ne contient que des temps de trajet, pas de localisation.
  Par défaut, l'usine est placée à Drummondville, les fournisseurs à Contrecœur (acier) et à
  Saint-Jean-sur-Richelieu (béton), et les sites dans des villes de la région Montréal–Québec, rangés du
  plus proche au plus éloigné selon les temps de trajet. Ce sont des **hypothèses** pour illustrer la
  structure du réseau, à remplacer par les vraies localisations (étape 1, domaine « Réseau (coordonnées) »). Les flux fournisseurs → usine viennent du calendrier d'approvisionnement de l'instance,
  car le modèle ne planifie pas ces livraisons. Le fond de carte (OpenStreetMap / CARTO) demande une
  connexion Internet ; l'option « Sans fond de carte » fonctionne hors ligne.

* Les deux variantes « sous contrainte » ne lisent pas le calendrier de livraisons : les perturbations
  de livraison y sont exclues automatiquement.
* « Min coût sous délai » sur l'instance 10 sites : la minimisation du coût repousse les montages vers
  la fin de l'horizon ; un délai ε inférieur à ~900 périodes donne des plans infaisables.
* « Modes de montage libres » est coché par défaut (comme dans les analyses du 5 décembre) ; décocher
  revient au réglage d'origine de Yassine (mode le plus rapide imposé).
* Limites du modèle inchangées : information parfaite pour la replanification, coût des stocks
  tampons de matière non compté, ressources de montage sans calendrier, GA heuristique (répéter avec
  plusieurs graines avant de conclure).
* Le calendrier échelonné de l'instance 10 sites (acier 14 000 × 5 livraisons) reste une hypothèse
  à confirmer avec Yassine.

## Langue de l'interface

Le sélecteur « Langue · Language » en haut de la barre latérale passe toute l'interface en anglais
(menus, pages, graphiques, carte, tableau de bord, aide) sans changer de page. Les données, les noms de
feuilles Excel et les fichiers de résultats restent identiques. Pour corriger ou ajouter une traduction :
dictionnaire `EN` dans `i18n.py` (clé = texte français, valeur = texte anglais).

## Déploiement sur Streamlit Community Cloud

Fichier principal : `app.py` ; dépendances : `requirements.txt`. Le dossier `resultats/` n'est pas dans le
dépôt : l'application déployée démarre sans résultat (lancer un « test rapide » à l'étape 3). Sur le Cloud,
les fichiers enregistrés (instances, scénarios, résultats) disparaissent quand l'application redémarre ou
se met en veille : télécharger ce qu'il faut garder. Un calcul long peut aussi être interrompu par la mise
en veille ; pour les calculs « standard » ou « approfondi », préférer une exécution locale.
