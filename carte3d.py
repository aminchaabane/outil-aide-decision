# -*- coding: utf-8 -*-
"""Vue 3D de la carte du réseau (pydeck, inclus avec Streamlit, compatible Python 3.8).

* icônes illustrées pour chaque type de nœud (usine, fournisseur d'acier ou de béton,
  chantier à venir / en cours / terminé) et pour les camions en route ;
* chaque chantier est un bâtiment 3D qui « monte » avec l'avancement du montage
  (part des activités terminées à la période affichée), dans une enveloppe transparente
  qui représente le bâtiment complet ;
* arcs de flux dont l'épaisseur suit les quantités livrées.
Les icônes sont des PNG du dossier icones/ (sources SVG dans icones/svg/).
"""
import base64
import math
import os
import unicodedata

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

from i18n import tr, langue

ICI = os.path.dirname(os.path.abspath(__file__))
D_ICONES = os.path.join(ICI, "icones")

COUL_ETAT = {"Pas commencé": [150, 150, 150], "En cours": [37, 125, 224],
             "Terminé à temps": [0, 138, 23], "Terminé en retard": [236, 70, 71], None: [37, 125, 224]}
ICONE_ETAT = {"Pas commencé": "chantier_a_venir", "En cours": "chantier_en_cours",
              "Terminé à temps": "chantier_termine", "Terminé en retard": "chantier_termine",
              None: "chantier_a_venir"}


@st.cache_data(show_spinner=False)
def _data_url(nom):
    with open(os.path.join(D_ICONES, nom + ".png"), "rb") as fo:
        return "data:image/png;base64," + base64.b64encode(fo.read()).decode()


def _icone(nom):
    return {"url": _data_url(nom), "width": 128, "height": 128, "anchorY": 120}


def _ascii(s):
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()


def icone_fournisseur(nom):
    n = _ascii(nom).lower()
    return "fournisseur_beton" if any(k in n for k in ("beton", "concrete", "ciment", "cement")) \
        else "fournisseur_acier"


def legende_html():
    items = [("usine", "Usine"), ("fournisseur_acier", "Fournisseur (acier, métal)"),
             ("fournisseur_beton", "Fournisseur (béton)"), ("chantier_a_venir", "Chantier à venir"),
             ("chantier_en_cours", "Chantier en cours"), ("chantier_termine", "Chantier terminé"),
             ("camion_charge", "Camion chargé"), ("camion_vide", "Camion à vide (retour)")]
    items = [(k, tr(v)) for k, v in items]
    cells = "".join(
        f'<span style="display:inline-flex;align-items:center;margin:0 14px 4px 0;font-size:0.85rem">'
        f'<img src="{_data_url(k)}" width="34" height="34" style="margin-right:4px">{lab}</span>'
        for k, lab in items)
    etats = "".join(
        f'<span style="display:inline-flex;align-items:center;margin-right:14px;font-size:0.85rem">'
        f'<span style="width:12px;height:12px;background:rgb({c[0]},{c[1]},{c[2]});display:inline-block;'
        f'margin-right:5px;border-radius:2px"></span>{tr(lab)}</span>'
        for lab, c in COUL_ETAT.items() if lab)
    return f'<div>{cells}</div><div style="margin-top:2px">{tr('Bâtiments 3D :')} {etats}</div>'


def _esp(txt):
    """Séparateur de milliers : espace en français, virgule en anglais."""
    return txt if langue() == "en" else txt.replace(",", " ")


def _metres(lat0, coord):
    """Étendue du réseau en mètres (pour dimensionner bâtiments et arcs)."""
    c = coord.dropna(subset=["lat", "lon"])
    dlat = (c["lat"].max() - c["lat"].min()) * 111_000
    dlon = (c["lon"].max() - c["lon"].min()) * 111_000 * math.cos(math.radians(lat0))
    return max(dlat, dlon, 5_000)


