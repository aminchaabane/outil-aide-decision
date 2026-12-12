# -*- coding: utf-8 -*-
"""Page d'accueil « Modèles » : bibliothèque des instances, chacune présentée comme un modèle.

Cartes (nom, description, chemin, dernière mise à jour, état des données), recherche et tri ; actions
Nouveau, Renommer, Dupliquer, Télécharger, Supprimer, Importer, Exporter, Valider les données ;
panneau « File des exécutions ». Ouvrir un modèle le charge dans BUILD, EXPLORE et ANALYZE.

Les données liées à un modèle (coordonnées, maquettes BIM, tracés routiers) le suivent quand on le
renomme, le duplique, l'exporte ou le supprime. Les descriptions sont dans donnees/modeles.json.
"""
import base64
import glob
import io
import json
import os
import shutil
import zipfile
from datetime import datetime

import pandas as pd
import streamlit as st

from i18n import tr, langue, choix_memo

ICONE = ("data:image/svg+xml;base64," + base64.b64encode(
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="31" fill="#5f6368"/>'
    b'<g stroke="#fff" stroke-width="2.2"><line x1="32" y1="32" x2="16" y2="18"/><line x1="32" y1="32" x2="48" y2="16"/>'
    b'<line x1="32" y1="32" x2="50" y2="38"/><line x1="32" y1="32" x2="20" y2="48"/><line x1="32" y1="32" x2="38" y2="52"/>'
    b'<line x1="16" y1="18" x2="12" y2="34"/><line x1="48" y1="16" x2="50" y2="38"/></g><g fill="#fff">'
    b'<circle cx="32" cy="32" r="5"/><circle cx="16" cy="18" r="3.4"/><circle cx="48" cy="16" r="3.4"/>'
    b'<circle cx="50" cy="38" r="3.4"/><circle cx="20" cy="48" r="3.4"/><circle cx="38" cy="52" r="3.4"/>'
    b'<circle cx="12" cy="34" r="3"/></g></svg>').decode())

CSS = """<style>
.lib-carte {display:flex; gap:12px; align-items:flex-start; min-height:64px;}
.lib-carte img {width:54px; height:54px; flex:none;}
.lib-nom {font-size:1.15rem; line-height:1.3; color:#1f2a37; word-break:break-word;}
.lib-desc {font-size:.82rem; color:#5b6573; margin-top:2px;}
.lib-meta {font-size:.8rem; color:#3c4653; line-height:1.55; margin-top:6px;}
.lib-etat {font-weight:600; font-size:.82rem;}
.lib-badges {font-size:.75rem; color:#5b6573; margin-top:4px;}
.lib-sel {display:inline-block; background:#e8f1fc; color:#1f6fd1; border-radius:10px; padding:0 8px;
          font-size:.72rem; font-weight:700; margin-left:4px;}
.lib-file {font-size:.82rem; line-height:1.45; padding:6px 0; border-bottom:1px solid #eef1f5;}
.lib-file b {color:#1f2a37;}
.lib-vide {color:#6b7685; text-align:center; padding:40px 8px;}
</style>"""


# --------------------------------------------------------------------------------------------
# Fichiers d'un modèle
# --------------------------------------------------------------------------------------------
def _stem(nom):
    return os.path.splitext(nom)[0]


def annexes(d_donnees, nom):
    """Données liées au modèle : (chemin, nom relatif dans une archive) existants."""
    s = _stem(nom)
    out = []
    for ch, rel in ((os.path.join(d_donnees, "coordonnees", s + ".csv"), "coordonnees/%s.csv" % s),
                    (os.path.join(d_donnees, "routes", s + ".json"), "routes/%s.json" % s),
                    (os.path.join(d_donnees, "bim", s), "bim/%s" % s),
                    (os.path.join(d_donnees, "design", s + ".json"), "design/%s.json" % s)):
        if os.path.exists(ch):
            out.append((ch, rel))
    return out


def _meta_ch(d_donnees):
    return os.path.join(d_donnees, "modeles.json")


