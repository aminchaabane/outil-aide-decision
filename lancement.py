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
    "instance": "Le fichier Excel d'entrée (sites, usine, flotte, matières, activités de montage). Chaque "
                "modification s'enregistre sous un nouveau nom ; l'original n'est jamais écrasé.",
    "modele": "Objectif optimisé par le GA de Y. Hamouda : durée totale T ou coût total C. Les variantes « avec "
              "calendrier de livraisons » respectent les livraisons échelonnées des matières (feuille "
              "initial_nonrenewable) ; les variantes « sous contrainte » imposent un budget ou un délai maximal ε.",
    "preset": "Taille de l'optimisation. « Rapide » sert à vérifier que tout fonctionne (résultats peu fiables). "
              "« Mémoire » reprend les paramètres du tableau 6.1 du mémoire (population 100, 300 générations, "
              "élite 15) : comptez plusieurs heures par optimisation sur l'instance 10 sites.",
    "population": "Nombre de plans candidats évalués à chaque génération. Plus elle est grande, plus la recherche "
                  "est large (et lente).",
    "generations": "Nombre d'itérations du GA. Le calcul s'arrête plus tôt si la meilleure solution ne "
                   "s'améliore plus (stagnation).",
    "stagnation": "Arrêt anticipé : nombre de générations sans amélioration après lequel le GA s'arrête.",
    "graines": "Chaque graine relance le GA avec un autre tirage aléatoire. Avec 3 graines ou plus, les résultats "
               "sont donnés en moyenne avec un intervalle de confiance à 95 %.",
    "modes": "Coché : le GA choisit le mode d'exécution de chaque activité de montage (rapide et cher, ou lent et "
             "économique). Décoché : le mode le plus rapide est imposé (réglage d'origine du modèle min_time).",
    "horizon": "Dernière période que le modèle peut utiliser. Trop courte, les plans deviennent infaisables ; "
               "l'instance 10 sites demande environ 900 périodes.",
    "epsilon": "Borne de la contrainte : budget maximal (C ≤ ε) ou délai maximal (T ≤ ε).",
    "replan": "Avec replanification, le GA est relancé sur les données perturbées (capacité d'adaptation). Sans, "
              "le plan existant est seulement redécodé (capacité d'absorption). Cocher pour comparer les deux.",
    "t_replan": "Période à laquelle la perturbation est connue. Ce qui a commencé avant reste figé ; seul le reste "
                "du projet est replanifié. 0 = replanification dès la période 1 (information parfaite).",
    "scenarios": "Perturbations appliquées au plan de base (retard fournisseur, perte de capacité, trajets "
                 "allongés…). Un scénario peut combiner plusieurs perturbations.",
    "plan_base": "Reprendre le plan de base d'une exécution antérieure évite de le réoptimiser : seuls les "
                 "scénarios sont évalués.",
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
