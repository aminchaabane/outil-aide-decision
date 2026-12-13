# -*- coding: utf-8 -*-
"""Lancement d'une exécution du moteur, préréglages du GA, aide contextuelle des paramètres
et statistiques entre graines (intervalles de confiance).

Utilisé par « Lancer le modèle » (app.py) et par le parcours guidé (guide.py).
"""
import json
import math
import os
import subprocess
import sys
from datetime import datetime

from i18n import tr

# ----------------------------------------------------------------------------
# Préréglages du GA : (population, générations, graines proposées, taille de l'élite ou None)
# ----------------------------------------------------------------------------
PRESETS = {
    "Rapide : test de l'outil (pop. 10 × 5 générations, 1 graine)": (10, 5, "1", None),
    "Standard (pop. 30 × 40 générations, 3 graines)": (30, 40, "1 2 3", None),
    "Mémoire : paramètres du tableau 6.1 de Y. Hamouda (pop. 100 × 300 générations, élite 15, 5 graines)":
        (100, 300, "1 2 3 4 5", 15),
    "Personnalisé": None,
}
PRESET_DEFAUT = "Standard (pop. 30 × 40 générations, 3 graines)"

# Aide contextuelle (ⓘ) : texte en français, traduit par tr()
AIDE = {
    "instance": "Instance du problème : classeur Excel qui décrit le réseau usine → transport → "
                "chantiers (sites et échéances contractuelles, capacités de production et de "
                "stockage, flotte, ressources renouvelables et non renouvelables, activités de "
                "montage multimodes et leurs précédences). Toute modification est enregistrée sous un"
                " nouveau nom : l'instance d'origine n'est jamais écrasée.",
    "modele": "Variante du modèle GA-SSGS de Y. Hamouda (planification intégrée "
              "production–transport–assemblage, multi-projets). Min-durée : minimise le makespan "
              "global T (fin du dernier chantier). Min-coût : minimise le coût total C (stock usine +"
              " transport + stock sur site + assemblage + pénalités de retard). Les variantes « avec "
              "calendrier de livraisons » respectent l'approvisionnement échelonné des ressources non"
              " renouvelables (feuille initial_nonrenewable). Les variantes « sous contrainte » "
              "appliquent la méthode ε-contrainte : un objectif est optimisé, l'autre est borné par "
              "ε.",
    "preset": "Paramétrage de la métaheuristique. « Rapide » : vérification du fonctionnement "
              "(solutions de faible qualité). « Standard » : compromis qualité / temps de calcul. « "
              "Mémoire » : paramètres du tableau 6.1 de Y. Hamouda (population 100, 300 générations, "
              "élitisme 15) ; plusieurs heures par optimisation sur l'instance 10 sites.",
    "population": "Taille de la population du GA : nombre de chromosomes (vecteurs de priorités des "
                  "activités, modes et véhicules) évalués à chaque génération. Chaque chromosome est "
                  "transformé en calendrier réalisable par le décodeur SSGS. Une population plus "
                  "grande diversifie l'exploration de l'espace de recherche, au prix d'un temps de "
                  "calcul proportionnel.",
    "generations": "Nombre maximal de générations (itérations) du GA : sélection par tournoi, "
                   "croisement BLX-α, mutation gaussienne et recherche locale périodique sur les "
                   "meilleurs individus. Le calcul s'arrête plus tôt en cas de stagnation.",
    "stagnation": "Critère d'arrêt anticipé : nombre de générations consécutives sans amélioration de"
                  " la meilleure fonction d'évaluation (fitness) au-delà duquel le GA s'arrête "
                  "(convergence présumée).",
    "graines": "Graines du générateur pseudo-aléatoire. Le GA étant stochastique, chaque graine donne"
               " une réplication indépendante de l'optimisation. Avec 3 graines ou plus, les écarts "
               "sont rapportés en moyenne avec un intervalle de confiance à 95 % (loi de Student) ; "
               "un effet dont l'intervalle contient 0 n'est pas établi.",
    "modes": "Problème multimode (MRCPSP) : chaque activité de montage peut être exécutée en mode MO1"
             " (rapide, coûteux, plus de ressources), MO2 (standard) ou MO3 (économique, plus long). "
             "Coché : le GA choisit le mode de chaque activité (compromis durée–coût). Décoché : le "
             "mode le plus rapide est imposé (FORCE_FASTEST_ASSEMBLY_MODES, réglage d'origine de la "
             "variante Min-durée).",
    "horizon": "Horizon de planification H : dernière période utilisable par le décodeur. Un horizon "
               "trop court rend les calendriers infaisables (activités non ordonnançables, pénalité "
               "de violation) ; l'instance 10 sites demande environ 900 périodes.",
    "epsilon": "Borne ε de la méthode ε-contrainte : budget maximal (C ≤ ε) pour la variante "
               "Min-durée sous budget, ou délai maximal (makespan T ≤ ε) pour la variante Min-coût "
               "sous délai. Une borne trop serrée rend le problème infaisable.",
    "replan": "Sans replanification : le calendrier de référence (plan de base) est redécodé tel quel"
              " sur les données perturbées ; l'écart mesure la capacité d'absorption (robustesse). "
              "Avec replanification : le GA est relancé sur les données perturbées ; l'écart restant "
              "mesure la capacité d'adaptation (réordonnancement réactif). Cocher pour comparer les "
              "deux.",
    "t_replan": "Date de détection de la perturbation (replanification en cours de projet, rolling "
                "horizon). Les activités de montage commencées avant t sont figées (date de début et "
                "mode) ; les autres ne peuvent débuter avant t. 0 = réordonnancement dès la période "
                "1, avec information parfaite.",
    "scenarios": "Scénarios de perturbation appliqués au plan de base : défaillance ou retard "
                 "fournisseur, livraison partielle, perte de capacité de production, indisponibilité "
                 "d'équipe ou d'équipement de levage, allongement des délais de transport, capacité "
                 "de stockage sur site réduite… Un scénario peut combiner plusieurs perturbations.",
    "plan_base": "Réutiliser le plan de base (chromosome optimisé sans perturbation) d'une exécution "
                 "antérieure évite de le réoptimiser : seuls les scénarios sont évalués, ce qui "
                 "garantit aussi une référence identique pour comparer plusieurs séries de scénarios.",
}