def lire_meta(d_donnees):
    try:
        with open(_meta_ch(d_donnees), encoding="utf-8") as fo:
            return json.load(fo)
    except Exception:  # noqa: BLE001
        return {}


def ecrire_meta(d_donnees, meta):
    with open(_meta_ch(d_donnees), "w", encoding="utf-8") as fo:
        json.dump(meta, fo, ensure_ascii=False, indent=1)


def copier_annexes(d_donnees, src, dst):
    a, b = _stem(src), _stem(dst)
    for ch, rel in annexes(d_donnees, src):
        if os.path.isdir(ch):
            cible = os.path.join(os.path.dirname(ch), b)
            shutil.copytree(ch, cible, dirs_exist_ok=True)
        else:
            cible = os.path.join(os.path.dirname(ch), b + os.path.splitext(ch)[1])
            shutil.copy2(ch, cible)


def deplacer_annexes(d_donnees, src, dst):
    a, b = _stem(src), _stem(dst)
    for ch, rel in annexes(d_donnees, src):
        cible = os.path.join(os.path.dirname(ch), b) if os.path.isdir(ch) else \
            os.path.join(os.path.dirname(ch), b + os.path.splitext(ch)[1])
        if not os.path.exists(cible):
            shutil.move(ch, cible)


def supprimer_annexes(d_donnees, nom):
    for ch, _ in annexes(d_donnees, nom):
        shutil.rmtree(ch) if os.path.isdir(ch) else os.remove(ch)


def executions(d_res):
    """Liste des exécutions (récentes d'abord) avec état et configuration."""
    out = []
    if not os.path.isdir(d_res):
        return out
    for d in os.listdir(d_res):
        dd = os.path.join(d_res, d)
        if not os.path.isdir(dd):
            continue
        try:
            e = json.load(open(os.path.join(dd, "etat.json"), encoding="utf-8"))
        except Exception:  # noqa: BLE001
            e = {}
        try:
            c = json.load(open(os.path.join(dd, "config.json"), encoding="utf-8"))
        except Exception:  # noqa: BLE001
            c = {}
        out.append({"nom": d, "mtime": os.path.getmtime(dd), "etat": e, "cfg": c,
                    "instance": os.path.basename(c.get("instance", ""))})
    return sorted(out, key=lambda x: x["mtime"], reverse=True)


def renommer_dans_executions(d_res, ancien, nouveau, d_donnees):
    for x in executions(d_res):
        if x["instance"] == ancien:
            ch = os.path.join(d_res, x["nom"], "config.json")
            c = x["cfg"]
            c["instance"] = os.path.join(d_donnees, nouveau)
            with open(ch, "w", encoding="utf-8") as fo:
                json.dump(c, fo, ensure_ascii=False, indent=1)


@st.cache_data(show_spinner=False, max_entries=64)
def resume(chemin, mtime, lang):
    """Résumé et validation d'une instance (mis en cache tant que le fichier ne change pas)."""
    from app_valid import valider_instance
    f = pd.read_excel(chemin, sheet_name=None)
    g = lambda s, c: f[s][c].dropna().astype(str).nunique() if s in f and c in f[s] else 0  # noqa: E731
    n_err, n_av, details = valider_instance(f)
    return {"sites": g("site_parameters", "site"), "activites": len(f["assembly_params"][["site", "activity"]]
                                                                     .drop_duplicates())
            if "assembly_params" in f else 0,
            "modules": int(f["req_modules"]["quantity"].sum()) if "req_modules" in f else 0,
            "feuilles": len(f), "err": n_err, "av": n_av, "details": details}


def _date(ts):
    d = datetime.fromtimestamp(ts)
    return d.strftime("%m/%d/%Y %I:%M %p") if langue() == "en" else d.strftime("%d/%m/%Y %H:%M")


def _nom_valide(n):
    n = n.strip().replace(".xlsx", "")
    return n and not any(c in n for c in '\\/:*?"<>|')


