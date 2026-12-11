# -*- coding: utf-8 -*-
"""Page « Carte du réseau » : fournisseurs -> usine -> sites, et flux d'un plan calculé.

L'instance ne contient que des temps de trajet, pas de localisation. Les coordonnées
sont donc des HYPOTHÈSES modifiables, enregistrées à part dans
donnees/coordonnees/<instance>.csv (le fichier de l'instance n'est pas touché).
"""
import json
import os
import pickle
import time

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from i18n import tr, langue, choix_memo

# Coordonnées par défaut (hypothèses plausibles, région Montréal–Québec)
USINE_DEF = ("Usine", 45.8833, -72.4834, "Drummondville")
# sites rangés du plus proche au plus éloigné de l'usine (selon travel_times)
SITES_DEF = [("Victoriaville", 46.0570, -71.9577), ("Saint-Hyacinthe", 45.6307, -72.9568),
             ("Sherbrooke", 45.4042, -71.8929), ("Trois-Rivières", 46.3430, -72.5430),
             ("Granby", 45.4001, -72.7333), ("Longueuil", 45.5312, -73.5181),
             ("Montréal", 45.5019, -73.5674), ("Laval", 45.6066, -73.7124),
             ("Lévis", 46.8033, -71.1779), ("Québec", 46.8139, -71.2080),
             ("Saint-Jérôme", 45.7804, -74.0036), ("Saint-Georges", 46.1180, -70.6700),
             ("Rimouski", 48.4490, -68.5230), ("Gatineau", 45.4765, -75.7013)]
FOURN_DEF = [("Contrecœur", 45.8550, -73.2370), ("Saint-Jean-sur-Richelieu", 45.3071, -73.2627),
             ("Bécancour", 46.3360, -72.4330), ("Sorel-Tracy", 46.0420, -73.1130)]



def _plotly_js_a_scattermap():
    """La version de plotly.js intégrée à Streamlit sait-elle dessiner les traces « scattermap » ?
    (Streamlit 1.40, dernière version pour Python 3.8, ne connaît que « scattermapbox ».)"""
    d = os.path.join(os.path.dirname(st.__file__), "static")
    for racine, _, fics in os.walk(d):
        for n in fics:
            if n.endswith(".js"):
                try:
                    with open(os.path.join(racine, n), "rb") as fo:
                        if b"lib/scattermap.js" in fo.read():
                            return True
                except OSError:
                    pass
    return False


MAP_NOUVEAU = hasattr(go, "Scattermap") and (_plotly_js_a_scattermap() or not hasattr(go, "Scattermapbox"))
Trace = go.Scattermap if MAP_NOUVEAU else go.Scattermapbox
CLE_CARTE = "map" if MAP_NOUVEAU else "mapbox"

C_USINE, C_FOURN, C_SITE = "#1f1f1f", "#f47230", "#257de0"
C_ETAT = {"Pas commencé": "#9e9e9e", "En cours": "#257de0", "Terminé à temps": "#008a17",
          "Terminé en retard": "#ec4647"}


def _tri_site(x):
    return (len(str(x)), str(x))


