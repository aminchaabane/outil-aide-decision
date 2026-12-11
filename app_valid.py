# -*- coding: utf-8 -*-
"""Validation des tables d'une instance (utilisée par BUILD et par la bibliothèque de modèles)."""
from i18n import tr

REFS = {"site": ("site_parameters", "site"), "module": ("prod_capacity", "module"),
        "vehicle": ("vehicle_availability", "vehicle")}


def valider(f, feuille):
    """Contrôles simples : cellules vides, doublons, valeurs négatives, références inconnues."""
    df = f[feuille]
    msgs = []
    if df.empty:
        return [("warning", tr("La table est vide."))]
    vides = df.isna().sum()
    for col, n in vides[vides > 0].items():
        msgs.append(("warning", tr("{n} cellule(s) vide(s) dans la colonne « {c} ».", n=int(n), c=col)))
    nd = int(df.duplicated().sum())
    if nd:
        msgs.append(("warning", tr("{n} ligne(s) en double.", n=nd)))
    for col in df.select_dtypes("number").columns:
        nn = int((df[col] < 0).sum())
        if nn:
            msgs.append(("warning", tr("{n} valeur(s) négative(s) dans « {c} ».", n=nn, c=col)))
    for col, (ref_f, ref_c) in REFS.items():
        cols = [c_ for c_ in df.columns if c_ == col or (col == "site" and c_ == "to" and feuille == "travel_times")]
        if not cols or ref_f == feuille or ref_f not in f:
            continue
        connus = set(f[ref_f][ref_c].dropna().astype(str))
        for c_ in cols:
            inc = sorted(set(df[c_].dropna().astype(str)) - connus - {"factory"})
            if inc:
                msgs.append(("error", tr("« {c} » : valeurs absentes de {r} : {v}", c=c_, r=ref_f,
                                         v=", ".join(inc[:8]) + (" …" if len(inc) > 8 else ""))))
    return msgs or [("success", tr("Aucun problème détecté."))]


def valider_instance(f):
    """Valide toutes les feuilles : (nb d'erreurs, nb d'avertissements, [(feuille, niveau, message)])."""
    details = []
    for feuille in f:
        for niveau, msg in valider(f, feuille):
            if niveau != "success":
                details.append((feuille, niveau, msg))
    n_err = sum(1 for d in details if d[1] == "error")
    return n_err, len(details) - n_err, details
