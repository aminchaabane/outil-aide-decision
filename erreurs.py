# -*- coding: utf-8 -*-
"""Messages d'erreur clairs : une explication en langage courant et une piste de correction, au-dessus du
détail technique que Streamlit affiche d'habitude."""
import streamlit as st

from i18n import tr


def explication(ex):
    """(message, piste) en langage courant pour une exception."""
    n, m = type(ex).__name__, str(ex)
    if isinstance(ex, FileNotFoundError):
        return (tr("Un fichier attendu est introuvable : {f}", f=getattr(ex, "filename", None) or m),
                tr("Vérifiez qu'il n'a pas été déplacé ou renommé (dossiers donnees/, scenarios/, resultats/)."))
    if isinstance(ex, KeyError):
        return (tr("Une feuille, une colonne ou une valeur attendue manque : {k}", k=m),
                tr("Validez les tables d'entrée (BUILD › « Tables d'entrée » › Valider) ; l'instance n'a peut-être pas "
                   "le format du modèle de Y. Hamouda."))
    if isinstance(ex, PermissionError):
        return (tr("Accès refusé à un fichier : {f}", f=getattr(ex, "filename", None) or m),
                tr("Fermez le fichier s'il est ouvert dans Excel, puis réessayez."))
    if isinstance(ex, MemoryError):
        return (tr("Mémoire insuffisante pour ce calcul ou cet affichage."),
                tr("Réduisez le nombre de scénarios, de graines ou la taille du GA."))
    if isinstance(ex, (ValueError, TypeError)) and ("could not convert" in m or "invalid literal" in m
                                                    or "convert" in m.lower()):
        return (tr("Une valeur n'a pas le bon format (texte au lieu d'un nombre ?) : {m}", m=m),
                tr("Corrigez la cellule dans les tables d'entrée, puis enregistrez l'instance."))
    if "Worksheet named" in m or "sheet" in m.lower() and "not found" in m.lower():
        return (tr("Une feuille du fichier Excel est absente : {m}", m=m),
                tr("Le fichier d'entrée doit contenir les feuilles du modèle de Y. Hamouda."))
    return (tr("Une erreur inattendue est survenue ({n}) : {m}", n=n, m=m[:300]),
            tr("Rechargez la page ; si l'erreur revient, envoyez le détail technique ci-dessous."))


def afficher(ex):
    msg, piste = explication(ex)
    st.error(f"**{msg}**\n\n💡 {piste}")


def installer():
    """Enveloppe le gestionnaire d'exceptions de Streamlit (1.40 et versions récentes)."""
    try:
        import streamlit.runtime.scriptrunner.exec_code as ec
    except ImportError:
        return
    for nom in ("handle_uncaught_app_exception", "handle_user_script_exception"):
        orig = getattr(ec, nom, None)
        if orig is None or getattr(orig, "_ad_enveloppe", False):
            continue

        def env(ex, *a, _orig=orig, **k):
            try:
                afficher(ex)
            except Exception:  # noqa: BLE001
                pass
            return _orig(ex, *a, **k)

        env._ad_enveloppe = True
        setattr(ec, nom, env)