def coord_defaut(f):
    """Construit des coordonnées par défaut à partir de l'instance."""
    sites = sorted(f["site_parameters"]["site"].astype(str).unique(), key=_tri_site) if "site_parameters" in f else []
    if "travel_times" in f:
        tt = f["travel_times"]
        tt = tt[tt["from"].astype(str).str.lower() == "factory"].set_index("to")["travel_time"]
        sites = sorted(sites, key=lambda s_: (tt.get(s_, 1e9), _tri_site(s_)))
    mats = sorted(set(f["initial_nonrenewable"]["resource"].astype(str)) if "initial_nonrenewable" in f else
                  set(f.get("available_nonrenewable", pd.DataFrame(columns=["resource"]))["resource"].astype(str)))
    lignes = [{"noeud": "factory", "type": "Usine", "libelle": f"{tr('Usine')} ({USINE_DEF[3]})",
               "lat": USINE_DEF[1], "lon": USINE_DEF[2]}]
    for i, m in enumerate(mats):
        v, la, lo = FOURN_DEF[i % len(FOURN_DEF)]
        lignes.append({"noeud": m, "type": "Fournisseur", "libelle": tr("Fournisseur {m} ({v})", m=m, v=v),
                       "lat": la + 0.05 * (i // len(FOURN_DEF)), "lon": lo})
    for i, s_ in enumerate(sites):
        v, la, lo = SITES_DEF[i % len(SITES_DEF)]
        lignes.append({"noeud": s_, "type": "Site", "libelle": f"{s_} ({v})",
                       "lat": la + 0.08 * (i // len(SITES_DEF)), "lon": lo + 0.08 * (i // len(SITES_DEF))})
    return pd.DataFrame(lignes)


def chemin_coord(d_donnees, instance):
    d = os.path.join(d_donnees, "coordonnees")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, os.path.splitext(os.path.basename(instance))[0] + ".csv")


FEUILLE_COORD = "coordonnees_noeuds"   # feuille ajoutée à l'instance ; ignorée par le modèle
COLS_COORD = ["noeud", "type", "libelle", "lat", "lon"]


def lire_coord(d_donnees, instance, f):
    """Coordonnées : feuille de l'instance, sinon ancien fichier CSV, sinon hypothèses par défaut.
    Renvoie (table, source) avec source = "instance", "csv" ou "defaut"."""
    defaut = coord_defaut(f)
    c, source = None, "defaut"
    if FEUILLE_COORD in f and not f[FEUILLE_COORD].empty:
        c, source = f[FEUILLE_COORD].copy(), "instance"
    elif os.path.exists(chemin_coord(d_donnees, instance)):
        c, source = pd.read_csv(chemin_coord(d_donnees, instance), encoding="utf-8"), "csv"
    if c is None:
        return defaut, source
    for col in COLS_COORD:
        if col not in c:
            c[col] = None
    c["noeud"] = c["noeud"].astype(str)
    manque = defaut[~defaut["noeud"].isin(c["noeud"])]
    return pd.concat([c[COLS_COORD], manque], ignore_index=True), source


def _vue(coord, style, largeur=800, hauteur=540):
    """Centre et zoom pour que tous les nœuds tiennent dans la carte."""
    c = coord.dropna(subset=["lat", "lon"])
    lat_all, lon_all = c["lat"].astype(float), c["lon"].astype(float)
    d_lon = max(lon_all.max() - lon_all.min(), 0.05)
    d_lat = max(lat_all.max() - lat_all.min(), 0.05) / max(0.2, np.cos(np.radians(lat_all.mean())))
    zoom = float(np.clip(min(np.log2(largeur * 360 / (512 * d_lon)),
                             np.log2(hauteur * 360 / (512 * d_lat))), 2, 12))
    return dict(style=style, zoom=zoom,
                center=dict(lat=float(lat_all.min() + lat_all.max()) / 2,
                            lon=float(lon_all.min() + lon_all.max()) / 2))


STYLES_FOND = {"Carte (connexion Internet)": "carto-positron", "Sans fond de carte (hors ligne)": "white-bg"}
TYPES_NOEUD = {"Usine": "Usine", "Fournisseur": "Fournisseurs", "Site": "Sites de montage"}


def _esp(txt):
    """Séparateur de milliers : espace en français, virgule en anglais."""
    return txt if langue() == "en" else txt.replace(",", " ")


def carte_noeuds(coord, hauteur=420, style="carto-positron"):
    """Petite carte des nœuds seuls (aperçu pendant l'édition des coordonnées)."""
    fig = go.Figure()
    c = coord.dropna(subset=["lat", "lon"])
    cu = c[c["type"] == "Usine"]
    for typ, col, taille in (("Fournisseur", C_FOURN, 13), ("Site", C_SITE, 12), ("Usine", C_USINE, 18)):
        d = c[c["type"] == typ]
        if d.empty:
            continue
        if typ != "Usine" and not cu.empty:
            for r in d.itertuples():
                fig.add_trace(Trace(lat=[cu["lat"].iloc[0], r.lat], lon=[cu["lon"].iloc[0], r.lon], mode="lines",
                                    line=dict(width=1.5, color=col), opacity=0.5, hoverinfo="skip",
                                    showlegend=False))
        fig.add_trace(Trace(lat=d["lat"], lon=d["lon"], mode="markers+text", name=tr(TYPES_NOEUD[typ]),
                            marker=dict(size=taille, color=col), text=d["noeud"], textposition="top center",
                            customdata=d["libelle"],
                            hovertemplate="%{customdata}<br>%{lat:.4f}, %{lon:.4f}<extra></extra>"))
    fig.update_layout(height=hauteur, margin=dict(t=10, b=10, l=10, r=10),
                      legend=dict(orientation="h", y=0.01, x=0.01, bgcolor="rgba(255,255,255,0.85)"),
                      **{CLE_CARTE: _vue(c, style, 300, hauteur - 140)})
    return fig


def editeur_coordonnees(f, chemin_instance, d_donnees, PLEIN):
    """Bloc de l'étape 1 : modifier la latitude et la longitude de chaque nœud du réseau."""
    coord, source = lire_coord(d_donnees, chemin_instance, f)
    st.caption(tr("Localisation de chaque nœud du réseau (usine, fournisseurs de matières, sites de montage), "
                  "utilisée par la carte (ANALYZE › « Carte du réseau »). Le modèle n'utilise pas ces coordonnées : il travaille avec "
                  "les temps de trajet de la feuille travel_times."))
    if source == "defaut":
        st.warning(tr("L'instance ne contient pas encore de coordonnées. Les valeurs proposées sont des "
                      "**hypothèses plausibles** (région Montréal–Québec, usine à Drummondville, sites rangés du plus "
                      "proche au plus éloigné selon les temps de trajet). Remplacez-les par les vraies localisations."))
    elif source == "csv":
        st.info(tr("Coordonnées reprises d'un enregistrement précédent (donnees/coordonnees/). Enregistrez-les dans "
                   "l'instance pour qu'elles voyagent avec le fichier Excel."))
    cle = "coord_ed_" + os.path.basename(chemin_instance)
    geo = st.session_state.setdefault("coord_geo", {})
    if cle in geo:
        coord = geo[cle]
    ver = st.session_state.setdefault("coord_ver", {}).get(cle, 0)
    c1, c2 = st.columns([3, 2])
    with c1:
        ed = st.data_editor(coord, key=f"{cle}_{ver}", hide_index=True, height=420, disabled=["noeud", "type"], **PLEIN,
                            column_config={
                                "noeud": st.column_config.TextColumn(tr("Nœud")),
                                "type": st.column_config.TextColumn("Type"),
                                "libelle": st.column_config.TextColumn(tr("Libellé affiché")),
                                "lat": st.column_config.NumberColumn("Latitude", format="%.4f",
                                                                     min_value=-90.0, max_value=90.0),
                                "lon": st.column_config.NumberColumn("Longitude", format="%.4f",
                                                                     min_value=-180.0, max_value=180.0)})
        st.caption(tr("Astuce : dans Google Maps, un clic droit sur un lieu affiche « latitude, longitude »."))
    with c2:
        fond = choix_memo(st.radio, tr("Fond"), STYLES_FOND, "carte_fond_ed", horizontal=True,
                        label_visibility="collapsed", format_func=tr)
        st.plotly_chart(carte_noeuds(ed, style=STYLES_FOND[fond]), **PLEIN)
    with st.expander("🌐 " + tr("Géocoder : trouver la latitude et la longitude à partir du nom du lieu")):
        st.caption(tr("Recherche chaque lieu sur OpenStreetMap (service Nominatim, connexion Internet requise, "
                      "environ 1 seconde par lieu). Le lieu cherché est le texte entre parenthèses du libellé "
                      "(ex. « site1 (Victoriaville) » → Victoriaville), sinon le libellé entier."))
        g1, g2 = st.columns([3, 2])
        choix = g1.multiselect(tr("Nœuds à géocoder"), list(ed["noeud"].astype(str)),
                               default=list(ed["noeud"].astype(str)), key=f"geo_sel_{cle}_{ver}")
        suffixe = g2.text_input(tr("Préciser la région (ajouté à chaque recherche)"), "Québec, Canada",
                                key=f"geo_suf_{cle}")
        if st.button("🌐 " + tr("Géocoder"), key=f"geo_go_{cle}", disabled=not choix):
            new, echecs = ed.copy(), []
            barre = st.progress(0.0)
            for i, n_ in enumerate(choix):
                ligne = new.index[new["noeud"].astype(str) == n_][0]
                lieu = lieu_recherche(new.loc[ligne, "libelle"], n_)
                try:
                    r = geocoder(lieu + (", " + suffixe if suffixe.strip() else ""))
                except Exception as e_:  # noqa: BLE001
                    r, echecs = None, echecs + [f"{n_} ({lieu}) : {e_}"]
                    if i == 0:
                        break
                if r:
                    new.loc[ligne, "lat"], new.loc[ligne, "lon"] = r[0], r[1]
                elif not echecs or not echecs[-1].startswith(n_):
                    echecs.append(f"{n_} ({lieu}) : " + tr("introuvable"))
                barre.progress((i + 1) / len(choix))
                time.sleep(1.1)
            n_ok = len(choix) - len(echecs)
            if n_ok:
                geo[cle] = new
                st.session_state["coord_ver"][cle] = ver + 1
                st.session_state["_geo_msg"] = tr("{n} nœud(s) géocodé(s). Vérifiez sur la carte, puis enregistrez "
                                                  "les coordonnées dans l'instance.", n=n_ok)
            if echecs:
                st.session_state["_geo_err"] = tr("Échec du géocodage : ") + " ; ".join(echecs[:6])
            st.rerun()
    if st.session_state.get("_geo_msg"):
        st.success(st.session_state.pop("_geo_msg"))
    if st.session_state.get("_geo_err"):
        st.warning(st.session_state.pop("_geo_err"))
    b1, b2, _ = st.columns([2, 2, 3])
    if b1.button(tr("Enregistrer les coordonnées dans cette instance"), type="primary"):
        manquant = ed[ed[["lat", "lon"]].isna().any(axis=1)]
        if not manquant.empty:
            st.error(tr("Latitude ou longitude manquante pour : ") + ", ".join(manquant["noeud"].astype(str)))
        else:
            with pd.ExcelWriter(chemin_instance, engine="openpyxl", mode="a", if_sheet_exists="replace") as w:
                ed[COLS_COORD].to_excel(w, sheet_name=FEUILLE_COORD, index=False)
            if "feuilles" in st.session_state:
                st.session_state["feuilles"][FEUILLE_COORD] = ed[COLS_COORD].copy()
            st.success(tr("Coordonnées enregistrées dans la feuille « {f} » de {i} (les autres feuilles ne "
                          "changent pas).", f=FEUILLE_COORD, i=os.path.basename(chemin_instance)))
    if b2.button(tr("Revenir aux hypothèses par défaut")):
        if "feuilles" in st.session_state:
            st.session_state["feuilles"].pop(FEUILLE_COORD, None)
        from openpyxl import load_workbook
        wb = load_workbook(chemin_instance)
        if FEUILLE_COORD in wb.sheetnames:
            del wb[FEUILLE_COORD]
            wb.save(chemin_instance)
        ch = chemin_coord(d_donnees, chemin_instance)
        if os.path.exists(ch):
            os.remove(ch)
        geo.pop(cle, None)
        st.session_state["coord_ver"][cle] = ver + 1
        st.rerun()
    return ed


def lieu_recherche(libelle, noeud):
    """Texte entre parenthèses du libellé (« site1 (Victoriaville) » → Victoriaville), sinon le libellé."""
    lib = str(libelle) if libelle is not None and str(libelle) != "nan" else str(noeud)
    if "(" in lib and ")" in lib:
        return lib[lib.rindex("(") + 1:lib.rindex(")")].strip()
    return lib


def geocoder(lieu):
    """Latitude et longitude d'un lieu via Nominatim (OpenStreetMap). Renvoie None si introuvable."""
    import urllib.parse
    import urllib.request
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": lieu, "format": "json", "limit": 1})
    req = urllib.request.Request(url, headers={"User-Agent": "outil-aide-decision/1.0 (Streamlit app)"})
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.loads(r.read().decode("utf-8"))
    return (float(d[0]["lat"]), float(d[0]["lon"])) if d else None


def _interp(a, b, x):
    return a + (b - a) * x


def page_carte(ctx):
    st.header(tr("Carte du réseau et des flux"))
    D_DONNEES, D_RES, CAT, L_PLAN, PLEIN = (ctx[k] for k in ("D_DONNEES", "D_RES", "CAT", "L_PLAN", "PLEIN"))

    fini = sorted([d for d in os.listdir(D_RES) if os.path.exists(os.path.join(D_RES, d, "plans.pkl"))],
                  key=lambda d: os.path.getmtime(os.path.join(D_RES, d)), reverse=True)
    mode = choix_memo(st.radio, tr("Afficher"), ["Flux d'un plan calculé", "Réseau seul (données de l'instance)"],
                      "carte_mode", horizontal=True, index=0 if fini else 1, format_func=tr)

    plan, instance_ch = None, None
    if mode.startswith("Flux"):
        if not fini:
            st.info(tr("Aucun plan calculé : lancez le modèle (EXPLORE › « Lancer le modèle ») ou affichez le réseau seul."))
            st.stop()
        c0, c1, c2, c3 = st.columns([3, 2, 1, 2])
        run = c0.selectbox(tr("Exécution"), fini, index=fini.index(st.session_state["execution"])
                           if st.session_state.get("execution") in fini else 0)
        plans = pickle.load(open(os.path.join(D_RES, run, "plans.pkl"), "rb"))
        cfg = json.load(open(os.path.join(D_RES, run, "config.json"), encoding="utf-8"))
        cles = list(plans)
        sc_ = c1.selectbox(tr("Scénario"), list(dict.fromkeys(k[0] for k in cles)), key="c_sc")
        gr = c2.selectbox(tr("Graine"), sorted({k[1] for k in cles if k[0] == sc_}), key="c_gr")
        pl = c3.selectbox("Plan", [k[2] for k in cles if k[0] == sc_ and k[1] == gr], format_func=L_PLAN.get,
                          key="c_pl")
        plan = plans[(sc_, gr, pl)]
        instance_ch = cfg["instance"]
        if not os.path.exists(instance_ch):  # dossier déplacé : chercher dans donnees/
            instance_ch = os.path.join(D_DONNEES, os.path.basename(instance_ch))
        f = pd.read_excel(instance_ch, sheet_name=None)
    else:
        instance_ch = os.path.join(D_DONNEES, st.session_state["instance"])
        f = st.session_state.get("feuilles") or pd.read_excel(instance_ch, sheet_name=None)

    coord, source = lire_coord(D_DONNEES, instance_ch, f)
    with st.expander("📍 " + tr("Coordonnées des nœuds")):
        st.dataframe(coord, hide_index=True, **PLEIN)
        st.caption(tr("Pour les modifier : BUILD › « Réseau (coordonnées) »."))
    if source == "defaut":
        st.caption("⚠️ " + tr("Coordonnées par défaut (hypothèses, région Montréal–Québec) : la carte illustre la "
                              "structure du réseau, pas les distances réelles. Modifiez-les dans BUILD › "
                              "« Réseau (coordonnées) »."))

    pos = coord.set_index("noeud")[["lat", "lon", "libelle", "type"]]
    sites = [s_ for s_ in pos.index if pos.loc[s_, "type"] == "Site"]
    fourn = [s_ for s_ in pos.index if pos.loc[s_, "type"] == "Fournisseur"]
    ul, uo = pos.loc["factory", "lat"], pos.loc["factory", "lon"]

    sp = f["site_parameters"].assign(site=lambda d: d["site"].astype(str)).set_index("site") \
        if "site_parameters" in f else pd.DataFrame()
    req = f["req_modules"].assign(site=lambda d: d["site"].astype(str)).groupby("site")["quantity"].sum() \
        if "req_modules" in f else pd.Series(dtype=float)
    tt = pd.Series(dtype=float)
    if "travel_times" in f:
        t_ = f["travel_times"]
        tt = t_[t_["from"].astype(str).str.lower() == "factory"].set_index("to")["travel_time"]
    cal = f["initial_nonrenewable"] if "initial_nonrenewable" in f else pd.DataFrame(
        columns=["resource", "period", "quantity"])

    # --- Tracés routiers des liaisons
    import routes as R_
    cache_r = R_.lire_cache(D_DONNEES, instance_ch)
    rts = R_.routes_reseau(pos, sites, fourn, cache_r)
    n_osrm = sum(1 for r in rts.values() if r["source"] == "OSRM")
    with st.expander("🛣️ " + tr("Tracés routiers ({a}/{b} exacts, OSRM)", a=n_osrm, b=len(rts))):
        st.caption(tr("Par défaut, chaque liaison suit le plus court chemin sur un réseau autoroutier simplifié "
                      "du Québec (A-10, A-15, A-20, A-30, A-35, A-40, A-50, A-55, A-73), sans Internet : c'est une "
                      "approximation. Le bouton calcule les tracés routiers exacts avec OSRM (données "
                      "OpenStreetMap, Internet requis) et les garde dans donnees/routes/ ; ils sont recalculés si "
                      "vous déplacez un nœud."))
        b1, b2, _ = st.columns([2, 2, 3])
        if b1.button(tr("Calculer les tracés routiers exacts (OSRM)"), key="r_osrm"):
            barre = st.progress(0.0)
            cache_r, n_ok, err = R_.calculer_osrm(pos, sites, fourn, cache_r, progression=barre.progress)
            if n_ok:
                R_.ecrire_cache(D_DONNEES, instance_ch, cache_r)
            if err:
                st.warning(tr("{n} tracé(s) non calculé(s) (connexion Internet ?) : {e}", n=len(err),
                              e="; ".join(err[:3])))
            else:
                st.success(tr("{n} tracé(s) calculé(s).", n=n_ok))
            rts = R_.routes_reseau(pos, sites, fourn, cache_r)
        if cache_r and b2.button(tr("Revenir au réseau simplifié"), key="r_simpl"):
            os.remove(R_.chemin_cache(D_DONNEES, instance_ch))
            rts = R_.routes_reseau(pos, sites, fourn, {})

    # --- Données du plan
    T = pd.DataFrame(plan["transport"] or []) if plan else pd.DataFrame()
    A = pd.DataFrame(plan["assembly"] or []) if plan else pd.DataFrame()
    t_max = int(np.ceil(max(plan["raw_time"], T["ReturnAvailable"].max() if not T.empty else 0))) if plan else 0
    t = t_max
    if plan:
        st.markdown(_esp(tr("**T = {t:.0f} périodes · C = {c:,.0f}**", t=plan["raw_time"], c=plan["raw_cost"]))
                    + ("" if plan.get("penalty", 0) <= 1e-6 else " · ⚠️ " + tr("plan infaisable")))
        if "_carte_t_next" in st.session_state:  # avance automatique (bouton Lecture)
            st.session_state["carte_t"] = st.session_state.pop("_carte_t_next")
        if st.session_state.get("carte_t", 0) > t_max or st.session_state.get("_carte_tmax") != t_max:
            st.session_state["carte_t"] = t_max
            st.session_state["_carte_tmax"] = t_max
        cs, cp, cv = st.columns([8, 1.3, 1.6])
        t = cs.slider(tr("Période affichée (faire glisser pour suivre les flux dans le temps)"), 0, t_max,
                      key="carte_t",
                      help=tr("Les flux affichés sont cumulés jusqu'à cette période ; les points sont les "
                              "véhicules en route à cette période."))
        joue = st.session_state.get("carte_play", False)
        cp.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
        if cp.button("⏸ " + tr("Pause") if joue else "▶ " + tr("Lecture"), key="carte_play_btn",
                     help=tr("Fait avancer la période automatiquement pour animer les flux.")):
            joue = not joue
            st.session_state["carte_play"] = joue
            if joue and t >= t_max:
                st.session_state["_carte_t_next"] = 0
                st.rerun()
        pas = cv.selectbox(tr("Pas"), [1, 2, 5, 10, 20], index=2, key="carte_pas",
                           help=tr("Nombre de périodes par image pendant la lecture."))

    # Sites, colorés selon leur état à la période t (valeurs internes en français)
    etats = {}
    for s_ in sites:
        if plan and not A.empty:
            a = A[A["Site"] == s_]
            fin = plan["site_completion"].get(s_)
            dl = sp["deadline"].get(s_) if not sp.empty else None
            if a.empty or t < a["Start"].min():
                e = "Pas commencé"
            elif fin is not None and t >= fin:
                e = "Terminé en retard" if dl is not None and fin > dl else "Terminé à temps"
            else:
                e = "En cours"
            etats[s_] = e
        else:
            etats[s_] = None
    STYLE = STYLES_FOND
    c_r, c_f = st.columns([1, 1])
    rendu = choix_memo(c_r.radio, tr("Affichage"), ["Vue 3D avec icônes", "Vue 2D"], "carte_rendu", horizontal=True,
                      label_visibility="collapsed", format_func=tr)
    fond = choix_memo(c_f.radio, tr("Fond"), STYLE, "carte_fond", horizontal=True, label_visibility="collapsed",
                     format_func=tr)
    from carte3d import flux_liaisons
    flux = flux_liaisons(pos, sites, fourn, rts, plan, T, t, cal, req, t_max)
    if rendu == "Vue 3D avec icônes":
        from carte3d import deck_reseau, legende_html
        q_f = cal[cal["period"] <= (t if plan else 10 ** 9)].groupby(cal["resource"].astype(str))["quantity"].sum()
        q_tot = cal.groupby(cal["resource"].astype(str))["quantity"].sum()
        deck = deck_reseau(pos, sites, fourn, coord, plan, T, A, t, etats, req, q_f, q_tot, sp, tt,
                           _vue(coord, STYLE[fond]), en_ligne=STYLE[fond] != "white-bg", rts=rts, flux=flux)
        # Streamlit < 1.42 va chercher un jeton Mapbox sur Internet avant d'afficher toute carte pydeck,
        # même sans fond Mapbox : un jeton fictif évite cette dépendance (fonds CARTO ou sans fond).
        try:
            from streamlit import config as _cfg
            if not _cfg.get_option("mapbox.token"):
                _cfg.set_option("mapbox.token", "non-utilise")
        except Exception:
            pass
        st.pydeck_chart(deck, **PLEIN)
        st.markdown(legende_html(), unsafe_allow_html=True)
        st.caption(tr("Chaque chantier est un bâtiment qui monte avec l'avancement du montage (part des activités "
                      "terminées à la période affichée) ; l'enveloppe grise représente le bâtiment terminé. Les "
                      "flux suivent les routes : épaisseur = quantités livrées jusqu'à la période, flèches = sens "
                      "(orange : matières vers l'usine ; bleu : modules vers les chantiers), points animés = flux "
                      "en cours (camions chargés, livraisons à venir). Survoler une route pour le détail. Clic "
                      "droit + glisser (ou Ctrl + glisser) pour tourner la vue. Fond de carte © OpenStreetMap, "
                      "© CARTO."))
    else:
        fig = go.Figure()
        # Flux fournisseurs -> usine (calendrier d'approvisionnement de l'instance)
        q_f = cal[cal["period"] <= (t if plan else 10 ** 9)].groupby(cal["resource"].astype(str))["quantity"].sum()
        q_tot = cal.groupby(cal["resource"].astype(str))["quantity"].sum()
        for i, m in enumerate(fourn):
            q, qt = q_f.get(m, 0), q_tot.get(m, 0)
            w = 2 + 8 * (q / qt if qt else 0)
            pth = rts[(m, "factory")]["path"]
            fig.add_trace(Trace(lat=[p_[1] for p_ in pth], lon=[p_[0] for p_ in pth], mode="lines",
                                line=dict(width=w, color=C_FOURN), opacity=0.7, hoverinfo="skip",
                                showlegend=False))
            (mlo, mla), _ = R_.point_sur(pth, 0.5)
            fig.add_trace(Trace(
                lat=[mla], lon=[mlo], mode="markers",
                marker=dict(size=9, color=C_FOURN), showlegend=False,
                hovertemplate=_esp(tr("{n} → usine<br>{q:,.0f} / {qt:,.0f} unités livrées", n=pos.loc[m, "libelle"],
                                      q=q, qt=qt))
                + (tr(" à t = {t}", t=t) if plan else "") + "<br>" + tr("(calendrier de l'instance)")
                + "<extra></extra>"))

        # Flux usine -> sites
        if plan and not T.empty:
            Tt = T[T["Arrive"] <= t]
            q_s = Tt.groupby("Site")["Qty"].sum()
            q_ref = T.groupby("Site")["Qty"].sum().max()
        else:
            q_s, q_ref = req, req.max() if len(req) else 1
        for s_ in sites:
            q = float(q_s.get(s_, 0)) if len(q_s) else 0.0
            w = 1 + 9 * (q / q_ref if q_ref else 0)
            pth = rts[("factory", s_)]["path"]
            fig.add_trace(Trace(lat=[p_[1] for p_ in pth], lon=[p_[0] for p_ in pth], mode="lines",
                                line=dict(width=w, color=C_SITE), opacity=0.55, hoverinfo="skip",
                                showlegend=False))
            (mlo, mla), _ = R_.point_sur(pth, 0.5)
            if plan and not T.empty:
                d = T[(T["Site"] == s_) & (T["Arrive"] <= t)]
                detail = "<br>".join(f"  {k} : {v:,.0f}" for k, v in d.groupby("Module")["Qty"].sum().items())
                txt = tr("usine → {n}<br>{q:,.0f} modules livrés à t = {t} / {tot:,.0f}<br>{v} voyages · coût "
                         "transport {c:,.0f}<br>", n=pos.loc[s_, "libelle"], q=q, t=t,
                         tot=T[T["Site"] == s_]["Qty"].sum(), v=d[["Vehicle", "Depart"]].drop_duplicates().shape[0],
                         c=d["TransportCost"].sum()) + detail
            else:
                txt = tr("usine → {n}<br>{q:,.0f} modules requis", n=pos.loc[s_, "libelle"], q=q)
            txt += "<br>" + tr("temps de trajet : {x} périodes", x=tt.get(s_, "?"))
            txt += "<br>" + tr("Route : {d:.0f} km · ~{h:.1f} h", d=rts[("factory", s_)]["km"],
                               h=rts[("factory", s_)]["h"])
            fig.add_trace(Trace(
                lat=[mla], lon=[mlo], mode="markers",
                marker=dict(size=8, color=C_SITE), showlegend=False, hovertemplate=txt + "<extra></extra>"))

        # Véhicules en route à la période t
        if plan and not T.empty:
            voy = T.groupby(["Vehicle", "Depart", "Site"], as_index=False).agg(
                Arrive=("Arrive", "first"), Retour=("ReturnAvailable", "first"), Qty=("Qty", "sum"),
                Modules=("Module", lambda x: ", ".join(sorted(set(x)))))
            aller = voy[(voy["Depart"] <= t) & (t < voy["Arrive"])]
            retour = voy[(voy["Arrive"] <= t) & (t < voy["Retour"])]
            for df, charge, col in ((aller, True, "#1757ac"), (retour, False, "#9e9e9e")):
                if df.empty:
                    continue
                nom = tr("Véhicule chargé (aller)") if charge else tr("Véhicule à vide (retour)")
                la, lo, tx = [], [], []
                for r in df.itertuples():
                    if charge:
                        x = (t - r.Depart) / max(1e-9, r.Arrive - r.Depart)
                        a, b = ("factory", r.Site)
                    else:
                        x = (t - r.Arrive) / max(1e-9, r.Retour - r.Arrive)
                        a, b = (r.Site, "factory")
                    if r.Site not in pos.index:
                        continue
                    (lo_, la_), _ = R_.point_sur(rts[("factory", r.Site)]["path"], x if charge else 1 - x)
                    la.append(la_)
                    lo.append(lo_)
                    tx.append(f"{r.Vehicle} → {r.Site}<br>{r.Modules} × {r.Qty:.0f}<br>"
                              + tr("départ {a}, arrivée {b}, retour {c}", a=r.Depart, b=f"{r.Arrive:.0f}",
                                   c=f"{r.Retour:.0f}"))
                fig.add_trace(Trace(lat=la, lon=lo, mode="markers", name=f"{nom} ({len(la)})",
                                    marker=dict(size=10, color=col), text=tx,
                                    hovertemplate="%{text}<extra></extra>"))

        # Flux en cours : points qui avancent le long des routes avec la période
        for (a_n, b_n), r in rts.items():
            fx = flux.get((a_n, b_n), {})
            if not fx.get("actif"):
                continue
            n = int(min(12, 4 + 8 * (fx.get("transit", 0) / max(fx.get("qt", 1) * 0.08, 1e-9))))
            vit = 0.35 / max(r["h"], 0.3)
            pts = [R_.point_sur(r["path"], ((t * vit) + i / float(n)) % 1.0)[0] for i in range(n)]
            fig.add_trace(Trace(lat=[p_[1] for p_ in pts], lon=[p_[0] for p_ in pts], mode="markers",
                                marker=dict(size=7, color=C_FOURN if r["type"] == "appro" else "#1757ac"),
                                hoverinfo="skip", showlegend=False))

        # Nœuds
        if fourn:
            fig.add_trace(Trace(
                lat=pos.loc[fourn, "lat"], lon=pos.loc[fourn, "lon"], mode="markers+text", name=tr("Fournisseurs"),
                marker=dict(size=16, color=C_FOURN), text=[pos.loc[m, "libelle"] for m in fourn],
                textposition="top center", textfont=dict(size=11, color="#1f1f1f"),
                hovertemplate="%{text}<br>" + "<extra></extra>"))
        fig.add_trace(Trace(lat=[ul], lon=[uo], mode="markers+text", name=tr("Usine"),
                            marker=dict(size=22, color=C_USINE), text=[pos.loc["factory", "libelle"]],
                            textposition="bottom center", textfont=dict(size=12, color="#1f1f1f"),
                            hovertemplate="%{text}<extra></extra>"))
        groupes = {}
        for s_ in sites:
            groupes.setdefault(etats[s_] or "Sites", []).append(s_)
        for g, ss in groupes.items():
            tx = []
            for s_ in ss:
                h = _esp(tr("{n}<br>{q:,.0f} modules requis", n=pos.loc[s_, "libelle"], q=req.get(s_, 0)))
                if not sp.empty and s_ in sp.index:
                    h += "<br>" + tr("échéance") + f" {sp.loc[s_, 'deadline']}"
                if plan:
                    fin = plan["site_completion"].get(s_)
                    h += ("<br>" + tr("fin du montage") + f" {fin:.0f}") if fin is not None else ""
                tx.append(h)
            size = [12 + 14 * (req.get(s_, 0) / req.max() if len(req) and req.max() else 0) for s_ in ss]
            fig.add_trace(Trace(
                lat=pos.loc[ss, "lat"], lon=pos.loc[ss, "lon"], mode="markers+text",
                name=tr(g) if g != "Sites" else tr("Sites de montage"),
                marker=dict(size=size, color=C_ETAT.get(g, C_SITE)), text=[s_ for s_ in ss],
                textposition="middle right", textfont=dict(size=11, color="#1f1f1f"),
                customdata=tx, hovertemplate="%{customdata}<extra></extra>"))

        fig.update_layout(
            **{CLE_CARTE: _vue(coord, STYLE[fond])},
            height=640, margin=dict(t=10, b=10, l=10, r=10),
            legend=dict(orientation="h", y=0.01, x=0.01, bgcolor="rgba(255,255,255,0.85)"))
        st.plotly_chart(fig, **PLEIN)
        st.caption(tr("Les liens suivent les routes. Épaisseur : quantité livrée (fournisseurs → usine : part du "
                      "calendrier d'approvisionnement de l'instance ; usine → sites : modules livrés par le plan, ou "
                      "modules requis en mode réseau seul). Petits points : flux en cours. Survoler les points au "
                      "milieu des liens pour le détail. Fond de carte © OpenStreetMap, © CARTO (nécessite une "
                      "connexion Internet)."))

    # Tableau récapitulatif par site
    if plan and not T.empty:
        tab = pd.DataFrame({
            tr("Libellé"): [pos.loc[s_, "libelle"] for s_ in sites],
            tr("Temps de trajet"): [tt.get(s_) for s_ in sites],
            tr("Modules livrés (t)"): [T[(T["Site"] == s_) & (T["Arrive"] <= t)]["Qty"].sum() for s_ in sites],
            tr("Modules requis"): [req.get(s_, 0) for s_ in sites],
            tr("Voyages"): [T[T["Site"] == s_][["Vehicle", "Depart"]].drop_duplicates().shape[0] for s_ in sites],
            tr("1re arrivée"): [T[T["Site"] == s_]["Arrive"].min() for s_ in sites],
            tr("Dernière arrivée"): [T[T["Site"] == s_]["Arrive"].max() for s_ in sites],
            tr("Fin du montage"): [plan["site_completion"].get(s_) for s_ in sites],
            tr("Échéance"): [sp["deadline"].get(s_) if not sp.empty else None for s_ in sites],
            tr("État à t"): [tr(etats[s_]) if etats[s_] else None for s_ in sites],
        }, index=sites)
        tab[tr("Marge")] = tab[tr("Échéance")] - tab[tr("Fin du montage")]
        st.dataframe(tab, **PLEIN)

    # Tableau des liaisons (routes et flux)
    lig = []
    for (a_n, b_n), r in rts.items():
        fx = flux.get((a_n, b_n), {})
        lig.append({
            tr("Liaison"): "%s → %s" % (pos.loc[a_n, "libelle"] if a_n != "factory" else tr("Usine"),
                                        pos.loc[b_n, "libelle"] if b_n != "factory" else tr("Usine")),
            tr("Flux"): tr("matières → usine") if r["type"] == "appro" else tr("modules → chantier"),
            tr("Distance (km)"): round(r["km"]), tr("Durée route (h)"): round(r["h"], 1),
            tr("Axes"): ", ".join(r.get("axes", [])) or "—", tr("Tracé"): tr(r["source"]),
            tr("Livré à t"): fx.get("q", 0.0), tr("Total"): fx.get("qt", 0.0),
            tr("En route à t"): fx.get("transit", 0.0), tr("Voyages"): fx.get("voyages", 0)})
    with st.expander("🛣️ " + tr("Liaisons : routes et flux"), expanded=False):
        st.dataframe(pd.DataFrame(lig), hide_index=True, **PLEIN)
        st.caption(tr("Pour les fournisseurs, « En route » = quantités livrées dans les prochaines périodes "
                      "(calendrier de l'instance) ; pour les chantiers, modules dans les camions chargés."))

    # Lecture : avancer d'un pas puis réafficher
    if plan and st.session_state.get("carte_play"):
        time.sleep(0.6)
        nxt = t + int(st.session_state.get("carte_pas", 5))
        if nxt >= t_max:
            nxt = t_max
            st.session_state["carte_play"] = False
        st.session_state["_carte_t_next"] = nxt
        st.rerun()
