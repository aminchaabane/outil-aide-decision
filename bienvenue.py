# -*- coding: utf-8 -*-
"""Page d'accueil de première connexion (code de page "bienvenue").

Trois bandeaux, comme l'écran d'accueil d'une plateforme de modélisation de chaîne logistique :
  1. Modules : grandes tuiles rondes vers les espaces de travail (le module conseillé est mis en avant) ;
  2. Activité récente : derniers modèles modifiés et dernières exécutions, à rouvrir en un clic ;
  3. Pour bien démarrer : nouveautés, parcours guidé, aide et glossaire, scénarios du corpus, documentation.
Les tuiles sont de vrais boutons Streamlit, mis en forme par leur classe CSS st-key-<clé> (Streamlit ≥ 1.39).
"""
import base64
import os
import re
import time

import streamlit as st

from i18n import tr, langue

# Pictogrammes au trait (24 × 24), blancs sur pastille de couleur
_GLYPHES = {
    "modeles": '<rect x="4" y="5" width="16" height="4" rx="1"/><rect x="4" y="10" width="16" height="4" rx="1"/>'
               '<rect x="4" y="15" width="16" height="4" rx="1"/>',
    "guide": '<circle cx="12" cy="12" r="8"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>',
    "lancer": '<circle cx="12" cy="12" r="8"/><path d="M10 8.5v7l6-3.5z"/>',
    "resilience": '<path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    "tableau": '<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>',
    "bim": '<path d="M4 20V9l8-5 8 5v11z"/><path d="M9 20v-6h6v6M4 9h16"/>',
    "reseau": '<circle cx="6" cy="17" r="2"/><circle cx="12" cy="7" r="2.4"/><circle cx="18" cy="15" r="2"/>'
              '<circle cx="17" cy="5" r="1.4"/><circle cx="7" cy="9" r="1.4"/>'
              '<path d="M7.5 15.6l3.4-6.6M13.7 8.6l3 5M13.6 6l2.4-.7M9.7 7.7L8.3 8.5"/>',
    "courbe": '<path d="M3 20h18"/><path d="M4 16l4-5 4 3 4-7 4 4"/>',
}


def _svg(glyphe, fond, trait="#ffffff", taille=64):
    s = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 64 64">'
         '<circle cx="32" cy="32" r="31" fill="%s"/>'
         '<g transform="translate(14 14) scale(1.5)" fill="none" stroke="%s" stroke-width="1.6" '
         'stroke-linecap="round" stroke-linejoin="round">%s</g></svg>') % (taille, taille, fond, trait,
                                                                           _GLYPHES[glyphe])
    return "data:image/svg+xml;base64," + base64.b64encode(s.encode("utf-8")).decode()


def _vignette(glyphe):
    """Vignette grise d'une carte d'activité récente (pictogramme gris sur fond clair)."""
    s = ('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24" fill="none" '
         'stroke="#8a8886" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">%s</svg>') % \
        _GLYPHES[glyphe]
    return "data:image/svg+xml;base64," + base64.b64encode(s.encode("utf-8")).decode()


MODULES = [  # (code de page, pictogramme, libellé, sous-titre)
    ("accueil", "modeles", "Modèles", "Bibliothèque des instances"),
    ("guide", "guide", "Parcours guidé", "Pas à pas, en 5 étapes"),
    ("explore_run", "lancer", "Lancer le modèle", "GA-SSGS et scénarios"),
    ("analyze_base", "courbe", "Plan de base", "Résultats sans perturbation"),
    ("analyze_resil", "resilience", "Résilience", "Absorption, adaptation"),
    ("analyze_dash", "tableau", "Tableau de bord", "Indicateurs du plan"),
    ("analyze_bim", "bim", "Maquette BIM", "Avancement 4D par site"),
]
BLEU, GRIS = "#e40031", "#c8c6c4"


