# -*- coding: utf-8 -*-
"""Import de scénarios de perturbation depuis un fichier Excel basé sur un modèle (template).

Le modèle contient :
  * « scenarios » : la feuille à remplir (une ligne = une perturbation), avec listes déroulantes et exemples ;
  * « Mode d'emploi » : description de chaque colonne ;
  * « Perturbations » : les 10 codes de perturbation, leur cible et le sens de l'ampleur ;
  * « Cibles » : les valeurs admises pour la cible, tirées du modèle (instance) ouvert.
L'import accepte les en-têtes en français ou en anglais et les libellés de perturbation à la place des codes.
"""
import io
import os
import unicodedata

import pandas as pd
import streamlit as st

from i18n import tr, langue

FEUILLE = "scenarios"
# en-têtes acceptés (minuscules, sans accents) → colonne interne
ALIAS = {
    "scenario": "scenario", "scenarios": "scenario", "nom": "scenario", "nom du scenario": "scenario",
    "scenario name": "scenario",
    "perturbation": "perturbation", "disruption": "perturbation", "type": "perturbation", "code": "perturbation",
    "target": "target", "cible": "target", "cibles": "target", "targets": "target",
    "site": "site", "sites": "site",
    "from_period": "from_period", "debut": "from_period", "start": "from_period", "debut de fenetre": "from_period",
    "window start": "from_period", "de": "from_period", "from": "from_period",
    "to_period": "to_period", "fin": "to_period", "end": "to_period", "fin de fenetre": "to_period",
    "window end": "to_period", "a": "to_period", "to": "to_period",
    "magnitude": "magnitude", "ampleur": "magnitude", "valeur": "magnitude", "value": "magnitude",
    "prob": "prob", "prob.": "prob", "probabilite": "prob", "probability": "prob",
}
EXEMPLES = [
    {"scenario": "EX1_retard_acier_20", "perturbation": "delivery_delay", "target": "{mat}", "site": None,
     "from_period": 81, "to_period": 81, "magnitude": 20, "prob": None},
    {"scenario": "EX2_retard_acier_20_tampon", "perturbation": "delivery_delay", "target": "{mat}", "site": None,
     "from_period": 81, "to_period": 81, "magnitude": 20, "prob": None},
    {"scenario": "EX2_retard_acier_20_tampon", "perturbation": "safety_stock", "target": "{mat}", "site": None,
     "from_period": None, "to_period": None, "magnitude": 2000, "prob": None},
    {"scenario": "EX3_usine_moins50pct", "perturbation": "prod_capacity_loss", "target": "{usi}", "site": None,
     "from_period": 1, "to_period": 60, "magnitude": 0.5, "prob": None},
    {"scenario": "EX4_trajets_plus50pct", "perturbation": "travel_time_increase", "target": None, "site": None,
     "from_period": 1, "to_period": None, "magnitude": 0.5, "prob": None},
]


def _cle(s):
    """Clé de comparaison : minuscules, sans accents ni espaces superflus."""
    return " ".join(unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().split())


def _alias(c):
    k = _cle(c)
    return ALIAS.get(k) or ALIAS.get(k.replace("_", " "))


def _colonnes():
    """(code, libellé FR, description FR) des colonnes du modèle."""
    return [
        ("scenario", "Scénario", "Nom du scénario. Plusieurs lignes au même nom se cumulent (ex. retard + stock "
                                 "tampon) et forment un seul scénario."),
        ("perturbation", "Perturbation", "Code de la perturbation (liste déroulante ; voir la feuille "
                                         "« Perturbations »)."),
        ("target", "Cible", "Ce qui est touché : matière, ressource d'usine ou de montage, véhicule ou site selon la "
                            "perturbation (feuille « Cibles »). Plusieurs cibles séparées par « ; ». Vide = toutes."),
        ("site", "Site", "Seulement pour site_crew_loss : site(s) touché(s), séparés par « ; »."),
        ("from_period", "Début", "Première période de la fenêtre de perturbation (entier ≥ 1). Vide = 1."),
        ("to_period", "Fin", "Dernière période de la fenêtre (entier). Vide = jusqu'à l'horizon."),
        ("magnitude", "Ampleur", "Intensité : périodes de retard, fraction perdue (0,5 = 50 %), unités de stock "
                                 "tampon… selon la perturbation (feuille « Perturbations »)."),
        ("prob", "Prob.", "Seulement pour delivery_random_delay : probabilité qu'une livraison soit retardée "
                          "(0 à 1)."),
    ]


