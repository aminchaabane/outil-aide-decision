# -*- coding: utf-8 -*-
"""Rapport exportable en un clic : Word (.docx) et page HTML imprimable en PDF.

Contenu : paramètres de l'exécution, plan de base (durée, coût, postes), pertes par perturbation avec
intervalles de confiance, classement de résilience, distribution Monte-Carlo s'il y a lieu, conclusions
générées et hypothèses à valider. Les figures du Word sont dessinées avec Pillow (pas de dépendance
graphique supplémentaire) ; celles du HTML sont des graphiques plotly interactifs.
"""
import base64
import html
import io
import json
import os
import re
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st

from i18n import tr, langue
from lancement import ic95

C_SANS, C_AVEC, C_BASE = "#f47230", "#257de0", "#8c8c8c"


# ----------------------------------------------------------------------------
# Données
# ----------------------------------------------------------------------------
def donnees_rapport(d_res, run, d_donnees, crit="T", seuil_abs=1.0, seuil_adapt=50.0):
    import resilience as R
    x = pd.read_excel(os.path.join(d_res, run, "resultats.xlsx"), sheet_name=None)
    cfg = json.load(open(os.path.join(d_res, run, "config.json"), encoding="utf-8"))
    res = x["Resultats"]
    base = res[res["Plan"] == "base"]
    out = {"run": run, "cfg": cfg, "x": x, "res": res, "crit": crit,
           "T0": base["T_global_max"].mean(), "C0": base["C_total"].mean(), "n_graines": base["Graine"].nunique()}
    postes = {}
    for k, lab in R.POSTES:
        if k in base:
            postes[tr(lab)] = float(base[k].mean())
    out["postes"] = postes
    dl = {}
    try:
        ch = cfg.get("instance", "")
        ch = ch if os.path.exists(ch) else os.path.join(d_donnees, os.path.basename(ch))
        sp = pd.read_excel(ch, sheet_name="site_parameters")
        dl = dict(zip(sp["site"].astype(str), pd.to_numeric(sp["deadline"], errors="coerce")))
    except Exception:  # noqa: BLE001
        pass
    ind = R.indicateurs(res, crit, seuil_abs, seuil_adapt, dl) if (res["Plan"] != "base").any() else pd.DataFrame()
    agg = R.agreger(ind) if not ind.empty else pd.DataFrame()
    out["ind"], out["agg"] = ind, agg
    if not agg.empty:
        fins = [c[4:] for c in res.columns if c.startswith("Fin_")]
        sites_moy = pd.Series({s: agg[f"d_{s}_sans"].mean() for s in fins if f"d_{s}_sans" in agg})
        postes_moy = pd.Series({k: agg[f"dp_{k}_sans"].mean() for k, _ in R.POSTES if f"dp_{k}_sans" in agg})
        out["conclusions"] = R.conclusions(agg, crit, seuil_abs, seuil_adapt, ind, cfg, sites_moy, postes_moy)
    else:
        out["conclusions"] = []
    return out


def hypotheses(cfg, x):
    H = [tr("Le modèle GA-SSGS de Y. Hamouda est utilisé sans modification ; les perturbations sont appliquées aux "
            "données lues par sa fonction read_excel_data."),
         tr("Sans replanification = le plan existant (mêmes priorités) est redécodé sur les données perturbées ; avec "
            "replanification = nouvelle optimisation par le GA.")]
    if cfg.get("t_replanif"):
        H.append(tr("Replanification à t = {t} : les activités de montage commencées avant t gardent leur mode et leur "
                    "date ; la production et le transport déjà engagés ne sont pas figés explicitement (ils suivent "
                    "le montage). À valider avec Y. Hamouda.", t=cfg["t_replanif"]))
    else:
        H.append(tr("Replanification dès la période 1 : information parfaite sur la perturbation (borne optimiste de "
                    "la valeur de la replanification)."))
    sc = x.get("Scenarios")
    if sc is not None and not sc.empty and sc["scenario"].astype(str).str.startswith("MC_").any():
        H.append(tr("Scénarios Monte-Carlo : types de perturbation tirés du corpus (Yang et al., 2021 ; Wuni et al., "
                    "2020 ; Nesarnobari et al., 2024) ; probabilités et ampleurs = hypothèses de départ à calibrer."))
    H.append(tr("Calendrier de livraisons des matières : celui de la feuille initial_nonrenewable de l'instance."))
    n = len(cfg.get("graines", []))
    if n < 3:
        H.append(tr("{n} graine(s) seulement : les intervalles de confiance ne sont pas disponibles ou peu fiables.", n=n))
    return H