# --------------------------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------------------------
def _zip_modele(D, n, meta):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(D, n), n)
        for ch, rel in annexes(D, n):
            if os.path.isdir(ch):
                for r_, _, fs in os.walk(ch):
                    for fn in fs:
                        p = os.path.join(r_, fn)
                        z.write(p, rel + "/" + os.path.relpath(p, ch).replace(os.sep, "/"))
            else:
                z.write(ch, rel)
        z.writestr("modele.json", json.dumps(meta.get(n, {}), ensure_ascii=False))
    return buf.getvalue()


def _etat(r):
    if r["err"]:
        return "⛔", tr("{n} erreur(s) dans les données", n=r["err"]), "#b42318"
    if r["av"]:
        return "⚠️", tr("{n} avertissement(s)", n=r["av"]), "#9a6700"
    return "✅", tr("Données valides"), "#1a7f37"


def page_modeles(ctx):
    D, D_RES, PLEIN, excel_bytes, MODELES, STATUTS = (ctx[k] for k in ("D_DONNEES", "D_RES", "PLEIN",
                                                                         "excel_bytes", "MODELES", "STATUTS"))
    st.markdown(CSS, unsafe_allow_html=True)
    noms = sorted(os.path.basename(f) for f in glob.glob(os.path.join(D, "*.xlsx"))
                  if not os.path.basename(f).startswith("~$"))
    meta = lire_meta(D)
    runs = executions(D_RES)
    ouvert = st.session_state.get("instance")
    sels = [n for n in st.session_state.get("lib_sels", []) if n in noms]
    if "lib_sels" not in st.session_state and ouvert in noms:
        sels = [ouvert]
    st.session_state["lib_sels"] = sels

    gauche, droite = st.columns([3.4, 1.1])
    with gauche:
        st.header(tr("Modèles"))
        st.caption(tr("Chaque instance de données est un modèle : ouvrez-en un pour le modifier (BUILD), le "
                      "calculer (EXPLORE) et analyser ses résultats (ANALYZE). Sélectionnez un ou plusieurs "
                      "modèles, puis utilisez la barre d'actions."))
        barre = st.container()
        zone = st.container()
        # ---------------- recherche, tri, vue ----------------
        c1, _, c2, c3 = st.columns([2.2, 0.6, 1.3, 1.1])
        q = c1.text_input(tr("Rechercher par nom"), key="lib_q", placeholder="🔍 " + tr("Rechercher par nom"),
                          label_visibility="collapsed")
        tri = choix_memo(c2.selectbox, tr("Tri"), ["Modèles récents", "Nom (A → Z)", "Plus anciens"], "lib_tri",
                         label_visibility="collapsed", format_func=tr)
        vue = choix_memo(c3.radio, tr("Vue"), ["cartes", "liste"], "lib_vue", horizontal=True,
                         label_visibility="collapsed",
                         format_func=lambda v: "▦ " + tr("Cartes") if v == "cartes" else "☰ " + tr("Liste"))
        liste = [n for n in noms if q.lower() in n.lower() or q.lower() in meta.get(n, {}).get("description",
                                                                                               "").lower()]
        mt = {n: os.path.getmtime(os.path.join(D, n)) for n in noms}
        if tri == "Modèles récents":
            liste.sort(key=lambda n: -mt[n])
        elif tri == "Plus anciens":
            liste.sort(key=lambda n: mt[n])
        else:
            liste.sort(key=str.lower)
        res = {}
        for n in noms:
            try:
                res[n] = resume(os.path.join(D, n), mt[n], langue())
            except Exception as e:  # noqa: BLE001
                res[n] = {"sites": 0, "activites": 0, "modules": 0, "feuilles": 0, "err": 1, "av": 0,
                          "details": [("—", "error", str(e))]}
        if not liste:
            st.info(tr("Aucun modèle ne correspond à la recherche."))

        if vue == "liste" and liste:
            ver = st.session_state.get("lib_ver", 0)
            tout = st.checkbox(tr("Tout sélectionner"), key="lib_tout_%d" % ver)
            df = pd.DataFrame({
                "sel": [tout or n in sels for n in liste],
                "etat": [_etat(res[n])[0] for n in liste],
                "nom": [_stem(n) + ("   · " + tr("OUVERT") if n == ouvert else "") for n in liste],
                "chemin": ["donnees/" + n for n in liste],
                "maj": [_date(mt[n]) for n in liste],
                "sites": [res[n]["sites"] for n in liste],
                "runs": [len([x for x in runs if x["instance"] == n]) for n in liste],
            })
            ed = st.data_editor(
                df, hide_index=True, key="lib_tab_%d_%s" % (ver, langue()), disabled=["etat", "nom", "chemin", "maj",
                                                                                       "sites", "runs"],
                column_config={"sel": st.column_config.CheckboxColumn("", width="small"),
                               "etat": st.column_config.TextColumn("", width="small"),
                               "nom": st.column_config.TextColumn(tr("NOM"), width="medium"),
                               "chemin": st.column_config.TextColumn(tr("CHEMIN")),
                               "maj": st.column_config.TextColumn(tr("DERNIÈRE MODIFICATION")),
                               "sites": st.column_config.NumberColumn(tr("SITES"), width="small"),
                               "runs": st.column_config.NumberColumn(tr("EXÉCUTIONS"), width="small")},
                **PLEIN)
            sels = [n for n, s_ in zip(liste, ed["sel"]) if s_] + [n for n in sels if n not in liste]
            st.session_state["lib_sels"] = sels
            st.caption(tr("Icône d'état : ✅ données valides · ⚠️ avertissements · ⛔ erreurs (détail avec « Valider "
                          "les données »)."))
            o1, _ = st.columns([1.3, 4])
            if o1.button("📂 " + tr("Ouvrir la sélection"), disabled=len(sels) != 1, key="lib_open_l",
                         help=tr("Sélectionnez un seul modèle."), **PLEIN):
                ouvrir(sels[0], runs)
                st.rerun()
        else:
            for i in range(0, len(liste), 3):
                cols = st.columns(3)
                for c, n in zip(cols, liste[i:i + 3]):
                    r = res[n]
                    ic, etat, coul = _etat(r)
                    rr = [x for x in runs if x["instance"] == n]
                    if rr:
                        s_ = rr[0]["etat"].get("statut")
                        d_run = tr("{k} exécution(s) · dernière : {s}", k=len(rr), s=tr(STATUTS.get(s_, s_ or "?")))
                    else:
                        d_run = tr("Aucune exécution")
                    an = dict((rel.split("/")[0], 1) for _, rel in annexes(D, n))
                    badges = [b_ for k_, b_ in (("coordonnees", "📍 " + tr("coordonnées")), ("bim", "🏗️ BIM"),
                                                 ("routes", "🛣️ " + tr("tracés OSRM"))) if k_ in an]
                    desc = meta.get(n, {}).get("description") or tr(
                        "Modèle GA-SSGS · {s} sites · {a} activités · {m} modules", s=r["sites"], a=r["activites"],
                        m=r["modules"])
                    marque = '<span class="lib-sel">%s</span>' % tr("OUVERT") if n == ouvert else ""
                    with c.container(border=True):
                        st.markdown(
                            '<div class="lib-carte"><img src="%s"><div><div class="lib-nom">%s%s</div>'
                            '<div class="lib-desc">%s</div></div></div>'
                            '<div class="lib-meta"><span class="lib-etat" style="color:%s">%s %s</span><br>'
                            '%s : donnees/%s<br>%s<br>%s<br>%s</div><div class="lib-badges">%s</div>' % (
                                ICONE, _stem(n), marque, desc, coul, ic, etat, tr("Chemin"), n,
                                tr("Dernière mise à jour"), _date(mt[n]), d_run, " · ".join(badges) or "&nbsp;"),
                            unsafe_allow_html=True)
                        # boutons empilés : Streamlit 1.40 interdit des colonnes à ce niveau d'imbrication
                        dedans = n in sels
                        if st.button(("☑ " + tr("Sélectionné")) if dedans else ("☐ " + tr("Sélectionner")),
                                     key="lib_s_%s" % n, type="primary" if dedans else "secondary", **PLEIN):
                            st.session_state["lib_sels"] = [x for x in sels if x != n] if dedans else sels + [n]
                            st.session_state["lib_ver"] = st.session_state.get("lib_ver", 0) + 1
                            st.rerun()
                        if st.button("📂 " + tr("Ouvrir"), key="lib_o_%s" % n, **PLEIN):
                            ouvrir(n, runs)
                            st.rerun()

        # ---------------- barre d'actions (sur la sélection) ----------------
        un = sels[0] if len(sels) == 1 else None
        with barre:
            b = st.columns([1.25, 1.35, 1.1, 1.2, 1.35, 1.3, 1.05, 1.5])
            with b[0].popover("＋ " + tr("Nouveau"), **PLEIN):
                st.markdown("**" + tr("Nouveau modèle") + "**")
                n_nom = st.text_input(tr("Nom"), key="lib_new_nom")
                n_desc = st.text_input(tr("Description"), key="lib_new_desc")
                ref = sels[0] if sels else (ouvert if ouvert in noms else None)
                gab = st.selectbox(tr("À partir de"), noms, index=noms.index(ref) if ref in noms else 0,
                                   key="lib_new_gab")
                vide = st.checkbox(tr("Tables vides (garder seulement la structure des feuilles)"),
                                   key="lib_new_vide")
                if st.button(tr("Créer le modèle"), type="primary", key="lib_new_ok"):
                    cible = n_nom.strip().replace(".xlsx", "") + ".xlsx"
                    if not _nom_valide(n_nom):
                        st.error(tr("Nom invalide."))
                    elif cible in noms:
                        st.error(tr("Ce nom existe déjà."))
                    else:
                        f = pd.read_excel(os.path.join(D, gab), sheet_name=None)
                        if vide:
                            f = {k: v.iloc[0:0] for k, v in f.items()}
                        with open(os.path.join(D, cible), "wb") as fo:
                            fo.write(excel_bytes(f))
                        if not vide:
                            copier_annexes(D, gab, cible)
                        meta[cible] = {"description": n_desc, "cree": datetime.now().isoformat(timespec="minutes"),
                                       "origine": gab}
                        ecrire_meta(D, meta)
                        _choisir([cible])
            with b[1].popover(tr("Renommer"), disabled=un is None, **PLEIN):
                st.markdown("**" + tr("Renommer « {n} »", n=_stem(un or "")) + "**")
                r_nom = st.text_input(tr("Nouveau nom"), _stem(un or ""), key="lib_ren_nom_%s" % un)
                r_desc = st.text_input(tr("Description"), meta.get(un, {}).get("description", ""),
                                       key="lib_ren_desc_%s" % un)
                if st.button(tr("Appliquer"), type="primary", key="lib_ren_ok"):
                    cible = r_nom.strip().replace(".xlsx", "") + ".xlsx"
                    if not _nom_valide(r_nom):
                        st.error(tr("Nom invalide."))
                    elif cible != un and cible in noms:
                        st.error(tr("Ce nom existe déjà."))
                    else:
                        if cible != un:
                            os.rename(os.path.join(D, un), os.path.join(D, cible))
                            deplacer_annexes(D, un, cible)
                            renommer_dans_executions(D_RES, un, cible, D)
                            meta[cible] = meta.pop(un, {})
                            if ouvert == un:
                                st.session_state["_instance_suivante"] = cible
                                st.session_state["_inst_chargee"] = None
                        meta.setdefault(cible, {})["description"] = r_desc
                        ecrire_meta(D, meta)
                        _choisir([cible])
            if b[2].button(tr("Dupliquer"), disabled=not sels, key="lib_dup", **PLEIN):
                nouveaux = []
                for n in sels:
                    base, k = _stem(n), 2
                    while "%s_copie%d.xlsx" % (base, k) in noms + nouveaux:
                        k += 1
                    cible = "%s_copie%d.xlsx" % (base, k)
                    shutil.copy2(os.path.join(D, n), os.path.join(D, cible))
                    copier_annexes(D, n, cible)
                    meta[cible] = dict(meta.get(n, {}), cree=datetime.now().isoformat(timespec="minutes"), origine=n)
                    nouveaux.append(cible)
                ecrire_meta(D, meta)
                _choisir(nouveaux)
            if un:
                with open(os.path.join(D, un), "rb") as fo:
                    b[3].download_button(tr("Télécharger"), fo.read(), file_name=un, key="lib_dl",
                                         help=tr("Télécharger le fichier Excel du modèle."), **PLEIN)
            elif sels:
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                    for n in sels:
                        z.write(os.path.join(D, n), n)
                b[3].download_button(tr("Télécharger"), buf.getvalue(), file_name="modeles.zip", key="lib_dl",
                                     help=tr("Télécharger les fichiers Excel des modèles sélectionnés (.zip)."),
                                     **PLEIN)
            else:
                b[3].button(tr("Télécharger"), disabled=True, key="lib_dl_off", **PLEIN)
            with b[4].popover(tr("Supprimer"), disabled=not sels, **PLEIN):
                st.markdown("**" + tr("Supprimer {k} modèle(s) ?", k=len(sels)) + "**")
                st.markdown("\n".join("* " + _stem(n) for n in sels))
                st.caption(tr("Les fichiers Excel et leurs données liées (coordonnées, maquettes BIM, tracés "
                              "routiers) seront supprimés définitivement. Les exécutions déjà calculées sont "
                              "conservées."))
                ok = st.checkbox(tr("Je confirme la suppression"), key="lib_del_conf_%s" % "|".join(sels))
                if st.button(tr("Supprimer définitivement"), disabled=not ok, key="lib_del_ok"):
                    for n in sels:
                        os.remove(os.path.join(D, n))
                        supprimer_annexes(D, n)
                        meta.pop(n, None)
                        if ouvert == n:
                            st.session_state["_inst_chargee"] = None
                            st.session_state.pop("instance", None)
                    ecrire_meta(D, meta)
                    _choisir([])
            with b[5].popover(tr("Importer"), **PLEIN):
                st.markdown("**" + tr("Importer un modèle") + "**")
                st.caption(tr("Fichier Excel d'instance (.xlsx) ou archive exportée par cet outil (.zip, avec "
                              "coordonnées, maquettes BIM et tracés)."))
                up = st.file_uploader(tr("Fichier"), type=["xlsx", "zip"], key="lib_imp")
                if up is not None and st.button(tr("Importer"), type="primary", key="lib_imp_ok"):
                    try:
                        _choisir([importer(D, up, noms, meta)])
                    except ValueError as e:
                        st.error(tr("Import impossible : {e}", e=e))
            if un:
                b[6].download_button(tr("Exporter"), _zip_modele(D, un, meta), file_name=_stem(un) + ".zip",
                                     key="lib_exp", help=tr("Archive .zip : modèle, coordonnées, maquettes BIM et "
                                                            "tracés routiers (réimportable)."), **PLEIN)
            elif sels:
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                    for n in sels:
                        z.writestr(_stem(n) + ".zip", _zip_modele(D, n, meta))
                b[6].download_button(tr("Exporter"), buf.getvalue(), file_name="modeles_export.zip", key="lib_exp",
                                     help=tr("Une archive réimportable par modèle sélectionné."), **PLEIN)
            else:
                b[6].button(tr("Exporter"), disabled=True, key="lib_exp_off", **PLEIN)
            valider = b[7].button("✔ " + tr("Valider les données"), disabled=not sels, key="lib_val", **PLEIN)
            st.caption(tr("Sélection : {s}", s=", ".join(_stem(n) for n in sels) if sels else tr("aucune")))

        if valider:
            with zone:
                for n in sels:
                    r = res[n]
                    with st.container(border=True):
                        st.markdown("**" + tr("Validation des données de « {n} »", n=_stem(n)) + "**")
                        if not r["details"]:
                            st.success(tr("Aucun problème détecté dans les {n} feuilles.", n=r["feuilles"]))
                        for feuille, niveau, msg in r["details"][:30]:
                            (st.error if niveau == "error" else st.warning)("**%s** · %s" % (feuille, msg))
                        if len(r["details"]) > 30:
                            st.caption(tr("… et {n} autre(s).", n=len(r["details"]) - 30))

    with droite:
        file_executions(D_RES, STATUTS, MODELES, sels)