def deck_reseau(pos, sites, fourn, coord, plan, T, A, t, etats, req, q_f, q_tot, sp, tt, vue, en_ligne):
    lat0 = float(coord["lat"].mean())
    etendue = _metres(lat0, coord)
    R = etendue * 0.024          # rayon des bâtiments (m)
    H = etendue * 0.10           # hauteur d'un chantier terminé (m)
    ul, uo = float(pos.loc["factory", "lat"]), float(pos.loc["factory", "lon"])
    couches = []

    # --- arcs fournisseurs -> usine
    arcs = []
    for m in fourn:
        q, qt = float(q_f.get(m, 0)), float(q_tot.get(m, 0))
        arcs.append({"src": [float(pos.loc[m, "lon"]), float(pos.loc[m, "lat"])], "dst": [uo, ul],
                     "w": 2 + 5 * (q / qt if qt else 0), "c": [244, 114, 48, 200],
                     "tip": _esp(tr("<b>{n} → usine</b><br>{q:,.0f} / {qt:,.0f} unités livrées", n=pos.loc[m, "libelle"],
                                       q=q, qt=qt) + (tr(" à t = {t}", t=t) if plan else ""))})
    # --- arcs usine -> sites
    if plan and not T.empty:
        q_s = T[T["Arrive"] <= t].groupby("Site")["Qty"].sum()
        q_ref = T.groupby("Site")["Qty"].sum().max()
    else:
        q_s, q_ref = req, (req.max() if len(req) else 1)
    for s_ in sites:
        q = float(q_s.get(s_, 0)) if len(q_s) else 0.0
        tip = tr("<b>usine → {n}</b><br>", n=pos.loc[s_, "libelle"])
        if plan and not T.empty:
            tip += tr("{q:,.0f} modules livrés à t = {t} / {tot:,.0f}", q=q, t=t, tot=T[T["Site"] == s_]["Qty"].sum())
        else:
            tip += tr("{q:,.0f} modules requis", q=q)
        tip += "<br>" + tr("temps de trajet : {x} périodes", x=tt.get(s_, "?"))
        arcs.append({"src": [uo, ul], "dst": [float(pos.loc[s_, "lon"]), float(pos.loc[s_, "lat"])],
                     "w": 1 + 5 * (q / q_ref if q_ref else 0), "c": [37, 125, 224, 170],
                     "tip": _esp(tip)})
    # arcs dessinés comme chemins 3D (paraboles) : plus robuste que ArcLayer selon les versions de deck.gl
    for a_ in arcs:
        (x0, y0), (x1, y1) = a_["src"], a_["dst"]
        d = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 * 111000.0
        a_["path"] = [[x0 + (x1 - x0) * k / 24, y0 + (y1 - y0) * k / 24,
                       0.07 * d * 4 * (k / 24) * (1 - k / 24)] for k in range(25)]
    couches.append(pdk.Layer("PathLayer", data=pd.DataFrame(arcs), get_path="path", get_color="c",
                             get_width="w", width_min_pixels=2, width_max_pixels=9, width_scale=etendue * 0.003,
                             joint_rounded=True, cap_rounded=True, pickable=True))

    # --- bâtiments 3D des chantiers (avancement) + enveloppe du bâtiment complet
    bat, env = [], []
    for s_ in sites:
        n_tot = int((A["Site"] == s_).sum()) if plan and not A.empty else 0
        n_fin = int(((A["Site"] == s_) & (A["Finish"] <= t)).sum()) if n_tot else 0
        prog = n_fin / n_tot if n_tot else 0.0
        e = etats.get(s_)
        fin = plan["site_completion"].get(s_) if plan else None
        dl = sp["deadline"].get(s_) if not sp.empty and s_ in sp.index else None
        tip = (tr("<b>{n}</b><br>État : {e}<br>Avancement : {a}/{b} activités ({p:.0f} %)",
                  n=pos.loc[s_, "libelle"], e=tr(e) if e else "—", a=n_fin, b=n_tot, p=100 * prog) if n_tot else
               f"<b>{pos.loc[s_, 'libelle']}</b>")
        tip += "<br>" + _esp(tr("{q:,.0f} modules requis", q=req.get(s_, 0)))
        if dl is not None:
            tip += "<br>" + tr("Échéance : {x:.0f}", x=dl)
        if fin is not None:
            tip += "<br>" + tr("Fin du montage : {x:.0f}", x=fin)
        p_ = [float(pos.loc[s_, "lon"]), float(pos.loc[s_, "lat"])]
        bat.append({"p": p_, "h": max(prog, 0.03) * H, "c": COUL_ETAT.get(e, COUL_ETAT[None]) + [235], "tip": tip})
        env.append({"p": p_, "h": H, "tip": tip})
    couches.append(pdk.Layer("ColumnLayer", data=pd.DataFrame(bat), get_position="p", get_elevation="h",
                             radius=R * 0.92, disk_resolution=4, angle=45, extruded=True,
                             get_fill_color="c", pickable=True))
    couches.append(pdk.Layer("ColumnLayer", data=pd.DataFrame(env), get_position="p", get_elevation="h",
                             radius=R, disk_resolution=4, angle=45, extruded=True, wireframe=True,
                             get_fill_color=[255, 255, 255, 40], get_line_color=[90, 90, 90, 160],
                             pickable=True))
    # usine : bâtiment industriel
    couches.append(pdk.Layer("ColumnLayer", data=pd.DataFrame([{"p": [uo, ul], "h": H * 0.35,
                                                                "tip": f"<b>{pos.loc['factory', 'libelle']}</b>"}]),
                             get_position="p", get_elevation="h", radius=R * 1.5, disk_resolution=4, angle=45,
                             extruded=True, get_fill_color=[52, 73, 94, 230], pickable=True))

    # --- icônes des nœuds (posées au-dessus des bâtiments)
    ico = [{"p": [uo, ul, H * 0.35], "icon": _icone("usine"), "s": 70,
            "tip": f"<b>{pos.loc['factory', 'libelle']}</b>"}]
    for m in fourn:
        ico.append({"p": [float(pos.loc[m, "lon"]), float(pos.loc[m, "lat"]), 0.0],
                    "icon": _icone(icone_fournisseur(m)), "s": 58,
                    "tip": _esp(tr("<b>{n}</b><br>{q:,.0f} unités au calendrier", n=pos.loc[m, "libelle"],
                                  q=float(q_tot.get(m, 0))))})
    for s_, b_ in zip(sites, bat):
        ico.append({"p": b_["p"] + [H * 1.02], "icon": _icone(ICONE_ETAT.get(etats.get(s_), "chantier_a_venir")),
                    "s": 54, "tip": b_["tip"]})
    # camions en route à la période t
    if plan and not T.empty:
        voy = T.groupby(["Vehicle", "Depart", "Site"], as_index=False).agg(
            Arrive=("Arrive", "first"), Retour=("ReturnAvailable", "first"), Qty=("Qty", "sum"),
            Modules=("Module", lambda x: ", ".join(sorted(set(x)))))
        for r in voy.itertuples():
            if r.Site not in pos.index:
                continue
            if r.Depart <= t < r.Arrive:
                x, a, b, nom = (t - r.Depart) / max(1e-9, r.Arrive - r.Depart), "factory", r.Site, "camion_charge"
            elif r.Arrive <= t < r.Retour:
                x, a, b, nom = (t - r.Arrive) / max(1e-9, r.Retour - r.Arrive), r.Site, "factory", "camion_vide"
            else:
                continue
            la = pos.loc[a, "lat"] + (pos.loc[b, "lat"] - pos.loc[a, "lat"]) * x
            lo = pos.loc[a, "lon"] + (pos.loc[b, "lon"] - pos.loc[a, "lon"]) * x
            ico.append({"p": [float(lo), float(la), 0.0], "icon": _icone(nom), "s": 40,
                        "tip": f"<b>{r.Vehicle}</b> → {r.Site}<br>{r.Modules} × {r.Qty:.0f}<br>"
                               + tr("départ {a}, arrivée {b}, retour {c}", a=r.Depart, b=f"{r.Arrive:.0f}",
                                    c=f"{r.Retour:.0f}")})
    couches.append(pdk.Layer("IconLayer", data=pd.DataFrame(ico), get_icon="icon", get_position="p",
                             get_size="s", size_scale=1, pickable=True, billboard=True))

    # --- étiquettes
    lab = [{"p": [uo, ul, 0.0], "txt": _ascii(tr("Usine"))}]
    lab += [{"p": [float(pos.loc[m, "lon"]), float(pos.loc[m, "lat"]), 0.0], "txt": _ascii(m).capitalize()}
            for m in fourn]
    lab += [{"p": b_["p"] + [0.0], "txt": s_} for s_, b_ in zip(sites, bat)]
    couches.append(pdk.Layer("TextLayer", data=pd.DataFrame(lab), get_position="p", get_text="txt",
                             get_size=13, get_color=[31, 31, 31], get_pixel_offset=[0, 10],
                             get_text_anchor='"middle"', get_alignment_baseline='"top"',
                             font_weight=600, outline_width=3, outline_color=[255, 255, 255, 230],
                             font_settings={"sdf": True}))

    view = pdk.ViewState(latitude=vue["center"]["lat"] - 0.12 * (2 ** (8 - vue["zoom"])),
                         longitude=vue["center"]["lon"], zoom=vue["zoom"] + 0.25, pitch=52, bearing=-12)
    kw = dict(map_provider="carto", map_style="light") if en_ligne else dict(map_provider=None, map_style=None)
    return pdk.Deck(layers=couches, initial_view_state=view,
                    tooltip={"html": "{tip}", "style": {"backgroundColor": "white", "color": "#1f1f1f",
                                                        "fontSize": "12px", "border": "1px solid #ccc"}},
                    **kw)
