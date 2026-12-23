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

## Organisation de l'interface : BUILD · EXPLORE · ANALYZE

Une barre en haut affiche l'outil, l'instance (le projet) et un bouton **▶ Lancer**. Le menu de gauche est
regroupé en trois sections :

| Section | Page | Ce qu'on y fait |
|---|---|---|
| **MODÈLES** | Bibliothèque de modèles (page d'accueil) | Chaque instance est un **modèle** : vue **cartes** ou **liste** (cases à cocher), recherche, tri (récents, nom, anciens), état des données (✅ / ⚠️ / ⛔), chemin, dernière mise à jour, exécutions, données liées (coordonnées, BIM, tracés). Actions sur la sélection : **Nouveau** (copie d'un modèle ou tables vides), **Renommer** (+ description), **Dupliquer**, **Télécharger** (.xlsx), **Supprimer** (avec confirmation), **Importer** (.xlsx ou .zip), **Exporter** (.zip réimportable avec coordonnées, maquettes BIM et tracés), **Valider les données**. **Ouvrir** charge le modèle dans BUILD, EXPLORE et ANALYZE. Panneau **File des exécutions** à droite. |
| **BUILD** | Tables d'entrée | Liste des feuilles de l'instance par domaine avec leur nombre de lignes et un filtre ; éditeur de la table avec **Ajouter, Dupliquer, Supprimer, Importer (CSV/Excel), Exporter (CSV), Valider** (cellules vides, doublons, valeurs négatives, sites/modules/véhicules inconnus) ; enregistrement sous un nouveau nom (l'original n'est jamais écrasé). |
| | Réseau (coordonnées) | Latitude et longitude de chaque nœud avec aperçu sur carte et **Géocoder** (OpenStreetMap Nominatim, Internet requis). |
| | Maquettes BIM (IFC) | Une maquette IFC par site : **import d'un .ifc** (IFC2x3, IFC4, IFC4x3) ou **maquettes d'exemple générées** depuis l'instance ; table de **lien éléments IFC ↔ activités** (modifiable). |
| | Changements de design | Adapter le design à la **disponibilité des modules** : quantité maximale disponible par module, durée de production estimée ; **règles** (substituer une part d'un module par un ou deux autres, ex. Bedroom_std → Bedroom_fam ou volumétrique → 4 panneaux de mur + 1 plancher ; modifier une quantité ; facteur sur la durée de montage) par site et activité ; **proposition automatique** ; impact (quantités, acier/béton, avertissements) ; **création d'une variante** du fichier d'entrée (feuille `design_changes` pour la traçabilité). |
| | Scénarios de perturbation | Retard ou défaillance fournisseur, livraison partielle, stock tampon, perte de capacité ou d'équipe, trajets plus longs, véhicule indisponible, stockage sur site, décalage d'échéance ; séries de sensibilité en une fois. |
| **EXPLORE** | Lancer le modèle (**Launch Pad**) | Nouvelle exécution : modèle (4 variantes GA-SSGS) avec **Options** (préréglage rapide / standard / approfondi, population, générations, graines, modes de montage), **plan de base existant** facultatif pour replanifier sans le réoptimiser, **horizon du modèle**, **liste de scénarios à cocher** avec « Tout sélectionner » et recherche, résumé avec durée estimée, bouton **Lancer**. |
| | Suivi des exécutions | Avancement du calcul en cours et liste de toutes les exécutions. |
| **ANALYZE** | Tables de résultats | Indicateurs, comparaison des scénarios, valeur de la replanification, **Gantt interactif** (vue d'ensemble dépliable, puis un Gantt par niveau : usine, transport par véhicule, montage par site ou par activité ; zoom, déplacement, info-bulles, échéances, plan de base en fantôme), fins par site, tables complètes, export Excel, comparaison entre exécutions. |
| | Carte du réseau | Vue 3D avec icônes (chantiers qui montent avec l'avancement, camions en route) ou vue 2D ; **flux tracés sur les routes** (réseau autoroutier simplifié hors ligne, ou tracés exacts OSRM avec Internet), épaisseur = volume livré, flèches de sens, points animés = flux en cours, bouton **▶ Lecture** pour animer les périodes, tableau des liaisons (km, durée, volumes, voyages). |
| | Tableau de bord | Présentation **façon Power BI / Tableau** : bandeau, plans A / B dans un volet repliable, **segments** (sites, fenêtre de périodes), **tuiles d'indicateurs** avec écart B vs A (▲ rouge / ▼ vert) et mini-courbes, visuels dans des cartes avec une palette unique (A bleu, B orange). **Filtre croisé** : cliquer un site (ou en encadrer plusieurs) dans « Fin du montage par site » filtre tous les visuels. Onglets : vue d'ensemble, coûts (postes, parts, coût par site), production, transport, assemblage (marges négatives en rouge), ressources critiques, espace durée–coût, enseignements, indicateurs détaillés (export CSV). Analyses du mémoire de Y. Hamouda. |
| | Comparaison et résilience | Compare une ou plusieurs exécutions (ex. un modèle et sa **variante de design**, avec les mêmes scénarios) : pour chaque perturbation, **perte sans replanification** (absorption), **perte avec replanification** (adaptation), **récupération**, performance retenue, sites en retard ; classement Absorbée / Adaptée / Partiellement adaptée / Vulnérable (seuils réglables) ; graphiques (pertes, carte durée × coût, **courbe de résilience** de l'avancement du montage, sites exposés, coûts par poste, comparaison des exécutions) ; **conclusions générées** téléchargeables (.md, .xlsx). |
| | Maquette BIM (IFC) | **Visionneuse 3D** de la maquette du site, colorée par **avancement du montage** d'un plan calculé (curseur de période), par module ou par activité ; fiche d'un élément au clic ; quantités par étage, type et activité comparées aux modules requis. Avec un plan perturbé : éléments **en retard** sur le plan de base en rouge, mode **Retard par activité**, **échéance / fin prévue / retard du projet / pénalité**, avancement à t, écart à l'avancement prévu et **SPI**, glissement par activité, courbe en S avec l'échéance, onglet « Retards par activité ». |

Un plan de base n'est réutilisable que s'il provient d'une exécution faite avec cette version (le moteur
enregistre désormais son chromosome), avec le même modèle et la même instance.

## Organisation du dossier

```
app.py               interface (fichier principal, aussi pour Streamlit Community Cloud)
.streamlit/config.toml thème de couleurs
i18n.py              traduction français / anglais (dictionnaire des textes affichés)
README.md            présentation en anglais
carte.py             page « Carte du réseau » et édition des coordonnées
routes.py            tracés routiers (réseau autoroutier simplifié embarqué, OSRM en option, cache donnees/routes/)
carte3d.py           vue 3D de la carte (pydeck, fourni avec Streamlit : rien à installer)
icones/              icônes des nœuds (PNG) et leurs sources SVG modifiables
tableau_bord.py      page « Tableau de bord »
resilience.py        page « Comparaison et résilience » (indicateurs, graphiques, conclusions)
bibliotheque.py      page d'accueil « Modèles » (bibliothèque, actions, file des exécutions)
app_valid.py         validation des tables (BUILD et bibliothèque)
design.py            page « Changements de design » (disponibilité, règles, variantes)
gantt.py             diagrammes de Gantt interactifs (composant vis-timeline dans composants/gantt)
bim.py               pages BIM : lecture IFC (Python pur), maquettes d'exemple, lien avec les activités
composants/ifc_viewer/ visionneuse 3D IFC (web-ifc + three.js, déjà compilée : rien à installer)
moteur.py            exécution d'un calcul (appelé par l'interface, ou seul : python moteur.py resultats/<dossier>)
run_scenarios.py     perturbations et indicateurs (banc d'essai du 2026-12-05, réutilisé)
modeles/             les 4 scripts de Yassine, non modifiés
donnees/             instances Excel (input_10_sites_echelonne.xlsx, instance_test.xlsx + celles que vous enregistrez)
donnees/modeles.json descriptions des modèles (bibliothèque)
donnees/bim/         maquettes IFC par instance (<site>.ifc) et tables de lien (<site>_lien.csv)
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

## Comparaison et résilience

* Indicateurs, pour chaque perturbation et chaque graine, sur la durée T ou le coût C : perte sans
  replanification = (S − B) / B ; perte avec replanification = (A − B) / B ; récupération = (S − A) / (S − B) ;
  performance retenue = B / S et B / A (B = plan de base, S = plan existant sous perturbation, A = plan
  réoptimisé). Moyennes sur les graines, traits min–max.
* Courbe de résilience : part des activités d'assemblage terminées au temps t ; l'aire entre le plan de base
  et le plan perturbé est la perte de performance cumulée (« triangle de résilience »).
* Les conclusions sont générées à partir de ces indicateurs : elles décrivent les résultats obtenus et
  rappellent le nombre de graines et la taille du GA. Les seuils de classement (1 % et 50 % par défaut) sont
  des choix à justifier dans le mémoire.

## Changements de design

* La page lit directement le fichier d'entrée : catalogue des modules (prod_capacity, operation_time…),
  demande (req_modules), matières (nonrenewable_resource_usage, available_nonrenewable), véhicules
  (vehicle_module_mapping). Les règles et disponibilités sont enregistrées dans `donnees/design/<modèle>.json`
  et suivent le modèle dans la bibliothèque (renommer, dupliquer, exporter).
* La **variante** est un nouveau fichier : `req_modules` et `assembly_params` modifiés, lignes manquantes de
  `site_module_stock_capacity` / `site_module_stock_cost` copiées (signalées), et une feuille
  `design_changes` qui trace les règles. Les modèles de Yassine lisent les feuilles par leur nom et ignorent
  cette feuille. L'original n'est jamais modifié.
* **Hypothèses** : prod_capacity est lue en unités par période ; les ratios de conversion (ex. 1 module
  volumétrique = 4 panneaux de mur + 1 panneau de plancher) et le facteur de durée de montage sont saisis par
  l'utilisateur (le fichier ne les définit pas) ; la disponibilité d'un module est déclarée par l'utilisateur
  (pas de calendrier de disponibilité des modules dans le fichier). La proposition automatique ne substitue
  qu'à l'intérieur d'une même famille (préfixe du nom, ex. Bedroom_*) ou d'une même catégorie de panneaux,
  sinon propose le passage en panneaux.

## Module BIM (IFC)

* **Pourquoi pas ifcopenshell ?** Il n'existe pas de version pour Python 3.8. La géométrie est donc calculée
  **dans le navigateur** par web-ifc (WebAssembly, même moteur que les visionneuses IFC.js / That Open), et
  la sémantique (étages, éléments, Psets, quantités) par un petit lecteur STEP en Python pur (`bim.py`).
  Aucune dépendance à installer ; fonctionne aussi sur Streamlit Community Cloud.
* **Lien avec le modèle** : un élément est rattaché à une activité par, dans l'ordre, la table de lien
  enregistrée, une propriété `Activite` / `Activity` dans un Pset de l'IFC, sinon une **répartition
  automatique** (éléments triés par étage, répartis sur les activités au prorata des modules requis). Pour une
  vraie maquette, ajouter un Pset `Activite` dans Revit/Archicad ou corriger la table dans BUILD.
* **Maquettes d'exemple** : ensembles modulaires IFC4 inspirés d'un modèle Revit, construits depuis
  req_modules : trois ailes de hauteurs différentes (aile centrale en murs-rideaux à meneaux avec auvent
  d'entrée, aile ouest en fenêtres en bandeau, aile est en fenêtres percées avec lames verticales et balcons à
  garde-corps), toits en croupe avec débord, nez de dalles apparents. Panneaux de plancher → dalles, panneaux
  de mur → façades, modules volumétriques à l'intérieur ; le reste est ajouté (Pset `Origine`). Fenêtres et
  garde-corps suivent l'activité de leur mur ou de leur étage, les toitures la dernière activité. Ce sont des
  bâtiments plausibles, pas les vrais plans.
* Testé sur un export Revit IFC2x3 (115 éléments). Les très grosses maquettes (> 50–100 Mo) chargent
  lentement, car le fichier est envoyé au navigateur.
* Sur Streamlit Community Cloud, les fichiers importés disparaissent au redémarrage de l'application ;
  ajoutez-les au dépôt (donnees/bim/) pour les garder.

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

## Nouveautés du 12 décembre (améliorations 1 à 7)

1. **Parcours guidé** (barre latérale, sous « Bibliothèque de modèles ») : cinq étapes (modèle et données,
   scénarios, paramètres, lancement, conclusions) avec des valeurs par défaut et une aide ⓘ sur chaque
   paramètre. L'étape 5 donne les pertes moyennes ± intervalle de confiance et mène aux pages d'analyse.
2. **Préréglages du GA** : Rapide (10 × 5, 1 graine), Standard (30 × 40, 3 graines), **Mémoire**
   (tableau 6.1 de Y. Hamouda : population 100, 300 générations, élite 15, 5 graines), Personnalisé.
   Le suivi affiche une barre de progression avec **temps restant estimé**. Les écarts entre scénarios
   sont donnés avec un **intervalle de confiance à 95 %** (loi de Student sur les graines).
3. **Replanification en cours de projet** (« Replanifier à partir de la période t », Launch Pad et
   parcours guidé) : les activités de montage déjà commencées avant t dans le plan non replanifié gardent
   leur début et leur mode ; les autres ne peuvent commencer avant t. Les scripts de Yassine ne sont pas
   modifiés (le décodeur est enveloppé pendant l'optimisation). Colonnes `t_replanif` et
   `Ecart_production_avant_t` dans les résultats.
4. **Données d'entrée** : générateur « 📅 Échelonner les livraisons » dans la feuille
   `initial_nonrenewable` ; nouvelle feuille facultative `module_availability` (module, quantité max,
   disponible à partir de / jusqu'à), lue par la page Changements de design.
5. **Bibliothèque de perturbations du corpus** (page Scénarios) : 8 événements documentés (Yang et al.
   2021, Wuni et al. 2020, Nesarnobari et al. 2024…) avec probabilité et ampleur modifiables ; tirages
   **Monte-Carlo** enregistrés comme scénarios `MC_001…`. Avec au moins trois tirages, la page
   Comparaison et résilience ajoute l'onglet Monte-Carlo (percentiles, P(perte > 5 % / 10 %), histogramme).
6. **Rapport en un clic** (Comparaison et résilience, parcours guidé) : Word (.docx) ou page HTML
   imprimable en PDF, avec hypothèses, tableau des pertes et figures.
7. **Ergonomie** : les choix (plans A/B, filtres…) restent après un changement de langue ; messages
   d'erreur expliqués avec une piste de correction ; **mode sombre** (interrupteur dans la barre
   latérale, propre à chaque utilisateur ; cartes 3D et maquette BIM inchangées).

**Hypothèses à valider avec Yassine** : seules les activités de montage sont figées à t (production et
transport non figés explicitement) ; probabilités et ampleurs de la bibliothèque à calibrer (le corpus
donne des fréquences relatives, pas des probabilités) ; `module_availability` n'est pas lue par son
modèle (seulement par la page Changements de design) ; préréglage Mémoire = tableau 6.1.

## Plan de base dans les scénarios (13 décembre)

* **Tables de résultats › Gantt** : choix « Plan de base dans le Gantt » : **ligne jumelle** (par défaut :
  sous chaque ligne, une ligne « ↳ plan de base » en gris avec une bande d'écart étiquetée +12 en rouge
  ou −5 en vert), fantôme superposé, écarts seulement, ou masqué. Fonctionne dans la vue d'ensemble,
  l'usine, le transport et le montage (tous les sites ou un site).
* Nouvel onglet **⚖️ Écart au plan de base** : tuiles T et C avec l'écart, sites qui finissent plus tard,
  activités décalées ; haltères par site (plan de base ○ → scénario ●, échéance) ; tableau des écarts.
* **Comparaison des scénarios** : présentation « Valeurs, avec le plan de base en référence » (T et C en
  valeur, trait pointillé du plan de base et bande d'intervalle de confiance).
* **Comparaison et résilience** : la courbe du plan de base est une référence en pointillés, avec les fins
  repérées.

## Terminologie (13 décembre)

Les aides ⓘ, les descriptions des tables d'entrée, des variantes du modèle et des perturbations, ainsi que
les libellés des paramètres du GA, utilisent la terminologie du domaine (RCPSP multimode, ressources
renouvelables / non renouvelables, makespan, chemin critique, juste-à-temps, ε-contrainte, chromosome,
décodeur SSGS, tournoi, BLX-α, élitisme…), alignée sur le mémoire de Y. Hamouda (ch. 4 et 6.2). La page
**Aide** contient un glossaire du modèle (FR et EN).

## Page d'accueil (13 décembre)

À la première connexion, l'outil ouvre une page **Accueil** (barre latérale › 🏠 Accueil) : tuiles des
modules (Modèles, Parcours guidé, Lancer le modèle, Résilience, Tableau de bord, Maquette BIM ; le module
conseillé est en bleu, le parcours guidé tant qu'aucune exécution n'existe), **Activité récente** (derniers
modèles et exécutions, à rouvrir en un clic) et **Pour bien démarrer** (nouveautés, parcours guidé, aide et
glossaire, scénarios du corpus, bibliothèque de modèles).

## Tables d'entrée en arborescence et identité visuelle ÉTS (13 décembre)

* **Tables d'entrée** : les feuilles sont rangées par domaine dans une arborescence repliable (premier domaine
  déplié), avec le nombre de lignes de chaque table ; aucune table n'est ouverte par défaut : un clic l'ouvre,
  « ✕ Fermer la table » revient à la liste. Le filtre déplie tous les domaines.
* **Trame ÉTS** : logo officiel de l'ÉTS en tête de la barre latérale (version française « Le génie pour
  l'industrie » ou anglaise « Engineering for Industry » selon la langue), sigle dans la barre du haut et
  l'onglet du navigateur, rouge ÉTS (#E40031, relevé sur le logo) comme couleur principale et gris foncé
  (#4D4D4F) pour les bandeaux secondaires. Les couleurs des graphiques (plan A bleu, plan B orange) sont
  inchangées. Logos fournis par A. Chaabane (icones/logo_ets_fr.png, logo_ets_en.png).

## Valeur acquise (EVM)

ANALYZE › Tables de résultats › Gantt › onglet **💰 Valeur acquise (EVM)** (scénario comparé au plan de base de la même graine) :
date d'analyse t (curseur), tuiles VP, VA, CR, BAC, VC = VA − CR, VD = VA − VP, IPC = VA / CR, IPD = VA / VP,
avancement, délai acquis (ES), IPD en temps (ES / t), EAC = BAC / IPC ; phrases d'interprétation ; courbes en S
(projet ou site) ; tableau par site ; exports CSV. Lots chiffrés : activités de montage et voyages de transport
(coûts du modèle). Option : coûts de stockage, connus seulement en total, répartis selon un stock reconstitué
(hypothèse). Production en usine (pas de coût par lot) et pénalités de retard exclues. Module : `evm.py`.

## Résultats du plan de base

ANALYZE › **🧭 Résultats du plan de base** (module `base_resultats.py`, aussi en tuile sur l'accueil) regroupe tout ce que le
modèle produit sans perturbation, par exécution et graine : synthèse (T, C, faisabilité, décomposition des coûts, tableau par
graine avec IC 95 %), sites et échéances (fenêtre de montage, marge), ordonnancement (Gantt), usine et transport, ressources
(utilisation, périodes saturées, matières), courbe en S du budget (VP), comparaison des plans de base de plusieurs exécutions
et export Excel.

## Import de scénarios depuis Excel

BUILD › Scénarios de perturbation › **📥 Importer des scénarios depuis Excel** (module `scen_import.py`) :
« Télécharger le modèle Excel » donne un classeur avec la feuille `scenarios` à remplir (listes déroulantes, exemples adaptés au
modèle ouvert), un mode d'emploi, la liste des perturbations et les cibles admises. On dépose ensuite le fichier rempli : l'outil
vérifie chaque ligne (scénario, code ou libellé de perturbation, nombres, fenêtre, cibles et sites connus), affiche un aperçu,
puis importe en remplaçant le tableau ou en l'ajoutant, et l'enregistre dans `scenarios/` sans jamais écraser un fichier existant.
En-têtes acceptés en français ou en anglais.

## Expérience P1 : planification intégrée et intégration de la chaîne (23 décembre)

Teste la proposition P1 (QR1) du mémoire : les capacités de planification intégrée et de coordination
améliorent l'intégration de la chaîne hors site par la synchronisation des flux et la visibilité des
interdépendances.

- **Lancer** : EXPLORE › Launch Pad, cocher « Expérience P1 ». Choisir les façons de planifier comparées
  au plan intégré, les délais de détection Δ et le test de mécanisme. Modèle « Minimiser la durée » requis
  pour le plan hiérarchique.
- **Trois façons de planifier** (`integration_p1.py`, scripts de Yassine non modifiés) :
  - *intégré multi-projets* : le GA sur l'instance complète (référence) ;
  - *projet par projet* : chaque site optimisé seul sur une sous-instance (il croit disposer seul de
    l'usine et des véhicules), plans réunis avec une priorité par échéance, puis décodés ensemble ;
  - *hiérarchique* : usine en production poussée (option `PREPRODUCE_ALL_MODULES_FOR_TIME`), livraisons
    par lots maximaux, GA sur le montage seulement.
  Chaque décideur reçoit la même population et le même nombre de générations.
- **Indicateurs** : attentes usine → départ et livraison → montage, délai usine → pose, stocks moyens,
  taux juste-à-temps (synchronisation) ; part des interdépendances prises en compte, conflits non
  anticipés, délai de détection Δ (visibilité) ; durée, coût, retards (intégration).
- **Résultats** : ANALYZE › « Intégration (P1) » : verdicts H1a (effet total), H1b (vers la
  synchronisation), H1c (médiation, IC bootstrap), courbes cumulées, visibilité, médiation au choix de M et
  Y, test de mécanisme (hiérarchique + livraisons juste-à-temps), gain par situation, export Excel.
- **Fichiers** : feuilles `P1_Resultats` et `P1_Parametres` de resultats.xlsx, `plans_p1.pkl`. Les feuilles
  standard ne contiennent que le plan intégré : les autres pages fonctionnent comme d'habitude.
- **Limites** : le modèle teste le mécanisme, pas les capacités des organisations ; le plan intégré suppose
  une information parfaite (écart = plafond) ; H1a/H1b demandent au moins 3 situations, H1c au moins 5.
  La production poussée comme « usine qui planifie seule » est une hypothèse à confirmer avec Yassine.

### Séquentiel par phases et projet par projet du modèle exact (23 décembre)

- **Séquentiel par phases** (nouveau, coché par défaut) : reprend la définition du modèle exact de
  Y. Hamouda (`sequentiel_min_time.py` / `sequentiel_min_cost.py`) : aucune livraison avant la fin de
  toute la production, aucun montage d'un site avant la fin du transport vers ce site. Le GA optimise sous
  ces barrières : chaque plan décodé est re-daté (`integration_p1.sequentialiser` : mêmes lots, voyages
  relancés au plus tôt après la production dans l'ordre de chaque véhicule, montage réordonnancé avec les
  ressources du site), coûts de stock recalculés en FIFO. Marche avec les modèles min-durée et min-coût.
  Le plan hiérarchique (production poussée) reste disponible en option.
- **Projet par projet** : en plus du décodage conjoint, les résultats donnent les agrégats du modèle
  exact `projets_non_integres_min_*.py` (plans isolés additionnés) : fin si les projets s'exécutent l'un
  après l'autre, fin en parallèle sans conflit, somme des coûts isolés (onglet Visibilité).
- **Lecture des matières non renouvelables** : l'outil lit le calendrier de la feuille
  `initial_nonrenewable` (quantité par période) ; les scripts exacts prennent la feuille
  `available_nonrenewable` tout entière à la période 1. Pour comparer aux sorties exactes, mettre la
  disponibilité totale à la période 1 dans `initial_nonrenewable`.