def _choisir(liste):
    st.session_state["lib_sels"] = list(liste)
    st.session_state["lib_ver"] = st.session_state.get("lib_ver", 0) + 1
    st.rerun()


def importer(D, up, noms, meta):
    """Importe un .xlsx ou une archive .zip exportée ; renvoie le nom du modèle créé."""
    if up.name.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(up.getvalue())) as z:
            xl = [n for n in z.namelist() if n.lower().endswith(".xlsx") and "/" not in n]
            if not xl:
                raise ValueError(tr("aucun fichier .xlsx à la racine de l'archive"))
            nom = xl[0]
            if nom in noms:
                raise ValueError(tr("un modèle « {n} » existe déjà", n=_stem(nom)))
            for n in z.namelist():
                if n.endswith("/") or ".." in n or n.startswith("/") or "\\" in n:
                    continue
                if n == nom or n.split("/")[0] in ("coordonnees", "routes", "bim", "design"):
                    ch = os.path.join(D, *n.split("/"))
                    os.makedirs(os.path.dirname(ch), exist_ok=True)
                    with open(ch, "wb") as fo:
                        fo.write(z.read(n))
            if "modele.json" in z.namelist():
                meta[nom] = json.loads(z.read("modele.json").decode("utf-8"))
    else:
        nom = os.path.basename(up.name)
        if nom in noms:
            raise ValueError(tr("un modèle « {n} » existe déjà", n=_stem(nom)))
        try:
            pd.read_excel(io.BytesIO(up.getvalue()), sheet_name=None)
        except Exception as e:  # noqa: BLE001
            raise ValueError(str(e))
        with open(os.path.join(D, nom), "wb") as fo:
            fo.write(up.getvalue())
    meta.setdefault(nom, {}).setdefault("cree", datetime.now().isoformat(timespec="minutes"))
    ecrire_meta(D, meta)
    return nom