def tableau_pertes(d):
    """Écarts au plan de base par scénario, avec IC 95 % entre graines."""
    agg, ind = d["agg"], d["ind"]
    if agg.empty:
        return pd.DataFrame()
    lignes = []
    for _, r in agg.iterrows():
        g = ind[ind["Scenario"] == r["Scenario"]]
        lignes.append({tr("Scénario"): r["Scenario"], tr("Graines"): int(r["n"]),
                       tr("Perte sans replanif. (%)"): r["perte_sans"], "± IC95 (s)": ic95(g["perte_sans"]),
                       tr("Perte avec replanif. (%)"): r["perte_avec"], "± IC95 (a)": ic95(g["perte_avec"]),
                       tr("Récupération (%)"): r["recuperation"], tr("Classe"): tr(r["classe"])})
    return pd.DataFrame(lignes)


def _f(v, d=1, signe=False):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    s = f"{v:+.{d}f}" if signe else f"{v:.{d}f}"
    return s if langue() == "en" else s.replace(".", ",")


def _money(v):
    return f"${v:,.0f}" if langue() == "en" else f"{v:,.0f} $".replace(",", " ")


def _sans_md(t):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", t)


# ----------------------------------------------------------------------------
# Figures Pillow (pour le Word)
# ----------------------------------------------------------------------------
def _police(taille):
    from PIL import ImageFont
    for nom in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(nom, taille)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=taille)
    except TypeError:
        return ImageFont.load_default()