def depuis(ts):
    """« il y a 2 jours » / « 2 days ago »."""
    s = max(0, time.time() - ts)
    en = langue() == "en"
    for n, u_fr, u_en in [(86400 * 30, "mois", "month"), (86400, "jour", "day"), (3600, "heure", "hour"),
                          (60, "minute", "minute")]:
        k = int(s // n)
        if k >= 1:
            if en:
                return "%d %s%s ago" % (k, u_en, "" if k == 1 else "s")
            return "il y a %d %s%s" % (k, u_fr, "" if k == 1 or u_fr == "mois" else "s")
    return "just now" if en else "à l'instant"


def _css():
    st.markdown("""
<style>
.bv-hero{padding:6px 0 2px 0}
.bv-hero h1{font-size:1.7rem;font-weight:600;margin:0 0 2px 0;padding:0}
.bv-hero p{color:#605e5c;margin:0}
.bv-sect{font-size:1.15rem;font-weight:600;margin:26px 0 10px 0}
.bv-band{height:1px;background:#e1dfdd;margin:18px 0 4px 0}
/* tuiles rondes des modules */
.stApp div[class*="st-key-bv_mod_"] button[kind]{height:150px;border:none !important;background-color:transparent !important;
  background-repeat:no-repeat !important;background-position:center 6px !important;background-size:72px 72px !important;
  padding-top:92px;
  box-shadow:none !important;color:#252423}
div[class*="st-key-bv_mod_"] button p{font-weight:600;font-size:1.02rem;line-height:1.25}
.stApp div[class*="st-key-bv_mod_"] button[kind]:hover{background-color:rgba(228,0,49,.06) !important;color:#e40031}
.bv-sous{text-align:center;color:#8a8886;font-size:.8rem;margin-top:-22px}
/* cartes d'activité récente */
.bv-vign{height:118px;background:#f3f2f1;border-radius:4px;background-repeat:no-repeat;background-position:center;
  background-size:84px 84px;margin-bottom:8px}
.bv-nom{font-size:.92rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bv-quand{font-size:.78rem;color:#8a8886}
.stApp div[class*="st-key-bv_rec_"] button[kind]{border:none !important;background:transparent !important;padding:0 !important;
  min-height:0 !important;color:#e40031 !important;box-shadow:none !important}
.stApp div[class*="st-key-bv_rec_"] button[kind] p{font-size:.85rem;color:#e40031 !important}
/* tuiles « Pour bien démarrer » */
.stApp div[class*="st-key-bv_go_"] button[kind]{width:100%;min-height:96px;background:#e40031 !important;border:none !important;
  border-radius:4px;justify-content:flex-start;text-align:left;padding:18px 26px !important;color:#fff !important}
div[class*="st-key-bv_go_"] button p{color:#fff !important;font-weight:700;font-size:1.05rem;text-align:left}
.stApp div[class*="st-key-bv_go_"] button[kind]:hover{background:#b5002a !important}
.stApp div.st-key-bv_go_nouveautes button[kind]{min-height:208px}
div.st-key-bv_go_nouveautes button p{font-size:1.4rem}
.bv-go-titre{background:#4d4d4f;color:#fff;border-radius:6px 6px 0 0;padding:12px 18px;font-weight:600;
  font-size:1.15rem;margin-top:26px}
.bv-go-fond{background:#4d4d4f;height:8px;border-radius:0 0 6px 6px;margin-top:-1px}
</style>""", unsafe_allow_html=True)


def _nouveautes(ici):
    """Dernières sections « ## … » du LISEZMOI (journal des nouveautés)."""
    try:
        txt = open(os.path.join(ici, "LISEZMOI.md" if langue() != "en" else "README.md"), encoding="utf-8").read()
    except Exception:  # noqa: BLE001
        return ""
    sec = re.split(r"\n(?=## )", txt)
    garde = [s for s in sec if re.search(r"(Nouveautés|Plan de base dans|Terminologie|additions|December)", s[:80])]
    return "\n\n".join(reversed(garde[-3:])) if garde else sec[-1]


def page_bienvenue(ctx):
    from bibliotheque import executions, ouvrir, lire_meta
    aller = ctx["aller"]
    D_DONNEES, D_RES, ICI = ctx["D_DONNEES"], ctx["D_RES"], ctx["ICI"]
    _css()
    runs = executions(D_RES)
    conseil = "guide" if not runs else "accueil"
    # pastilles des modules : le module conseillé en bleu, les autres en gris
    regles = "".join('.stApp div.st-key-bv_mod_%s button[kind]{background-image:url("%s") !important}' % (
        code, _svg(gl, BLEU if code == conseil else GRIS)) for code, gl, _, _ in MODULES)
    if st.session_state.get("sombre"):
        regles += (".stApp div[class*='st-key-bv_mod_'] button[kind]:hover{background-color:rgba(255,255,255,.05) !important}"
                   ".bv-vign{background-color:#262a33 !important}.bv-hero p{color:#b3b0ad}.bv-band{background:#353a45}")
    st.markdown("<style>%s</style>" % regles, unsafe_allow_html=True)

    st.markdown('<div class="bv-hero"><h1>%s</h1><p>%s</p></div>' % (
        tr("Bienvenue"),
        tr("Aide à la décision pour la chaîne d'approvisionnement de la construction hors site : planification "
           "intégrée production → transport → assemblage (modèle GA-SSGS de Y. Hamouda) et résilience face aux "
           "perturbations.")), unsafe_allow_html=True)

    cols = st.columns(len(MODULES))
    for c, (code, gl, lab, sous) in zip(cols, MODULES):
        with c:
            st.button(tr(lab), key="bv_mod_" + code, on_click=aller, args=(code,), **ctx["PLEIN"])
            st.markdown('<div class="bv-sous">%s</div>' % tr(sous), unsafe_allow_html=True)
    if conseil == "guide":
        st.info("🧭 " + tr("Première connexion ? Commencez par le **Parcours guidé** : il choisit les données, les "
                          "scénarios et les paramètres avec vous, lance le calcul et résume les conclusions."))

    # --- activité récente
    st.markdown('<div class="bv-band"></div><div class="bv-sect">%s</div>' % tr("Activité récente"),
                unsafe_allow_html=True)
    meta = lire_meta(D_DONNEES)
    items = []
    for f in os.listdir(D_DONNEES) if os.path.isdir(D_DONNEES) else []:
        if f.endswith(".xlsx") and not f.startswith("~$"):
            items.append(("modele", f, os.path.getmtime(os.path.join(D_DONNEES, f))))
    for r in runs:
        items.append(("run", r, r["mtime"]))
    mods = sorted([x for x in items if x[0] == "modele"], key=lambda x: x[2], reverse=True)
    exs = [x for x in items if x[0] == "run"]
    nm = 2 if len(exs) >= 2 else 4 - len(exs)  # deux modèles et deux exécutions quand il y en a
    items = sorted(mods[:nm] + exs[:4 - min(nm, len(mods))], key=lambda x: x[2], reverse=True)[:4]
    if not items:
        st.caption(tr("Aucune activité pour l'instant."))
    cols = st.columns(4)
    for i, (c, (typ, obj, ts)) in enumerate(zip(cols, items)):
        with c:
            with st.container(border=True):
                if typ == "modele":
                    desc = (meta.get(obj) or {}).get("description", "") if isinstance(meta.get(obj), dict) else ""
                    st.markdown('<div class="bv-vign" style="background-image:url(\'%s\')"></div>'
                                '<div class="bv-nom" title="%s">%s %s</div><div class="bv-quand">%s</div>' % (
                                    _vignette("reseau"), desc or obj, tr("Modèle"), obj.replace(".xlsx", ""),
                                    depuis(ts)), unsafe_allow_html=True)
                    st.button(tr("Ouvrir le modèle") + " →", key="bv_rec_m%d" % i, on_click=ouvrir,
                              args=(obj, runs))
                else:
                    stat = (obj.get("etat") or {}).get("statut", "")
                    lib = ctx["STATUTS"].get(stat, stat)
                    st.markdown('<div class="bv-vign" style="background-image:url(\'%s\')"></div>'
                                '<div class="bv-nom" title="%s">%s %s</div><div class="bv-quand">%s · %s</div>' % (
                                    _vignette("courbe"), obj["nom"], tr("Exécution"), obj["nom"], depuis(ts),
                                    tr(lib) if lib else ""), unsafe_allow_html=True)

                    def _ouvrir_run(n=obj["nom"]):
                        st.session_state["execution"] = n
                        st.session_state["_page"] = "analyze_res"
                    st.button(tr("Voir les résultats") + " →", key="bv_rec_r%d" % i, on_click=_ouvrir_run)

    # --- pour bien démarrer
    st.markdown('<div class="bv-go-titre">%s</div>' % tr("Pour bien démarrer"), unsafe_allow_html=True)
    g1, g2, g3 = st.columns([1, 1, 1])

    def _bascule():
        st.session_state["bv_voir_nouv"] = not st.session_state.get("bv_voir_nouv", False)
    with g1:
        st.button(tr("Quoi de neuf dans l'outil ?"), key="bv_go_nouveautes", on_click=_bascule, **ctx["PLEIN"])
    with g2:
        st.button(tr("Parcours guidé"), key="bv_go_guide", on_click=aller, args=("guide",), **ctx["PLEIN"])
        st.button(tr("Scénarios de perturbation du corpus"), key="bv_go_scen", on_click=aller, args=("build_scen",),
                  **ctx["PLEIN"])
    with g3:
        st.button(tr("Aide et glossaire du modèle"), key="bv_go_aide", on_click=aller, args=("aide",), **ctx["PLEIN"])
        st.button(tr("Bibliothèque de modèles"), key="bv_go_biblio", on_click=aller, args=("accueil",),
                  **ctx["PLEIN"])
    st.markdown('<div class="bv-go-fond"></div>', unsafe_allow_html=True)
    if st.session_state.get("bv_voir_nouv"):
        with st.container(border=True):
            st.markdown(_nouveautes(ICI))