def aide(cle):
    return tr(AIDE[cle]) if cle in AIDE else None


def duree_optimisation(pop, gen, livraisons):
    """Durée indicative d'une optimisation (s), mesurée sur l'instance 10 sites."""
    return pop * gen * (0.4 if livraisons else 0.05)


def creer_execution(ici, d_res, cfg, etiquette):
    """Écrit config.json dans un nouveau dossier de résultats et lance moteur.py en arrière-plan."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    propre = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in etiquette.strip()) or "execution"
    dos = os.path.join(d_res, f"{stamp}_{propre}")
    os.makedirs(dos)
    with open(os.path.join(dos, "config.json"), "w", encoding="utf-8") as fo:
        json.dump(cfg, fo, ensure_ascii=False, indent=1)
    subprocess.Popen([sys.executable, os.path.join(ici, "moteur.py"), dos], cwd=ici,
                     stdout=subprocess.DEVNULL, stderr=open(os.path.join(dos, "erreurs.txt"), "w"),
                     start_new_session=True)
    return os.path.basename(dos)


# ----------------------------------------------------------------------------
# Statistiques entre graines
# ----------------------------------------------------------------------------
_T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145,
         2.131, 2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048,
         2.045, 2.042]


def t975(ddl):
    """Quantile 97,5 % de la loi de Student (ddl degrés de liberté)."""
    if ddl < 1:
        return float("nan")
    return _T975[ddl - 1] if ddl <= 30 else 1.96 + 2.4 / ddl


def ic95(valeurs):
    """Demi-largeur de l'intervalle de confiance à 95 % de la moyenne (NaN si moins de 2 valeurs)."""
    v = [float(x) for x in valeurs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    n = len(v)
    if n < 2:
        return float("nan")
    m = sum(v) / n
    s = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1))
    return t975(n - 1) * s / math.sqrt(n)


def eta(avancement, duree_s):
    """Temps restant estimé (s) à partir de l'avancement (0–1) et du temps écoulé."""
    if not avancement or avancement < 0.02:
        return None
    return duree_s * (1 - avancement) / avancement