def figure_barres(cats, series, titre, unite="%"):
    """Barres horizontales groupées ; series = [(nom, valeurs, couleur)]. Renvoie un PNG (bytes)."""
    from PIL import Image, ImageDraw
    k = 2  # suréchantillonnage
    W, hb, gap = 1000 * k, 16 * k, 10 * k
    ns = len(series)
    H = (70 + 40) * k + len(cats) * (ns * hb + gap) + 20 * k
    im = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(im)
    f_t, f_n = _police(18 * k), _police(13 * k)
    dr.text((10 * k, 8 * k), titre, fill="#252423", font=f_t)
    x0 = 300 * k
    vals = [v for _, vs, _ in series for v in vs if v is not None and np.isfinite(v)]
    vmin, vmax = min([0.0] + vals), max([0.0] + vals) or 1.0
    larg = W - x0 - 90 * k
    sx = lambda v: x0 + (v - vmin) / ((vmax - vmin) or 1) * larg
    y = 70 * k
    for i, (nom, _, col) in enumerate(series):  # légende
        lx = 10 * k + i * 300 * k
        dr.rectangle([lx, 40 * k, lx + 14 * k, 54 * k], fill=col)
        dr.text((lx + 20 * k, 39 * k), nom, fill="#605e5c", font=f_n)
    dr.line([sx(0), y - 4 * k, sx(0), H - 30 * k], fill="#c8c6c4", width=k)
    for j, c in enumerate(cats):
        dr.text((10 * k, y + (ns * hb) / 2 - 8 * k), str(c)[:34], fill="#252423", font=f_n)
        for i, (_, vs, col) in enumerate(series):
            v = vs[j]
            if v is None or not np.isfinite(v):
                continue
            a, b = sorted((sx(0), sx(v)))
            dr.rectangle([a, y + i * hb + 2 * k, max(b, a + k), y + (i + 1) * hb - 2 * k], fill=col)
            dr.text((max(a, b) + 6 * k, y + i * hb), _f(v, 1, True) + " " + unite,
                    fill="#605e5c", font=f_n)
        y += ns * hb + gap
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def figure_histo(valeurs, titre):
    from PIL import Image, ImageDraw
    v = np.asarray([x for x in valeurs if np.isfinite(x)], dtype=float)
    k = 2
    W, H = 1000 * k, 360 * k
    im = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(im)
    dr.text((10 * k, 8 * k), titre, fill="#252423", font=_police(18 * k))
    if len(v) == 0:
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()
    h, e = np.histogram(v, bins=min(20, max(5, len(v) // 2)))
    x0, y0, x1, y1 = 60 * k, 50 * k, W - 20 * k, H - 50 * k
    for i, n in enumerate(h):
        a = x0 + (x1 - x0) * i / len(h)
        b = x0 + (x1 - x0) * (i + 1) / len(h) - 2 * k
        dr.rectangle([a, y1 - (y1 - y0) * n / max(h.max(), 1), b, y1], fill=C_SANS)
    f_n = _police(13 * k)
    for i in (0, len(e) // 2, len(e) - 1):
        dr.text((x0 + (x1 - x0) * i / (len(e) - 1) - 20 * k, y1 + 8 * k), _f(e[i], 1) + " %", fill="#605e5c", font=f_n)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


# ----------------------------------------------------------------------------
# Word
# ----------------------------------------------------------------------------
def rapport_docx(d):
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    doc = Document()
    st_ = doc.styles["Normal"]
    st_.font.name, st_.font.size = "Calibri", Pt(10.5)
    cfg, run = d["cfg"], d["run"]
    doc.add_heading(tr("Rapport d'analyse de résilience"), 0)
    p = doc.add_paragraph()
    p.add_run(tr("Exécution : ")).bold = True
    p.add_run(run)
    p.add_run("\n" + tr("Instance : ")).bold = True
    p.add_run(os.path.basename(cfg.get("instance", "")))
    p.add_run("\n" + tr("Modèle : ")).bold = True
    p.add_run(os.path.basename(cfg.get("modele", "")))
    p.add_run("\n" + tr("Généré le : ")).bold = True
    p.add_run(datetime.now().strftime("%Y-%m-%d %H:%M"))

    doc.add_heading(tr("1. Paramètres du calcul"), 1)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Light Grid Accent 1"
    for k_, v in [(tr("Graines"), " ".join(map(str, cfg.get("graines", [])))),
                  (tr("Population × générations"), f"{cfg.get('population')} × {cfg.get('generations')}"),
                  (tr("Horizon"), cfg.get("horizon")), (tr("Replanification"), tr("oui") if cfg.get("replanification") else tr("non")),
                  (tr("Replanification à partir de t ="), cfg.get("t_replanif") or 1),
                  (tr("Modes de montage libres"), tr("oui") if cfg.get("modes_libres", True) else tr("non"))]:
        c = t.add_row().cells
        c[0].text, c[1].text = str(k_), str(v)

    doc.add_heading(tr("2. Plan de base"), 1)
    doc.add_paragraph(tr("Durée totale T = {t} périodes ; coût total C = {c} (moyenne sur {n} graine(s)).",
                         t=_f(d["T0"], 0), c=_money(d["C0"]), n=d["n_graines"]))
    if d["postes"]:
        t = doc.add_table(rows=1, cols=3)
        t.style = "Light Grid Accent 1"
        t.rows[0].cells[0].text, t.rows[0].cells[1].text, t.rows[0].cells[2].text = tr("Poste de coût"), tr("Montant"), "%"
        tot = sum(d["postes"].values()) or 1
        for k_, v in d["postes"].items():
            c = t.add_row().cells
            c[0].text, c[1].text, c[2].text = k_, _money(v), _f(100 * v / tot, 1) + " %"

    tp = tableau_pertes(d)
    if not tp.empty:
        nom_c = tr("durée") if d["crit"] == "T" else tr("coût")
        doc.add_heading(tr("3. Pertes par perturbation ({c})", c=nom_c), 1)
        doc.add_paragraph(tr("Écart au plan de base de même graine. ± = demi-largeur de l'intervalle de confiance à 95 % "
                             "entre graines (« — » avec une seule graine)."))
        t = doc.add_table(rows=1, cols=6)
        t.style = "Light Grid Accent 1"
        ent = [tr("Scénario"), tr("Graines"), tr("Sans replanif."), tr("Avec replanif."), tr("Récupération"), tr("Classe")]
        for i, e in enumerate(ent):
            t.rows[0].cells[i].text = e
        for _, r in tp.iterrows():
            c = t.add_row().cells
            vals = [r[tr("Scénario")], str(r[tr("Graines")]),
                    _f(r[tr("Perte sans replanif. (%)")], 1, True) + " %" + ("" if np.isnan(r["± IC95 (s)"]) else f" ± {_f(r['± IC95 (s)'])}"),
                    _f(r[tr("Perte avec replanif. (%)")], 1, True) + " %" + ("" if np.isnan(r["± IC95 (a)"]) else f" ± {_f(r['± IC95 (a)'])}"),
                    _f(r[tr("Récupération (%)")], 0) + " %", r[tr("Classe")]]
            for i, v in enumerate(vals):
                c[i].text = str(v)
        mc = tp[tp[tr("Scénario")].astype(str).str.startswith("MC_")]
        hors_mc = tp[~tp.index.isin(mc.index)].head(25)
        if not hors_mc.empty:
            png = figure_barres(hors_mc[tr("Scénario")].tolist(),
                                [(tr("sans replanification"), hors_mc[tr("Perte sans replanif. (%)")].tolist(), C_SANS),
                                 (tr("avec replanification"), hors_mc[tr("Perte avec replanif. (%)")].tolist(), C_AVEC)],
                                tr("Perte de {c} par perturbation (%)", c=nom_c))
            doc.add_picture(io.BytesIO(png), width=Cm(16))
        if len(mc) >= 3:
            doc.add_heading(tr("4. Distribution Monte-Carlo"), 1)
            v = mc[tr("Perte sans replanif. (%)")].astype(float).values
            doc.add_paragraph(tr("{n} tirages : perte médiane {p50} %, P90 {p90} %, P95 {p95} %, probabilité d'une "
                                 "perte > 5 % : {pr} %.", n=len(v), p50=_f(np.nanpercentile(v, 50)),
                                 p90=_f(np.nanpercentile(v, 90)), p95=_f(np.nanpercentile(v, 95)),
                                 pr=_f(100 * np.nanmean(v > 5), 0)))
            doc.add_picture(io.BytesIO(figure_histo(v, tr("Perte sans replanification sur les tirages (%)"))), width=Cm(16))

    doc.add_heading(tr("Conclusions"), 1)
    for c in d["conclusions"] or [tr("Pas de scénario de perturbation dans cette exécution.")]:
        doc.add_paragraph(_sans_md(c), style="List Bullet")
    doc.add_heading(tr("Hypothèses à valider"), 1)
    for h in hypotheses(d["cfg"], d["x"]):
        doc.add_paragraph(h, style="List Bullet")
    p = doc.add_paragraph(tr("Texte généré automatiquement par l'outil d'aide à la décision ; à vérifier et à nuancer "
                             "avant toute citation."))
    p.runs[0].font.color.rgb = RGBColor(0x60, 0x5E, 0x5C)
    p.runs[0].italic = True
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ----------------------------------------------------------------------------
# HTML (imprimable en PDF)
# ----------------------------------------------------------------------------
def rapport_html(d):
    cfg, run = d["cfg"], d["run"]
    e = html.escape
    L = [f"<h1>{e(tr("Rapport d'analyse de résilience"))}</h1>",
         f"<p class='meta'>{e(tr('Exécution : '))}<b>{e(run)}</b> · {e(tr('Instance : '))}"
         f"{e(os.path.basename(cfg.get('instance', '')))} · {e(datetime.now().strftime('%Y-%m-%d %H:%M'))}</p>",
         f"<h2>{e(tr('2. Plan de base'))}</h2><p>" + e(tr("Durée totale T = {t} périodes ; coût total C = {c} (moyenne "
                                                         "sur {n} graine(s)).", t=_f(d['T0'], 0), c=_money(d['C0']),
                                                         n=d['n_graines'])) + "</p>"]
    if d["postes"]:
        tot = sum(d["postes"].values()) or 1
        L.append("<table><tr><th>" + e(tr("Poste de coût")) + "</th><th>" + e(tr("Montant")) + "</th><th>%</th></tr>"
                 + "".join(f"<tr><td>{e(k)}</td><td class='n'>{e(_money(v))}</td><td class='n'>{_f(100 * v / tot)} %</td></tr>"
                           for k, v in d["postes"].items()) + "</table>")
    tp = tableau_pertes(d)
    if not tp.empty:
        nom_c = tr("durée") if d["crit"] == "T" else tr("coût")
        L.append(f"<h2>{e(tr('3. Pertes par perturbation ({c})', c=nom_c))}</h2>")
        rows = ""
        for _, r in tp.iterrows():
            ics = "" if np.isnan(r["± IC95 (s)"]) else f" ± {_f(r['± IC95 (s)'])}"
            ica = "" if np.isnan(r["± IC95 (a)"]) else f" ± {_f(r['± IC95 (a)'])}"
            rows += (f"<tr><td>{e(str(r[tr('Scénario')]))}</td><td class='n'>{r[tr('Graines')]}</td>"
                     f"<td class='n'>{_f(r[tr('Perte sans replanif. (%)')], 1, True)} %{ics}</td>"
                     f"<td class='n'>{_f(r[tr('Perte avec replanif. (%)')], 1, True)} %{ica}</td>"
                     f"<td class='n'>{_f(r[tr('Récupération (%)')], 0)} %</td><td>{e(r[tr('Classe')])}</td></tr>")
        L.append("<table><tr>" + "".join(f"<th>{e(x)}</th>" for x in [tr("Scénario"), tr("Graines"), tr("Sans replanif."),
                                                                     tr("Avec replanif."), tr("Récupération"), tr("Classe")])
                 + "</tr>" + rows + "</table>")
        hors_mc = tp[~tp[tr("Scénario")].astype(str).str.startswith("MC_")].head(25)
        if not hors_mc.empty:
            png = figure_barres(hors_mc[tr("Scénario")].tolist(),
                                [(tr("sans replanification"), hors_mc[tr("Perte sans replanif. (%)")].tolist(), C_SANS),
                                 (tr("avec replanification"), hors_mc[tr("Perte avec replanif. (%)")].tolist(), C_AVEC)],
                                tr("Perte de {c} par perturbation (%)", c=nom_c))
            L.append(f"<img src='data:image/png;base64,{base64.b64encode(png).decode()}'>")
    L.append(f"<h2>{e(tr('Conclusions'))}</h2><ul>" + "".join(
        "<li>" + re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", e(c)) + "</li>" for c in d["conclusions"]) + "</ul>")
    L.append(f"<h2>{e(tr('Hypothèses à valider'))}</h2><ul>" + "".join(f"<li>{e(h)}</li>" for h in hypotheses(cfg, d['x'])) + "</ul>")
    L.append("<p class='meta'><i>" + e(tr("Texte généré automatiquement par l'outil d'aide à la décision ; à vérifier "
                                          "et à nuancer avant toute citation.")) + "</i></p>")
    css = ("body{font-family:Segoe UI,Calibri,Arial,sans-serif;max-width:900px;margin:30px auto;color:#252423}"
           "h1{color:#1b2a41}h2{color:#24426b;border-bottom:1px solid #e1dfdd;padding-bottom:3px;margin-top:26px}"
           "table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #e1dfdd;padding:4px 8px}"
           "th{background:#f3f2f1;text-align:left}td.n{text-align:right}img{max-width:100%}.meta{color:#605e5c}"
           "@media print{body{margin:0}button{display:none}}")
    bouton = "<button onclick='window.print()'>🖨 " + e(tr("Imprimer / enregistrer en PDF")) + "</button>"
    return (f"<!DOCTYPE html><html lang='{langue()}'><head><meta charset='utf-8'><title>{e(run)}</title>"
            f"<style>{css}</style></head><body>{bouton}" + "".join(L) + "</body></html>")


def boutons_rapport(d_res, run, d_donnees, cle="rap"):
    """Deux boutons de téléchargement : Word et HTML imprimable en PDF."""
    try:
        d = donnees_rapport(d_res, run, d_donnees)
    except Exception as ex:  # noqa: BLE001
        st.error(tr("Rapport impossible pour cette exécution : {e}", e=ex))
        return
    try:
        st.download_button("📝 " + tr("Rapport Word (.docx)"), rapport_docx(d), file_name=f"rapport_{run}.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", key=cle + "_docx")
    except ImportError:
        st.caption(tr("Rapport Word indisponible : installez python-docx (pip install python-docx)."))
    st.download_button("🖨 " + tr("Rapport PDF (page à imprimer)"), rapport_html(d).encode("utf-8"),
                       file_name=f"rapport_{run}.html", mime="text/html", key=cle + "_html",
                       help=tr("Ouvrez le fichier dans un navigateur puis « Imprimer › Enregistrer en PDF »."))