def modele_excel(PERTURBATIONS, cibles_pour, L, COL_SCEN):
    """Classeur modèle (.xlsx) prêt à remplir, avec listes déroulantes et exemples adaptés à l'instance."""
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    rouge, gris = PatternFill("solid", fgColor="E40031"), PatternFill("solid", fgColor="F2F2F2")
    blanc_gras = Font(color="FFFFFF", bold=True)
    mat = (L.get("matieres") or ["acier"])[0]
    usi = ";".join(L.get("usine") or []) or None
    wb = Workbook()

    # 1. feuille à remplir
    ws = wb.active
    ws.title = FEUILLE
    cols = _colonnes()
    for j, (code, lib, desc) in enumerate(cols, start=1):
        c = ws.cell(row=1, column=j, value=code)
        c.fill, c.font = rouge, blanc_gras
        c.comment = Comment("%s : %s" % (tr(lib), tr(desc)), "outil")
        ws.column_dimensions[c.column_letter].width = 30 if code in ("scenario", "target") else 16
    for i, ex in enumerate(EXEMPLES, start=2):
        for j, code in enumerate(COL_SCEN, start=1):
            v = ex.get(code)
            if isinstance(v, str):
                v = v.replace("{mat}", mat).replace("{usi}", usi or "")
                v = v or None
            ws.cell(row=i, column=j, value=v)
    ws.freeze_panes = "A2"
    n_max = 1000
    codes = list(PERTURBATIONS)
    dv = DataValidation(type="list", formula1="=Perturbations!$A$2:$A$%d" % (len(codes) + 1), allow_blank=True,
                        showErrorMessage=True, errorTitle=tr("Perturbation inconnue"),
                        error=tr("Choisir un code dans la liste (feuille « Perturbations »)."))
    dv.add("B2:B%d" % n_max)
    ws.add_data_validation(dv)
    for col, lo, hi in (("E", 1, 100000), ("F", 1, 100000)):
        d = DataValidation(type="whole", operator="between", formula1=str(lo), formula2=str(hi), allow_blank=True,
                           showErrorMessage=True, error=tr("Période entière ≥ 1."))
        d.add("%s2:%s%d" % (col, col, n_max))
        ws.add_data_validation(d)
    d = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", allow_blank=True,
                       showErrorMessage=True, error=tr("Probabilité entre 0 et 1."))
    d.add("H2:H%d" % n_max)
    ws.add_data_validation(d)

    # 2. mode d'emploi
    wm = wb.create_sheet(tr("Mode d'emploi")[:31])
    wm["A1"] = tr("Importer des scénarios de perturbation")
    wm["A1"].font = Font(bold=True, size=14, color="E40031")
    lignes = [
        tr("1. Remplir la feuille « scenarios » : une ligne par perturbation. Les lignes d'exemple (EX…) peuvent "
           "être modifiées ou supprimées."),
        tr("2. Garder les en-têtes de la ligne 1 (codes en anglais ; les libellés français sont aussi acceptés)."),
        tr("3. Dans l'outil : BUILD › Scénarios de perturbation › Importer depuis Excel, puis choisir Remplacer ou "
           "Ajouter au tableau."),
        tr("Cibles proposées pour le modèle : {m}.", m=os.path.basename(L.get("_instance", "") or "") or "—"),
    ]
    for i, t in enumerate(lignes, start=3):
        wm.cell(row=i, column=1, value=t)
    r0 = len(lignes) + 4
    for j, h in enumerate([tr("Colonne"), tr("Libellé"), tr("Description")], start=1):
        c = wm.cell(row=r0, column=j, value=h)
        c.fill, c.font = rouge, blanc_gras
    for i, (code, lib, desc) in enumerate(cols, start=r0 + 1):
        wm.cell(row=i, column=1, value=code).font = Font(bold=True)
        wm.cell(row=i, column=2, value=tr(lib))
        wm.cell(row=i, column=3, value=tr(desc)).alignment = Alignment(wrap_text=True, vertical="top")
    wm.column_dimensions["A"].width, wm.column_dimensions["B"].width, wm.column_dimensions["C"].width = 16, 14, 100

    # 3. perturbations
    wp = wb.create_sheet("Perturbations")
    for j, h in enumerate(["code", tr("Perturbation"), tr("Cible"), tr("Ampleur"), tr("Effet")], start=1):
        c = wp.cell(row=1, column=j, value=h)
        c.fill, c.font = rouge, blanc_gras
    for i, (k, v) in enumerate(PERTURBATIONS.items(), start=2):
        wp.cell(row=i, column=1, value=k).font = Font(bold=True)
        for j, x in enumerate(v, start=2):
            wp.cell(row=i, column=j, value=tr(x)).alignment = Alignment(wrap_text=True, vertical="top")
    for col, w in zip("ABCDE", (24, 32, 26, 26, 90)):
        wp.column_dimensions[col].width = w

    # 4. cibles admises
    wc = wb.create_sheet(tr("Cibles")[:31])
    for j, k in enumerate(codes, start=1):
        c = wc.cell(row=1, column=j, value=k)
        c.fill, c.font = rouge, blanc_gras
        wc.column_dimensions[c.column_letter].width = 22
        for i, v in enumerate(cibles_pour(k, L), start=2):
            wc.cell(row=i, column=j, value=v).fill = gris if i % 2 else PatternFill()
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def lire_import(fichier, PERTURBATIONS, cibles_pour, L, COL_SCEN):
    """Lit un fichier importé. Retourne (df normalisable, erreurs bloquantes, avertissements)."""
    err, avert = [], []
    try:
        xl = pd.ExcelFile(fichier)
    except Exception as e:  # noqa: BLE001
        return None, [tr("Fichier illisible : {e}", e=str(e)[:200])], []
    feuille = next((s for s in xl.sheet_names if _cle(s) in ("scenarios", "scenario")), xl.sheet_names[0])
    df = xl.parse(feuille)
    df = df.dropna(how="all")
    ren, inconnues = {}, []
    for c in df.columns:
        k = _alias(c)
        if k and k not in ren.values():
            ren[c] = k
        elif not str(c).startswith("Unnamed"):
            inconnues.append(str(c))
    df = df.rename(columns=ren)[list(ren.values())]
    if inconnues:
        avert.append(tr("Colonnes ignorées : {c}.", c=", ".join(inconnues)))
    for c in ("scenario", "perturbation"):
        if c not in df:
            err.append(tr("Colonne obligatoire absente : « {c} ».", c=c))
    if err:
        return None, err, avert
    for c in COL_SCEN:
        if c not in df:
            df[c] = None
    df = df[COL_SCEN].copy()
    # libellés de perturbation (FR ou EN) → codes
    lib2code = {}
    for k, v in PERTURBATIONS.items():
        lib2code[_cle(k)] = k
        lib2code[_cle(v[0])] = k
        lib2code[_cle(tr(v[0]))] = k
    df["perturbation"] = [lib2code.get(_cle(x), x) if pd.notna(x) else x for x in df["perturbation"]]
    for i, r in df.iterrows():
        ligne = i + 2
        if pd.isna(r["scenario"]) or not str(r["scenario"]).strip():
            err.append(tr("Ligne {l} : nom de scénario manquant.", l=ligne))
        p = r["perturbation"]
        if pd.isna(p) or p not in PERTURBATIONS:
            err.append(tr("Ligne {l} : perturbation inconnue « {p} ».", l=ligne, p="" if pd.isna(p) else p))
            continue
        for c in ("from_period", "to_period", "magnitude", "prob"):
            v = r[c]
            if pd.notna(v) and pd.isna(pd.to_numeric(str(v).replace(",", "."), errors="coerce")):
                err.append(tr("Ligne {l} : « {c} » n'est pas un nombre ({v}).", l=ligne, c=c, v=v))
        fp = pd.to_numeric(str(r["from_period"]).replace(",", "."), errors="coerce")
        tp = pd.to_numeric(str(r["to_period"]).replace(",", "."), errors="coerce")
        if pd.notna(fp) and pd.notna(tp) and tp < fp:
            err.append(tr("Ligne {l} : la fin de fenêtre ({t}) précède le début ({f}).", l=ligne, t=tp, f=fp))
        if p in ("delivery_random_delay",) and pd.isna(r["prob"]):
            avert.append(tr("Ligne {l} : probabilité vide pour delivery_random_delay (0,5 par défaut).", l=ligne))
        if pd.isna(r["magnitude"]) and p != "travel_time_increase":
            avert.append(tr("Ligne {l} : ampleur vide.", l=ligne))
        opts = cibles_pour(p, L)
        t = r["target"]
        if pd.notna(t) and str(t).strip() not in ("", "*") and opts:
            bad = [x.strip() for x in str(t).split(";") if x.strip() and x.strip() not in opts]
            if bad:
                avert.append(tr("Ligne {l} : cible inconnue dans le modèle ouvert : {b}.", l=ligne, b=", ".join(bad)))
        if pd.notna(r["site"]) and str(r["site"]).strip():
            bad = [x.strip() for x in str(r["site"]).split(";") if x.strip() and x.strip() not in L.get("sites", [])]
            if bad:
                avert.append(tr("Ligne {l} : site inconnu : {b}.", l=ligne, b=", ".join(bad)))
    for c in ("from_period", "to_period", "magnitude", "prob"):
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ".", regex=False), errors="coerce")
    return df, err, avert