def ouvrir(n, runs=None):
    """Charge le modèle n dans BUILD / EXPLORE / ANALYZE."""
    st.session_state["_instance_suivante"] = n
    st.session_state["_inst_chargee"] = None
    st.session_state["lib_sels"] = [n]
    st.session_state["lib_ver"] = st.session_state.get("lib_ver", 0) + 1
    rr = [x for x in (runs or []) if x["instance"] == n]
    if rr:
        st.session_state["execution"] = rr[0]["nom"]
    st.session_state["_page"] = "build_tables"


@st.fragment(run_every=5)
def file_executions(D_RES, STATUTS, MODELES, sels):
    st.markdown("**" + tr("File des exécutions") + "**")
    seul = st.toggle(tr("Seulement les modèles sélectionnés"), key="lib_q_seul") if hasattr(st, "toggle") else False
    runs = executions(D_RES)
    if seul and sels:
        runs = [x for x in runs if x["instance"] in sels]
    if not runs:
        st.markdown('<div class="lib-vide">%s</div>' % tr("Aucune exécution récente."), unsafe_allow_html=True)
        return
    ico = {"en_cours": "⏳", "termine": "✅", "arrete": "⏹️", "erreur": "⛔"}
    for x in runs[:12]:
        e, c = x["etat"], x["cfg"]
        s_ = e.get("statut")
        var = MODELES.get(os.path.basename(c.get("modele", "")), {}).get("nom", os.path.basename(c.get("modele", "")))
        st.markdown('<div class="lib-file">%s <b>%s</b><br>%s · %s<br><span style="color:#6b7685">%s · %s</span>'
                    '</div>' % (ico.get(s_, "•"), x["nom"], _stem(x["instance"]) or "?",
                                tr(STATUTS.get(s_, s_ or "?")), tr(var) if var else "",
                                _date(x["mtime"])), unsafe_allow_html=True)
        if s_ == "en_cours":
            st.progress(float(e.get("avancement", 0) or 0))
