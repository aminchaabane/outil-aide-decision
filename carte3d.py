# -*- coding: utf-8 -*-
"""Vue 3D de la carte du réseau (pydeck, inclus avec Streamlit, compatible Python 3.8).

* icônes illustrées pour chaque type de nœud (usine, fournisseur d'acier ou de béton,
  chantier à venir / en cours / terminé) et pour les camions en route ;
* chaque chantier est un bâtiment 3D qui « monte » avec l'avancement du montage
  (part des activités terminées à la période affichée), dans une enveloppe transparente
  qui représente le bâtiment complet ;
* tracés routiers (réseau autoroutier simplifié ou OSRM) dont l'épaisseur suit les quantités livrées,
  flèches de sens, particules qui avancent avec la période et camions positionnés sur la route.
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


def _icone_fleche(nom):
    return {"url": _data_url(nom), "width": 64, "height": 64, "anchorY": 32}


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


def flux_liaisons(pos, sites, fourn, rts, plan, T, t, cal, req, t_max):
    """Statistiques de flux par liaison à la période t (utilisées par les vues 3D, 2D et le tableau)."""
    out = {}
    fen = max(5.0, 0.03 * max(t_max, 1))
    for m in fourn:
        c = cal[cal["resource"].astype(str) == m]
        q = float(c[c["period"] <= (t if plan else 10 ** 9)]["quantity"].sum())
        qt = float(c["quantity"].sum())
        prochain = c[(c["period"] > t) & (c["period"] <= t + fen)]["quantity"].sum() if plan else 0.0
        out[(m, "factory")] = {"q": q, "qt": qt, "transit": float(prochain), "actif": bool(prochain > 0) or
                               (not plan and qt > 0), "voyages": int((c["quantity"] > 0).sum()),
                               "unite": tr("unités")}
    q_ref = 1.0
    if plan and not T.empty:
        voy = T.groupby(["Vehicle", "Depart", "Site"], as_index=False).agg(
            Arrive=("Arrive", "first"), Qty=("Qty", "sum"))
        q_ref = float(T.groupby("Site")["Qty"].sum().max() or 1)
    for s_ in sites:
        if plan and not T.empty:
            Ts = T[T["Site"] == s_]
            v = voy[voy["Site"] == s_]
            en_route = v[(v["Depart"] <= t) & (t < v["Arrive"])]
            out[("factory", s_)] = {"q": float(Ts[Ts["Arrive"] <= t]["Qty"].sum()), "qt": float(Ts["Qty"].sum()),
                                    "transit": float(en_route["Qty"].sum()), "actif": not en_route.empty,
                                    "voyages": int(len(v)), "voyages_t": int((v["Depart"] <= t).sum()),
                                    "unite": tr("modules")}
        else:
            q = float(req.get(s_, 0)) if len(req) else 0.0
            out[("factory", s_)] = {"q": q, "qt": q, "transit": 0.0, "actif": q > 0, "voyages": 0,
                                    "unite": tr("modules")}
    return out


def deck_reseau(pos, sites, fourn, coord, plan, T, A, t, etats, req, q_f, q_tot, sp, tt, vue, en_ligne,
                rts=None, flux=None):
    from routes import point_sur, _cumul
    lat0 = float(coord["lat"].mean())
    etendue = _metres(lat0, coord)
    R = etendue * 0.024          # rayon des bâtiments (m)
    H = etendue * 0.10           # hauteur d'un chantier terminé (m)
    ul, uo = float(pos.loc["factory", "lat"]), float(pos.loc["factory", "lon"])
    couches = []
    rts, flux = rts or {}, flux or {}
    cumuls = {k: _cumul(r["path"]) for k, r in rts.items()}

    # --- routes : tracé de fond (tout le réseau), puis flux (épaisseur = volume cumulé livré)
    fond, lignes, fleches, parts = [], [], [], []
    for (a_n, b_n), r in rts.items():
        fx = flux.get((a_n, b_n), {})
        appro = r["type"] == "appro"
        coul = [244, 114, 48] if appro else [23, 87, 172]
        nom_a = pos.loc[a_n, "libelle"] if a_n != "factory" else tr("usine")
        nom_b = pos.loc[b_n, "libelle"] if b_n != "factory" else tr("usine")
        tip = "<b>%s → %s</b><br>" % (nom_a, nom_b)
        tip += _esp(tr("{q:,.0f} / {qt:,.0f} {u} livrés", q=fx.get("q", 0), qt=fx.get("qt", 0),
                       u=fx.get("unite", "")) + (tr(" à t = {t}", t=t) if plan else ""))
        if fx.get("transit"):
            tip += "<br>" + _esp(tr("en route : {x:,.0f} {u}", x=fx["transit"], u=fx.get("unite", "")))
        tip += "<br>" + tr("Route : {d:.0f} km · ~{h:.1f} h", d=r["km"], h=r["h"])
        if r.get("axes"):
            tip += " · " + ", ".join(r["axes"])
        tip += "<br><i>" + tr("tracé : {s}", s=tr(r["source"])) + "</i>"
        if not appro:
            tip += "<br>" + tr("temps de trajet (modèle) : {x} périodes", x=tt.get(b_n, "?"))
        fond.append({"path": r["path"], "tip": tip})
        part = fx.get("q", 0) / fx["qt"] if fx.get("qt") else 0.0
        if part > 0 or not plan:
            lignes.append({"path": r["path"], "w": 2.5 + 7.5 * part, "c": coul + [215], "tip": tip})
        # flèches de sens (quatre par liaison)
        for x in (0.22, 0.5, 0.78):
            p_, ang = point_sur(r["path"], x, cumuls[(a_n, b_n)])
            fleches.append({"p": p_, "a": ang, "icon": _icone_fleche("fleche_appro" if appro else
                                                                       "fleche_livraison"), "tip": tip})
        # particules animées : flux en cours à la période t (se déplacent quand t avance)
        if fx.get("actif"):
            n = int(min(14, 4 + 10 * (fx.get("transit", 0) / max(fx.get("qt", 1) * 0.08, 1e-9))))
            vit = 0.35 / max(r["h"], 0.3)
            for i in range(n):
                xx = ((t * vit) + i / float(n)) % 1.0
                p_, _ = point_sur(r["path"], xx, cumuls[(a_n, b_n)])
                parts.append({"p": p_, "c": coul + [255], "tip": tip})
    couches.append(pdk.Layer("PathLayer", data=pd.DataFrame(fond), get_path="path", get_color=[110, 120, 135, 110],
                             get_width=3, width_units='"pixels"', joint_rounded=True, cap_rounded=True,
                             pickable=True))
    if lignes:
        couches.append(pdk.Layer("PathLayer", data=pd.DataFrame(lignes), get_path="path", get_color="c",
                                 get_width="w", width_units='"pixels"', joint_rounded=True, cap_rounded=True,
                                 pickable=True))
    if parts:
        couches.append(pdk.Layer("ScatterplotLayer", data=pd.DataFrame(parts), get_position="p",
                                 get_fill_color="c", get_line_color=[255, 255, 255, 255], stroked=True,
                                 line_width_min_pixels=1.5, get_radius=5, radius_units='"pixels"', pickable=True))
    if fleches:
        couches.append(pdk.Layer("IconLayer", data=pd.DataFrame(fleches), get_icon="icon", get_position="p",
                                 get_angle="a", get_size=30, size_scale=1, billboard=False, pickable=True))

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
            r_ = rts.get(("factory", r.Site))
            if r_:
                (lo, la), _ = point_sur(r_["path"], x if a == "factory" else 1 - x, cumuls[("factory", r.Site)])
            else:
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