def bloc_import(ctx):
    """Expander « Importer depuis Excel » de la page Scénarios. Retourne le DataFrame à charger, ou None."""
    PERT, cibles_pour, L, COL_SCEN = ctx["PERTURBATIONS"], ctx["cibles_pour"], ctx["L"], ctx["COL_SCEN"]
    PLEIN = ctx["PLEIN"]
    with st.expander("📥 " + tr("Importer des scénarios depuis Excel (modèle à télécharger)"),
                     expanded=bool(st.session_state.get("scen_imp_ouvert"))):
        c1, c2 = st.columns([1, 2])
        c1.download_button("⬇️ " + tr("Télécharger le modèle Excel"),
                           modele_excel(PERT, cibles_pour, L, COL_SCEN),
                           file_name=tr("modele_scenarios") + ".xlsx", key="scen_tpl", **PLEIN,
                           help=tr("Classeur avec la feuille « scenarios » à remplir (listes déroulantes, exemples), "
                                   "un mode d'emploi, la liste des perturbations et les cibles du modèle ouvert."))
        c2.caption(tr("1. Téléchargez le modèle ; 2. remplissez la feuille « scenarios » (une ligne par "
                      "perturbation) ; 3. déposez le fichier ci-dessous et importez-le."))
        f = st.file_uploader(tr("Fichier de scénarios (.xlsx)"), type=["xlsx", "xls"], key="scen_upl_%d" % st.session_state.get("scen_upl_n", 0))
        if f is None:
            return None
        st.session_state["scen_imp_ouvert"] = True
        df, err, avert = lire_import(f, PERT, cibles_pour, L, COL_SCEN)
        for e in err[:15]:
            st.error(e)
        if len(err) > 15:
            st.error(tr("… et {n} autres erreurs.", n=len(err) - 15))
        for a in avert[:15]:
            st.warning(a)
        if df is None:
            return None
        st.caption(tr("{n} scénarios, {l} lignes lues dans « {f} ».", n=df["scenario"].nunique(), l=len(df),
                      f=f.name))
        st.dataframe(df, hide_index=True, **PLEIN, height=min(320, 38 + 35 * len(df)))
        d1, d2, d3 = st.columns([2, 2, 1])
        mode = d1.radio(tr("Mode d'import"), ["remplacer", "ajouter"], horizontal=True, key="scen_imp_mode",
                        format_func=lambda v: tr("Remplacer le tableau") if v == "remplacer"
                        else tr("Ajouter au tableau"))
        sauver = d2.checkbox(tr("Enregistrer aussi dans la bibliothèque"), value=True, key="scen_imp_sauver",
                             help=tr("Crée scenarios/<nom du fichier>.xlsx pour le retrouver au lancement."))
        if d3.button(tr("Importer"), type="primary", disabled=bool(err), key="scen_imp_go", **PLEIN):
            st.session_state["scen_imp_ouvert"] = False
            st.session_state["scen_upl_n"] = st.session_state.get("scen_upl_n", 0) + 1
            return {"df": df, "mode": mode, "nom": os.path.splitext(os.path.basename(f.name))[0] if sauver else None}
        if err:
            st.caption(tr("Corrigez les erreurs dans le fichier puis déposez-le à nouveau."))
    return None
