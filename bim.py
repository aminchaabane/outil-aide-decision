"""Module BIM (IFC) : maquettes numériques des sites, lecture IFC en Python pur, visionneuse 3D
(web-ifc + three.js dans le navigateur) et lien entre les éléments IFC et les activités / modules
du modèle GA-SSGS.

Choix techniques (compatibilité Python 3.8 + Streamlit Community Cloud) :
- pas d'ifcopenshell (aucune roue Python 3.8 sur PyPI) : la sémantique (étages, éléments, Psets,
  quantités) est lue par un petit analyseur STEP (ISO 10303-21) écrit ici ;
- la géométrie est calculée dans le navigateur par web-ifc (WebAssembly), dans un composant
  Streamlit statique (composants/ifc_viewer) : rien à compiler, rien à installer côté serveur.
"""
import base64
import hashlib
import io
import json
import os
import pickle
import re
import uuid

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from i18n import tr, choix_memo

ICI = os.path.dirname(os.path.abspath(__file__))
_viewer = components.declare_component("ifc_viewer", path=os.path.join(ICI, "composants", "ifc_viewer"))

# couleurs (RVB 0–1, alpha)
C_FINI = [0.18, 0.62, 0.35, 1.0]
C_COURS = [0.12, 0.44, 0.82, 1.0]
C_AFAIRE = [0.62, 0.67, 0.74, 0.13]
C_SANS = [0.80, 0.80, 0.80, 0.55]
C_MODULES = [[0.12, 0.44, 0.82], [0.91, 0.55, 0.13], [0.18, 0.62, 0.35], [0.78, 0.26, 0.36],
             [0.48, 0.36, 0.75], [0.10, 0.62, 0.66], [0.60, 0.50, 0.30], [0.85, 0.40, 0.65]]
PROP_ACT = ("activite", "activité", "activity", "ga_activity", "task", "tâche", "tache")
PROP_MOD = ("module", "ga_module", "module_type")


# ============================================================================
# GUID IFC (22 caractères, base 64 propre à l'IFC)
# ============================================================================
_B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def guid_ifc(graine=None):
    n = uuid.uuid5(uuid.NAMESPACE_URL, graine).int if graine else uuid.uuid4().int
    car = [_B64[n >> 126]]
    for i in range(20, -1, -1):
        car.append(_B64[(n >> (6 * i)) & 63])
    return "".join(car)


# ============================================================================
# LECTURE STEP (ISO 10303-21)
# ============================================================================
_RE_ENT = re.compile(r"#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\(((?:[^;']|'(?:[^']|'')*')*)\)\s*;", re.S)
_RE_SCHEMA = re.compile(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'", re.I)


def _decode_chaine(s):
    s = s.replace("''", "'")
    if "\\" not in s:
        return s

    def x2(m):
        h = m.group(1)
        return "".join(chr(int(h[i:i + 4], 16)) for i in range(0, len(h), 4))
    s = re.sub(r"\\X2\\([0-9A-Fa-f]+)\\X0\\", x2, s)
    s = re.sub(r"\\X\\([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]).decode("latin-1"), s)
    s = re.sub(r"\\S\\(.)", lambda m: chr(ord(m.group(1)) + 128), s)
    return s


class _Ref(int):
    """Référence #n vers une autre entité."""


def _analyser(txt):
    """Analyse la liste d'arguments d'une entité STEP → liste Python."""
    i, n = 0, len(txt)

    def valeur():
        nonlocal i
        while i < n and txt[i] in " \r\n\t":
            i += 1
        c = txt[i]
        if c == "(":
            i += 1
            return liste(")")
        if c == "'":
            j = i + 1
            while True:
                k = txt.index("'", j)
                if k + 1 < n and txt[k + 1] == "'":
                    j = k + 2
                    continue
                break
            s = txt[i + 1:k]
            i = k + 1
            return _decode_chaine(s)
        if c == "#":
            j = i + 1
            while j < n and txt[j].isdigit():
                j += 1
            r = _Ref(int(txt[i + 1:j]))
            i = j
            return r
        if c == "$" or c == "*":
            i += 1
            return None
        if c == ".":
            j = txt.index(".", i + 1)
            e = txt[i + 1:j]
            i = j + 1
            return {"T": True, "F": False}.get(e, e)
        if c.isalpha():  # valeur typée : IFCLABEL('x')
            j = i
            while txt[j] not in "(":
                j += 1
            typ = txt[i:j].strip()
            i = j + 1
            v = liste(")")
            return (typ, v[0] if len(v) == 1 else v)
        j = i
        while j < n and txt[j] not in ",)":
            j += 1
        tok = txt[i:j].strip()
        i = j
        try:
            return int(tok)
        except ValueError:
            try:
                return float(tok)
            except ValueError:
                return tok

    def liste(fin):
        nonlocal i
        out = []
        while True:
            while i < n and txt[i] in " \r\n\t":
                i += 1
            if i >= n:
                return out
            if txt[i] == fin:
                i += 1
                return out
            out.append(valeur())
            while i < n and txt[i] in " \r\n\t":
                i += 1
            if i < n and txt[i] == ",":
                i += 1
    return liste("\0")


def _val(x):
    if isinstance(x, tuple):
        return x[1]
    return x


_SPATIAL = {"IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCSPACE", "IFCPROJECT", "IFCFACILITY",
            "IFCFACILITYPART", "IFCBRIDGE", "IFCROAD", "IFCRAILWAY"}
_NOMS = {}


def nom_type(t):
    """IFCBUILDINGELEMENTPROXY → IfcBuildingElementProxy (approximation lisible)."""
    if t in _NOMS:
        return _NOMS[t]
    connus = ["Building", "Element", "Proxy", "Storey", "Wall", "Standard", "Case", "Slab", "Beam", "Column",
              "Footing", "Roof", "Stair", "Flight", "Railing", "Window", "Door", "Covering", "Plate", "Member",
              "Pile", "Ramp", "Curtain", "Furnishing", "Furniture", "Flow", "Segment", "Terminal", "Fitting",
              "Distribution", "Opening", "Space", "Site", "Mechanical", "Fastener", "Reinforcing", "Bar", "Mesh",
              "Assembly", "Part", "Chimney", "Shading", "Device", "Discrete", "Accessory", "Transport",
              "Virtual", "Geographic", "Civil", "Energy", "Conversion", "Controller", "Storage", "Moving",
              "Treatment", "Flow", "Fire", "Suppression", "Sanitary", "Light", "Fixture", "Air", "Pipe", "Duct",
              "Cable", "Carrier", "Junction", "Tendon", "Anchor", "Deep", "Foundation", "Bearing", "Course",
              "Earthworks", "Fill", "Cut", "Kerb", "Pavement", "Rail", "Sign", "Signal", "Track", "Surface",
              "Feature", "Vibration", "Isolator", "Damper", "Impact", "Protective", "Mobile", "Telecom",
              "Alarm", "Sensor", "Actuator", "Unitary", "Equipment", "Outlet", "Switching", "Panel",
              "Appliance", "Audio", "Visual", "Communications", "Motor", "Connection", "Protective",
              "Electric", "Generator", "Heat", "Exchanger", "Pump", "Valve", "Tank", "Boiler", "Chiller", "Coil"]
    s = t[3:].lower() if t.upper().startswith("IFC") else t.lower()
    out, k = "", 0
    while k < len(s):
        for m in sorted(connus, key=len, reverse=True):
            if s.startswith(m.lower(), k):
                out += m
                k += len(m)
                break
        else:
            out += s[k].upper() if not out or not out[-1].isalpha() or k == 0 else s[k]
            k += 1
    _NOMS[t] = "Ifc" + out
    return _NOMS[t]


def lire_ifc(contenu):
    """Lit un fichier IFC (octets ou texte) → dict {schema, projet, etages (DataFrame), elements (DataFrame)}.

    Lecture sémantique seulement (sans géométrie) : type, nom, étage, Psets, quantités de base.
    """
    if isinstance(contenu, bytes):
        contenu = contenu.decode("utf-8", errors="replace")
    m = _RE_SCHEMA.search(contenu[:5000])
    schema = m.group(1) if m else "?"
    deb = contenu.find("DATA;")
    data = contenu[deb:] if deb >= 0 else contenu
    brut = {}
    for m in _RE_ENT.finditer(data):
        brut[int(m.group(1))] = (m.group(2).upper(), m.group(3))
    cache = {}

    def args(i):
        if i not in cache:
            cache[i] = _analyser(brut[i][1])
        return cache[i]

    par_type = {}
    for i, (t, _) in brut.items():
        par_type.setdefault(t, []).append(i)

    projet = ""
    for i in par_type.get("IFCPROJECT", []):
        a = args(i)
        projet = a[2] or a[5] or ""

    # spatial : agrégation et contenance
    parent = {}
    for i in par_type.get("IFCRELAGGREGATES", []):
        a = args(i)
        for r in a[5] or []:
            parent[int(r)] = int(a[4])
    for i in par_type.get("IFCRELNESTS", []):
        a = args(i)
        for r in a[5] or []:
            parent.setdefault(int(r), int(a[4]))
    contenu_dans = {}
    for i in par_type.get("IFCRELCONTAINEDINSPATIALSTRUCTURE", []):
        a = args(i)
        for r in a[4] or []:
            contenu_dans[int(r)] = int(a[5])

    etages = []
    for i in par_type.get("IFCBUILDINGSTOREY", []):
        a = args(i)
        elev = a[9] if len(a) > 9 and isinstance(a[9], (int, float)) else None
        etages.append({"id": i, "GlobalId": a[0], "Étage": a[2] or a[7] or "#%d" % i, "Élévation": elev})
    et_df = pd.DataFrame(etages, columns=["id", "GlobalId", "Étage", "Élévation"])
    if not et_df.empty:
        et_df = et_df.sort_values(["Élévation", "id"], na_position="last").reset_index(drop=True)
        et_df["rang"] = range(len(et_df))
    nom_etage = dict(zip(et_df["id"], et_df["Étage"])) if not et_df.empty else {}
    rang_etage = dict(zip(et_df["id"], et_df["rang"])) if not et_df.empty else {}

    def etage_de(i, prof=0):
        s = contenu_dans.get(i)
        if s is None and i in parent and prof < 6:
            return etage_de(parent[i], prof + 1)
        while s is not None and s not in nom_etage and prof < 6:
            s = contenu_dans.get(s, parent.get(s))
            prof += 1
        return s

    # éléments = produits avec représentation, non spatiaux
    elements = set(contenu_dans) | {k for k in parent if brut.get(k, ("",))[0] not in _SPATIAL}
    elements = {e for e in elements if e in brut and brut[e][0] not in _SPATIAL
                and not brut[e][0].startswith("IFCREL")}
    # enlever les assemblages dont les parties sont aussi listées
    parents_elem = {parent[e] for e in elements if e in parent and parent[e] in elements}

    # propriétés et quantités
    props = {}
    for i in par_type.get("IFCRELDEFINESBYPROPERTIES", []):
        a = args(i)
        pdef = a[5]
        if pdef is None or int(pdef) not in brut:
            continue
        t, _ = brut[int(pdef)]
        pa = args(int(pdef))
        vals = {}
        if t == "IFCPROPERTYSET":
            for p in pa[4] or []:
                if int(p) in brut and brut[int(p)][0] == "IFCPROPERTYSINGLEVALUE":
                    q = args(int(p))
                    vals[q[0]] = _val(q[2])
        elif t == "IFCELEMENTQUANTITY":
            for p in pa[5] or []:
                if int(p) in brut and brut[int(p)][0].startswith("IFCQUANTITY"):
                    q = args(int(p))
                    vals[q[0]] = q[3]
        else:
            continue
        for o in a[4] or []:
            props.setdefault(int(o), {}).setdefault(pa[2] or "?", {}).update(vals)

    lignes = []
    for ordre, e in enumerate(sorted(elements)):
        if e in parents_elem:
            continue
        a = args(e)
        s = etage_de(e)
        pr = props.get(e, {})
        if e in parent and parent[e] in props:  # Psets de l'assemblage parent hérités
            pr = dict(props[parent[e]], **pr)
        plat = {}
        for ps, vals in pr.items():
            for k, v in vals.items():
                plat[(ps, k)] = v
        act = next((v for (ps, k), v in plat.items() if str(k).lower() in PROP_ACT and v not in (None, "")), None)
        mod = next((v for (ps, k), v in plat.items() if str(k).lower() in PROP_MOD and v not in (None, "")), None)
        vol = next((v for (ps, k), v in plat.items() if "volume" in str(k).lower() and isinstance(v, (int, float))),
                   None)
        lignes.append({"GlobalId": a[0] if a and isinstance(a[0], str) else "#%d" % e,
                       "Type": nom_type(brut[e][0]), "Nom": a[2] if len(a) > 2 else None,
                       "ObjectType": a[4] if len(a) > 4 and isinstance(a[4], str) else None,
                       "Étage": nom_etage.get(s, "—"), "rang_etage": rang_etage.get(s, 10 ** 6),
                       "Module (Pset)": mod, "Activité (Pset)": act, "Volume (m³)": vol,
                       "Psets": "; ".join(sorted(pr)), "_id": e})
    el = pd.DataFrame(lignes, columns=["GlobalId", "Type", "Nom", "ObjectType", "Étage", "rang_etage",
                                       "Module (Pset)", "Activité (Pset)", "Volume (m³)", "Psets", "_id"])
    el = el.sort_values(["rang_etage", "_id"]).reset_index(drop=True)
    return {"schema": schema, "projet": projet, "etages": et_df, "elements": el}


# ============================================================================
# MAQUETTE D'EXEMPLE (IFC4) GÉNÉRÉE À PARTIR DE L'INSTANCE
# ============================================================================
def _forme(module):
    """(type IFC, enum, lx, ly, lz, décalage x, décalage y) d'un module selon son nom."""
    m = str(module).lower()
    if "floor" in m or "slab" in m or "plancher" in m or "dalle" in m:
        return "IFCSLAB", ".FLOOR.", 5.8, 4.3, 0.3, 0.0, 0.0
    if "roof" in m or "toit" in m:
        return "IFCSLAB", ".ROOF.", 5.8, 4.3, 0.35, 0.0, 0.0
    if "wall" in m or "mur" in m:
        return "IFCWALL", ".NOTDEFINED.", 5.8, 0.25, 3.0, 0.0, 2.0
    if "toilet" in m or "pod" in m or "bath" in m or "salle" in m:
        return "IFCBUILDINGELEMENTPROXY", ".ELEMENT.", 2.4, 2.4, 3.0, -1.6, -0.8
    return "IFCBUILDINGELEMENTPROXY", ".ELEMENT.", 5.6, 4.1, 3.0, 0.0, 0.0


def _tri_naturel(x):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(x))]


def ordre_activites(f, site):
    """Activités du site dans un ordre compatible avec les précédences (tri topologique stable)."""
    ap = f.get("assembly_params")
    acts = sorted({str(a) for a in ap[ap["site"].astype(str) == site]["activity"]}, key=_tri_naturel) \
        if ap is not None else []
    if not acts and "req_modules" in f:
        r = f["req_modules"]
        acts = sorted({str(a) for a in r[r["site"].astype(str) == site]["activity"]}, key=_tri_naturel)
    pr = f.get("precedence_assembly")
    pred = {a: set() for a in acts}
    if pr is not None:
        for _, l in pr[pr["site"].astype(str) == site].iterrows():
            if str(l["activity2"]) in pred and str(l["activity1"]) in pred:
                pred[str(l["activity2"])].add(str(l["activity1"]))
    out, fait = [], set()
    while len(out) < len(acts):
        libres = [a for a in acts if a not in fait and pred[a] <= fait]
        if not libres:  # cycle : on garde l'ordre naturel
            libres = [a for a in acts if a not in fait]
        out.append(libres[0])
        fait.add(libres[0])
    return out


def _categorie(module):
    """Catégorie d'un module selon son nom : plancher, mur, toit, cellule (salle de bain) ou volumétrique."""
    m = str(module).lower()
    if "floor" in m or "slab" in m or "plancher" in m or "dalle" in m:
        return "plancher"
    if "roof" in m or "toit" in m:
        return "toit"
    if "wall" in m or "mur" in m or "facade" in m or "façade" in m:
        return "mur"
    if "toilet" in m or "pod" in m or "bath" in m or "salle" in m:
        return "cellule"
    return "volume"


def generer_ifc(f, site, nom_projet="Projet modulaire", par_etage=8):
    """Maquette IFC4 d'un bâtiment modulaire pour un site, construite à partir de req_modules.

    Chaque unité de module requise devient un élément : panneaux de plancher → dalles d'étage, panneaux de
    mur → murs extérieurs (avec fenêtres, et la porte d'entrée au rez-de-chaussée, percés par de vraies
    ouvertures IFC), modules volumétriques et cellules → modules dans l'enveloppe. S'y ajoutent les
    éléments d'architecture nécessaires à un bâtiment complet : fondations, toiture à deux pans, pignons, et
    l'enveloppe manquante si l'instance n'a pas de panneaux. Pset « GA_SSGS » : Site, Activite, Module,
    Unite, Origine. Les fenêtres et la porte suivent l'activité de leur mur ; la toiture, la dernière
    activité ; les fondations, la première."""
    import math
    req = f["req_modules"]
    req = req[req["site"].astype(str) == site]
    lignes, n = [], [0]

    def E(txt):
        n[0] += 1
        lignes.append("#%d=%s;" % (n[0], txt))
        return "#%d" % n[0]

    def G(*cle):
        return "'%s'" % guid_ifc("|".join(map(str, (site,) + cle)))

    def S(s):
        s = str(s).replace("'", "''")
        return "'" + "".join(c if ord(c) < 128 else "\\X2\\%04X\\X0\\" % ord(c) for c in s) + "'"

    def P3(x, y, z):
        return E("IFCCARTESIANPOINT((%.3f,%.3f,%.3f))" % (x, y, z))

    o = P3(0, 0, 0)
    dz, dx = E("IFCDIRECTION((0.,0.,1.))"), E("IFCDIRECTION((1.,0.,0.))")
    dy = E("IFCDIRECTION((0.,1.,0.))")
    ax0 = E("IFCAXIS2PLACEMENT3D(%s,%s,%s)" % (o, dz, dx))
    ax_x = E("IFCAXIS2PLACEMENT3D(%s,%s,%s)" % (o, dx, dy))  # extrusion selon X, profil dans le plan (Y, Z)
    ctx = E("IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,%s,$)" % ax0)
    body = E("IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,%s,$,.MODEL_VIEW.,$)" % ctx)
    u1 = E("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    u2 = E("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    u3 = E("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    un = E("IFCUNITASSIGNMENT((%s,%s,%s))" % (u1, u2, u3))
    proj = E("IFCPROJECT(%s,$,%s,%s,$,$,$,(%s),%s)" % (
        G("projet"), S(nom_projet), S("Maquette d'exemple générée depuis l'instance GA-SSGS"), ctx, un))
    pl_site = E("IFCLOCALPLACEMENT($,%s)" % ax0)
    isite = E("IFCSITE(%s,$,%s,$,$,%s,$,$,.ELEMENT.,$,$,$,$,$)" % (G("site"), S(site), pl_site))
    pl_bat = E("IFCLOCALPLACEMENT(%s,%s)" % (pl_site, ax0))
    bat = E("IFCBUILDING(%s,$,%s,$,$,%s,$,$,.ELEMENT.,$,$,$)" % (G("bat"), S("Bâtiment " + site), pl_bat))
    E("IFCRELAGGREGATES(%s,$,$,$,%s,(%s))" % (G("ag1"), proj, isite))
    E("IFCRELAGGREGATES(%s,$,$,$,%s,(%s))" % (G("ag2"), isite, bat))

    styles = {}

    def style(nom, rgb, transp=0.0):
        if nom not in styles:
            col = E("IFCCOLOURRGB($,%.3f,%.3f,%.3f)" % tuple(rgb))
            sh = E("IFCSURFACESTYLESHADING(%s,%.2f)" % (col, transp))
            styles[nom] = E("IFCSURFACESTYLE(%s,.BOTH.,(%s))" % (S(nom), sh))
        return styles[nom]

    # ---------------- programme : unités de modules dans l'ordre des activités ----------------
    acts = ordre_activites(f, site)
    act_mod = {a: [] for a in acts}
    for _, l in req.iterrows():
        act_mod.setdefault(str(l["activity"]), []).append((str(l["module"]), int(l["quantity"])))
    unites = []  # (activité, module, n° d'unité, catégorie)
    for a in acts:
        for mod, q in act_mod.get(a, []):
            for u in range(q):
                unites.append((a, mod, u + 1, _categorie(mod)))
    par_cat = {c: [x for x in unites if x[3] == c] for c in ("plancher", "mur", "toit", "cellule", "volume")}
    mods = list(dict.fromkeys(x[1] for x in unites))
    rgb_mod = {m: C_MODULES[i % len(C_MODULES)] for i, m in enumerate(mods)}
    premiere = acts[0] if acts else "—"
    derniere = acts[-1] if acts else "—"

    # ---------------- gabarit du bâtiment ----------------
    cols, rows = 4, 2
    lx_s, ly_s, h_et, ep, ep_dalle = 6.2, 4.7, 3.3, 0.3, 0.3
    W, D = cols * lx_s + 2 * ep, rows * ly_s + 2 * ep
    vol = par_cat["volume"] + par_cat["cellule"]
    n_et = max(1, int(math.ceil(len(vol) / float(cols * rows)))) if vol else \
        max(1, int(math.ceil(len(par_cat["plancher"]) / 4.0)))

    def repartir(liste):
        """Répartit une liste d'unités sur les étages, dans l'ordre."""
        out = {k: [] for k in range(n_et)}
        for i, x in enumerate(liste):
            out[min(n_et - 1, i * n_et // max(len(liste), 1))].append(x)
        return out

    vol_et = {k: vol[k * cols * rows:(k + 1) * cols * rows] for k in range(n_et)}
    pl_et, mur_et = repartir(par_cat["plancher"]), repartir(par_cat["mur"])

    def act_etage(k):
        """Activité « de référence » d'un étage pour les éléments ajoutés (premier module posé à cet étage)."""
        for lst in (pl_et[k], vol_et.get(k, []), mur_et[k]):
            if lst:
                return lst[0][0]
        return premiere

    etages, contenus = {}, {}

    def etage(k):
        if k not in etages:
            pt = P3(0, 0, k * h_et)
            pl = E("IFCLOCALPLACEMENT(%s,%s)" % (pl_bat, E("IFCAXIS2PLACEMENT3D(%s,$,$)" % pt)))
            nom = "Niveau %d" % k if k else "Rez-de-chaussée"
            if k == n_et:
                nom = "Comble et toiture"
            etages[k] = (E("IFCBUILDINGSTOREY(%s,$,%s,$,$,%s,$,$,.ELEMENT.,%.2f)" % (
                G("etage", k), S(nom), pl, k * h_et)), pl)
            contenus[k] = []
        return etages[k]

    def placement(parent_pl, x, y, z):
        return E("IFCLOCALPLACEMENT(%s,%s)" % (parent_pl, E("IFCAXIS2PLACEMENT3D(%s,$,$)" % P3(x, y, z))))

    def boite(lx, ly, lz):
        """Solide extrudé : rectangle lx × ly centré sur l'origine locale, hauteur lz."""
        p2 = E("IFCAXIS2PLACEMENT2D(%s,$)" % E("IFCCARTESIANPOINT((0.,0.))"))
        prof = E("IFCRECTANGLEPROFILEDEF(.AREA.,$,%s,%.3f,%.3f)" % (p2, lx, ly))
        return E("IFCEXTRUDEDAREASOLID(%s,%s,%s,%.3f)" % (prof, ax0, dz, lz))

    def prisme(points, longueur):
        """Profil polygonal dans le plan (Y, Z), extrudé selon X."""
        pts = [E("IFCCARTESIANPOINT((%.3f,%.3f))" % p) for p in points]
        poly = E("IFCPOLYLINE((%s))" % ",".join(pts + [pts[0]]))
        prof = E("IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,%s)" % poly)
        return E("IFCEXTRUDEDAREASOLID(%s,%s,%s,%.3f)" % (prof, ax_x, dz, longueur))

    def forme(sol, sty):
        E("IFCSTYLEDITEM(%s,(%s),$)" % (sol, sty))
        rep = E("IFCSHAPEREPRESENTATION(%s,'Body','SweptSolid',(%s))" % (body, sol))
        return E("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))" % rep)

    def psets(el, cle, a, module, unite, origine, vol_m3):
        pv = [E("IFCPROPERTYSINGLEVALUE(%s,$,IFCLABEL(%s),$)" % (S(x), S(y)))
              for x, y in (("Site", site), ("Activite", a), ("Module", module), ("Unite", unite),
                           ("Origine", origine))]
        ps = E("IFCPROPERTYSET(%s,$,'GA_SSGS',$,(%s))" % (G("ps", *cle), ",".join(pv)))
        E("IFCRELDEFINESBYPROPERTIES(%s,$,$,$,(%s),%s)" % (G("rp", *cle), el, ps))
        if vol_m3:
            qv = E("IFCQUANTITYVOLUME('NetVolume',$,$,%.3f,$)" % vol_m3)
            qs = E("IFCELEMENTQUANTITY(%s,$,'Qto_GA_SSGS',$,$,(%s))" % (G("qs", *cle), qv))
            E("IFCRELDEFINESBYPROPERTIES(%s,$,$,$,(%s),%s)" % (G("rq", *cle), el, qs))

    def element(k, typ, attrs_fin, nom, otype, pl, pds, a, module, unite, origine, vol_m3, cle):
        el = E("%s(%s,$,%s,$,%s,%s,%s,$,%s)" % (typ, G("el", *cle), S(nom), S(otype), pl, pds, attrs_fin))
        contenus[k].append(el)
        psets(el, cle, a, module, unite, origine, vol_m3)
        return el

    MOD, AJ = "module du modèle", "architecture (ajouté)"
    st_mur = style("Façade", [0.87, 0.84, 0.77])
    st_dalle = style("Dalle", [0.72, 0.72, 0.74])
    st_vitre = style("Vitrage", [0.55, 0.74, 0.90], 0.45)
    st_porte = style("Porte", [0.42, 0.28, 0.18])
    st_toit = style("Toiture", [0.42, 0.20, 0.16])
    st_fond = style("Fondations", [0.55, 0.55, 0.55])

    # ---------------- fondations ----------------
    _, pl0 = etage(0)
    pl = placement(pl0, W / 2, D / 2, -0.8)
    element(0, "IFCFOOTING", ".STRIP_FOOTING.", "Fondations", "Fondations", pl,
            forme(boite(W + 0.8, D + 0.8, 0.8), st_fond), premiere, "—", "1", AJ, (W + .8) * (D + .8) * .8,
            ("fond",))

    for k in range(n_et):
        _, plk = etage(k)
        # ---- dalles (panneaux de plancher) : bandes selon X ----
        dalles = pl_et[k] or [(act_etage(k), None, 1, "plancher")]
        nb = len(dalles)
        larg = (W - 2 * ep) / nb
        for i, (a, mod, u, _c) in enumerate(dalles):
            x = ep + larg * (i + 0.5)
            pl = placement(plk, x, D / 2, 0.0)
            sty = st_dalle
            element(k, "IFCSLAB", ".FLOOR.", "%s-%d" % (mod, u) if mod else "Dalle N%d" % k,
                    mod or "Dalle", pl, forme(boite(larg - 0.02, D - 2 * ep, ep_dalle), sty), a, mod or "—",
                    str(u), MOD if mod else AJ, larg * (D - 2 * ep) * ep_dalle, ("dalle", k, i))
        # ---- modules volumétriques et cellules ----
        for i, (a, mod, u, cat) in enumerate(vol_et.get(k, [])):
            cx = ep + (i % cols + 0.5) * lx_s
            cy = ep + (i // cols + 0.5) * ly_s
            if cat == "cellule":
                lx, ly = 2.4, 2.4
                cx, cy = cx - lx_s / 2 + 1.5, cy - ly_s / 2 + 1.5
            else:
                lx, ly = lx_s - 0.3, ly_s - 0.3
            lz = h_et - ep_dalle - 0.15
            pl = placement(plk, cx, cy, ep_dalle)
            element(k, "IFCBUILDINGELEMENTPROXY", ".ELEMENT.", "%s-%d" % (mod, u), mod, pl,
                    forme(boite(lx, ly, lz), style(mod, rgb_mod[mod])), a, mod, str(u), MOD, lx * ly * lz,
                    ("vol", k, i))
        # ---- murs extérieurs (panneaux de mur), avec fenêtres et porte ----
        murs = mur_et[k]
        cotes = [("S", W), ("E", D), ("N", W), ("O", D)]
        perim = 2 * (W + D)
        if murs:
            nb_cote = [max(1, int(round(len(murs) * L / perim))) for _, L in cotes]
            while sum(nb_cote) > len(murs) and max(nb_cote) > 1:
                nb_cote[nb_cote.index(max(nb_cote))] -= 1
            while sum(nb_cote) < len(murs):
                nb_cote[[0, 2, 1, 3][sum(nb_cote) % 4]] += 1
        else:
            nb_cote = [1, 1, 1, 1]
        it = iter(murs)
        for c, ((cote, L), nbc) in enumerate(zip(cotes, nb_cote)):
            lseg = L / nbc
            for j in range(nbc):
                x = next(it, None)
                if x is not None and len(murs) < 4 and c >= len(murs):
                    x = None
                a, mod, u = (x[0], x[1], x[2]) if x else (act_etage(k), None, 1)
                s0 = lseg * j
                if cote == "S":
                    cx, cy, lx, ly = s0 + lseg / 2, ep / 2, lseg, ep
                elif cote == "N":
                    cx, cy, lx, ly = W - s0 - lseg / 2, D - ep / 2, lseg, ep
                elif cote == "E":
                    cx, cy, lx, ly = W - ep / 2, s0 + lseg / 2, ep, lseg
                else:
                    cx, cy, lx, ly = ep / 2, D - s0 - lseg / 2, ep, lseg
                pl = placement(plk, cx, cy, 0.0)
                cle = ("mur", k, c, j)
                mur = element(k, "IFCWALL", ".SOLIDWALL.", "%s-%d" % (mod, u) if mod else "Mur %s N%d" % (cote, k),
                              mod or "Mur extérieur", pl, forme(boite(lx, ly, h_et), st_mur), a, mod or "—", str(u),
                              MOD if mod else AJ, lx * ly * h_et, cle)
                # baies : fenêtres réparties sur le segment ; porte d'entrée au centre de la façade sud du RDC
                nf = max(1, int(lseg // 3.1))
                for b in range(nf):
                    t = (b + 0.5) / nf - 0.5  # position relative le long du segment
                    porte = (k == 0 and cote == "S" and j == nb_cote[0] // 2 and b == nf // 2)
                    wl, hl, z0 = (1.4, 2.2, 0.0) if porte else (1.4, 1.5, 0.9)
                    if cote in ("S", "N"):
                        ox, oy, olx, oly, glx, gly = cx + t * lseg, cy, wl, ep + 0.2, wl, 0.08
                    else:
                        ox, oy, olx, oly, glx, gly = cx, cy + t * lseg, ep + 0.2, wl, 0.08, wl
                    plo = placement(plk, ox, oy, z0)
                    ouv = E("IFCOPENINGELEMENT(%s,$,'Baie',$,$,%s,%s,$,.OPENING.)" % (
                        G("ouv", *(cle + (b,))), plo, forme(boite(olx, oly, hl), st_vitre)))
                    E("IFCRELVOIDSELEMENT(%s,$,$,$,%s,%s)" % (G("vd", *(cle + (b,))), mur, ouv))
                    plf = placement(plk, ox, oy, z0)
                    if porte:
                        fen = element(k, "IFCDOOR", "%.2f,%.2f,.DOOR.,.SINGLE_SWING_LEFT.,$" % (hl, wl),
                                      "Porte d'entrée", "Porte", plf,
                                      forme(boite(max(glx, .06) if cote in ("S", "N") else glx,
                                                  gly if cote in ("S", "N") else max(gly, .06), hl), st_porte),
                                      a, "—", "1", AJ, None, cle + ("p",))
                    else:
                        fen = element(k, "IFCWINDOW", "%.2f,%.2f,.WINDOW.,.SINGLE_PANEL.,$" % (hl, wl),
                                      "Fenêtre %s N%d-%d-%d" % (cote, k, j + 1, b + 1), "Fenêtre", plf,
                                      forme(boite(glx, gly, hl), st_vitre), a, "—", "1", AJ, None, cle + (b,))
                    E("IFCRELFILLSELEMENT(%s,$,$,$,%s,%s)" % (G("fi", *(cle + (b,))), ouv, fen))

    # ---------------- comble : dalle haute, toiture à deux pans et pignons ----------------
    kt = n_et
    _, plt = etage(kt)
    toits = par_cat["toit"] or [(derniere, None, 1, "toit")]
    a_toit = toits[-1][0]
    pl = placement(plt, W / 2, D / 2, 0.0)
    element(kt, "IFCSLAB", ".ROOF.", "Dalle haute", "Dalle haute", pl,
            forme(boite(W, D, ep_dalle), st_dalle), toits[0][0], "—", "1", AJ, W * D * ep_dalle, ("dalle_haute",))
    R, deb, epr = 0.36 * D, 0.6, 0.3
    z0 = ep_dalle
    nb = len(toits)
    for i, (a, mod, u, _c) in enumerate(toits):  # un pan de toiture (bande selon X) par panneau de toit
        x0, x1 = -deb + (W + 2 * deb) * i / nb, -deb + (W + 2 * deb) * (i + 1) / nb
        pl = placement(plt, x0, 0.0, z0)
        prof = [(-deb, -0.05), (D / 2, R), (D + deb, -0.05), (D + deb, -0.05 - epr), (D / 2, R - epr),
                (-deb, -0.05 - epr)]
        element(kt, "IFCSLAB", ".ROOF.", "%s-%d" % (mod, u) if mod else "Toiture", mod or "Toiture", pl,
                forme(prisme(prof, x1 - x0), st_toit), a, mod or "—", str(u), MOD if mod else AJ,
                (x1 - x0) * epr * 2 * math.hypot(D / 2 + deb, R), ("toit", i))
    for i, x0 in enumerate((0.0, W - ep)):
        pl = placement(plt, x0, 0.0, z0)
        prof = [(0.0, 0.0), (D, 0.0), (D / 2, R * D / (D + 2 * deb) * 0.98)]
        element(kt, "IFCWALL", ".GABLEWALL." if False else ".SOLIDWALL.", "Pignon %s" % ("O", "E")[i],
                "Pignon", pl, forme(prisme(prof, ep), st_mur), a_toit, "—", "1", AJ, D * R / 2 * ep,
                ("pignon", i))

    E("IFCRELAGGREGATES(%s,$,$,$,%s,(%s))" % (G("ag3"), bat, ",".join(etages[k][0] for k in sorted(etages))))
    for k in sorted(etages):
        if contenus[k]:
            E("IFCRELCONTAINEDINSPATIALSTRUCTURE(%s,$,$,$,(%s),%s)" % (G("ct", k), ",".join(contenus[k]),
                                                                       etages[k][0]))
    entete = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');\n"
              "FILE_NAME(%s,'2026-01-01T00:00:00',(''),(''),'outil-aide-decision','bim.py','');\n"
              "FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n" % S(site + ".ifc"))
    return entete + "\n".join(lignes) + "\nENDSEC;\nEND-ISO-10303-21;\n"


# ============================================================================
# FICHIERS PAR SITE
# ============================================================================
def dossier_bim(d_donnees, instance):
    return os.path.join(d_donnees, "bim", os.path.splitext(os.path.basename(instance))[0])


def fichiers_ifc(d_donnees, instance):
    d = dossier_bim(d_donnees, instance)
    if not os.path.isdir(d):
        return {}
    return {os.path.splitext(x)[0]: os.path.join(d, x) for x in sorted(os.listdir(d)) if x.lower().endswith(".ifc")}


def sites_instance(f):
    for feuille, col in (("site_parameters", "site"), ("assembly_params", "site"), ("req_modules", "site")):
        if feuille in f and col in f[feuille]:
            return sorted({str(s) for s in f[feuille][col]}, key=_tri_naturel)
    return []


@st.cache_data(show_spinner=False, max_entries=24)
def _lire(chemin, mtime):
    with open(chemin, "rb") as fh:
        b = fh.read()
    return lire_ifc(b), base64.b64encode(b).decode("ascii"), hashlib.md5(b).hexdigest()[:12]


def charger(chemin):
    return _lire(chemin, os.path.getmtime(chemin))


def chemin_lien(d_donnees, instance, site):
    return os.path.join(dossier_bim(d_donnees, instance), site + "_lien.csv")


def lien_elements(el, f, site, d_donnees, instance, plan=None):
    """GlobalId → activité. Priorité : table de lien enregistrée > Pset de l'IFC > répartition automatique
    (éléments triés par étage, répartis sur les activités du site au prorata des modules requis)."""
    lien, source = {}, pd.Series("auto", index=el["GlobalId"])
    acts = ordre_activites(f, site)
    if plan:
        deb = {d["Activity"]: d["Start"] for d in plan.get("assembly", []) if str(d["Site"]) == site}
        acts = sorted(acts, key=lambda a: (deb.get(a, 10 ** 9), acts.index(a)))
    req = f.get("req_modules")
    poids = {}
    if req is not None:
        r = req[req["site"].astype(str) == site]
        poids = r.groupby(r["activity"].astype(str))["quantity"].sum().to_dict()
    a_pond = [a for a in acts if poids.get(a, 0) > 0] or acts
    tot = sum(poids.get(a, 1) for a in a_pond) or 1
    n = len(el)
    if n and a_pond:
        bornes, cum = [], 0
        for a in a_pond:
            cum += poids.get(a, 1)
            bornes.append((cum / tot * n, a))
        j = 0
        for k, g in enumerate(el["GlobalId"]):
            while j < len(bornes) - 1 and k >= bornes[j][0] - 1e-9:
                j += 1
            lien[g] = bornes[j][1]
    for g, a in zip(el["GlobalId"], el["Activité (Pset)"]):
        if a not in (None, "") and str(a) in set(acts):
            lien[g] = str(a)
            source[g] = "Pset"
    ch = chemin_lien(d_donnees, instance, site)
    if os.path.exists(ch):
        t = pd.read_csv(ch, dtype=str)
        for g, a in zip(t["GlobalId"], t["activite"]):
            if g in lien and isinstance(a, str) and a:
                lien[g] = a
                source[g] = "table"
    return lien, source


def _etat(a, t, plan, site):
    if plan is None:
        return None
    for d in plan.get("assembly", []):
        if str(d["Site"]) == site and d["Activity"] == a:
            if d["Finish"] <= t:
                return "fini"
            return "cours" if d["Start"] <= t else "afaire"
    return "sans"


def visionneuse(b64, cle, couleurs=None, details=None, legende=None, hauteur=560, couleur_defaut=None, key=None):
    return _viewer(ifc=b64, cle=cle, couleurs=couleurs or {}, details=details or {}, legende=legende or [],
                   couleur_defaut=couleur_defaut, height=hauteur, txt_chargement=tr("Chargement de la maquette…"),
                   key=key, default=None)


# ============================================================================
# PAGE BUILD : MAQUETTES PAR SITE
# ============================================================================
def page_build_bim(ctx):
    nom, f, D_DONNEES, PLEIN = ctx["instance"], ctx["feuilles"], ctx["D_DONNEES"], ctx["PLEIN"]
    sites = sites_instance(f)
    if not sites:
        st.info(tr("L'instance ne contient aucun site."))
        return
    fic = fichiers_ifc(D_DONNEES, nom)
    d = dossier_bim(D_DONNEES, nom)
    st.caption(tr("Une maquette IFC (IFC2x3, IFC4 ou IFC4x3) par site. Les fichiers sont rangés dans "
                  "donnees/bim/{d}/ ; l'instance Excel n'est pas modifiée.", d=os.path.basename(d)))

    lignes = []
    for s in sites:
        if s in fic:
            r = charger(fic[s])[0]
            lignes.append({"Site": s, "Fichier": os.path.basename(fic[s]), "Schéma": r["schema"],
                           "Étages": len(r["etages"]), "Éléments": len(r["elements"]),
                           "Liés par Pset": int(r["elements"]["Activité (Pset)"].notna().sum()),
                           "Taille (ko)": round(os.path.getsize(fic[s]) / 1024)})
        else:
            lignes.append({"Site": s, "Fichier": "—", "Schéma": "", "Étages": None, "Éléments": None,
                           "Liés par Pset": None, "Taille (ko)": None})
    tab = pd.DataFrame(lignes)
    st.dataframe(tab.rename(columns=lambda c: tr(c)), hide_index=True, **PLEIN)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**" + tr("Importer une maquette IFC") + "**")
        s = st.selectbox(tr("Site"), sites, key="bim_site_imp")
        up = st.file_uploader(tr("Fichier .ifc"), type=["ifc"], key="bim_up_%s" % s)
        if up is not None and st.button(tr("Associer au site {s}", s=s), type="primary", key="bim_ok"):
            b = up.getvalue()
            if b"ISO-10303-21" not in b[:200]:
                st.error(tr("Ce fichier n'est pas un IFC au format STEP (.ifc)."))
            else:
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, s + ".ifc"), "wb") as fh:
                    fh.write(b)
                st.success(tr("Maquette enregistrée pour {s}.", s=s))
                st.rerun()
    with c2:
        st.markdown("**" + tr("Maquettes d'exemple") + "**")
        st.caption(tr("Génère, pour chaque site sans maquette, un bâtiment modulaire IFC4 à partir de la feuille "
                      "req_modules : panneaux de plancher → dalles, panneaux de mur → façades percées de fenêtres "
                      "(porte au rez-de-chaussée), modules volumétriques à l'intérieur, plus fondations, toiture à "
                      "deux pans et pignons. Un Pset « GA_SSGS » (Activite, Module, Origine) fait le lien avec le "
                      "modèle."))
        ecraser = st.checkbox(tr("Remplacer aussi les maquettes existantes"), key="bim_ecr")
        if st.button(tr("Générer les maquettes d'exemple"), key="bim_gen"):
            os.makedirs(d, exist_ok=True)
            k = 0
            for s in sites:
                if s in fic and not ecraser:
                    continue
                with open(os.path.join(d, s + ".ifc"), "w", encoding="ascii") as fh:
                    fh.write(generer_ifc(f, s, nom_projet=os.path.splitext(nom)[0]))
                k += 1
            st.success(tr("{n} maquette(s) générée(s).", n=k))
            st.rerun()
        if fic:
            s2 = st.selectbox(tr("Retirer la maquette de"), list(fic), key="bim_del_s")
            if st.button(tr("Retirer"), key="bim_del"):
                os.remove(fic[s2])
                if os.path.exists(chemin_lien(D_DONNEES, nom, s2)):
                    os.remove(chemin_lien(D_DONNEES, nom, s2))
                st.rerun()

    if not fic:
        return
    st.divider()
    st.subheader(tr("Lien éléments IFC ↔ activités du modèle"))
    st.caption(tr("Chaque élément est rattaché à une activité d'assemblage du site. Ordre de priorité : cette "
                  "table (si enregistrée) > propriété « Activite » / « Activity » d'un Pset de l'IFC > "
                  "répartition automatique (éléments triés par étage, répartis sur les activités au prorata des "
                  "modules requis)."))
    s = st.selectbox(tr("Site"), list(fic), key="bim_site_lien")
    r = charger(fic[s])[0]
    el = r["elements"]
    lien, source = lien_elements(el, f, s, D_DONNEES, nom)
    acts = ordre_activites(f, s)
    t = pd.DataFrame({"GlobalId": el["GlobalId"], "Type": el["Type"], "Nom": el["Nom"], "Étage": el["Étage"],
                      "Module (Pset)": el["Module (Pset)"], "activite": [lien.get(g) for g in el["GlobalId"]],
                      "source": [source[g] for g in el["GlobalId"]]})
    ver = st.session_state.get("bim_lien_ver", 0)
    ed = st.data_editor(t, hide_index=True, key="bim_lien_%s_%d" % (s, ver), disabled=[c for c in t if c != "activite"],
                        column_config={"activite": st.column_config.SelectboxColumn(tr("Activité"), options=acts),
                                       "source": st.column_config.TextColumn(tr("Source"))}, height=360, **PLEIN)
    b1, b2, _ = st.columns([1, 1, 2])
    if b1.button(tr("Enregistrer le lien"), type="primary", key="bim_lien_ok"):
        ed[["GlobalId", "activite"]].to_csv(chemin_lien(D_DONNEES, nom, s), index=False)
        st.session_state["bim_lien_ver"] = ver + 1
        st.success(tr("Lien enregistré."))
        st.rerun()
    if os.path.exists(chemin_lien(D_DONNEES, nom, s)) and b2.button(tr("Revenir au lien automatique"),
                                                                     key="bim_lien_rz"):
        os.remove(chemin_lien(D_DONNEES, nom, s))
        st.session_state["bim_lien_ver"] = ver + 1
        st.rerun()


# ============================================================================
# PAGE ANALYZE : VISIONNEUSE 3D ET AVANCEMENT
# ============================================================================
def _css(c):
    return "rgba(%d,%d,%d,%.2f)" % (c[0] * 255, c[1] * 255, c[2] * 255, max(c[3] if len(c) > 3 else 1, .35))


def page_analyze_bim(ctx):
    D_DONNEES, D_RES, PLEIN, L_PLAN = ctx["D_DONNEES"], ctx["D_RES"], ctx["PLEIN"], ctx["L_PLAN"]
    st.header(tr("Maquette BIM (IFC)"))
    fini = sorted([d for d in os.listdir(D_RES) if os.path.exists(os.path.join(D_RES, d, "plans.pkl"))],
                  key=lambda d: os.path.getmtime(os.path.join(D_RES, d)), reverse=True) if os.path.isdir(D_RES) else []

    c0, c1, c2, c3 = st.columns([3, 2, 1, 2])
    choix = ["—"] + fini
    run = c0.selectbox(tr("Exécution (pour l'avancement)"), choix,
                       index=choix.index(st.session_state["execution"])
                       if st.session_state.get("execution") in fini else (1 if fini else 0),
                       format_func=lambda x: tr("(aucune : maquette seule)") if x == "—" else x, key="bim_run")
    plan, instance, f = None, ctx["instance"], ctx["feuilles"]
    if run != "—":
        plans = pickle.load(open(os.path.join(D_RES, run, "plans.pkl"), "rb"))
        cfg = json.load(open(os.path.join(D_RES, run, "config.json"), encoding="utf-8"))
        cles = list(plans)
        sc_ = c1.selectbox(tr("Scénario"), list(dict.fromkeys(k[0] for k in cles)), key="bim_sc")
        gr = c2.selectbox(tr("Graine"), sorted({k[1] for k in cles if k[0] == sc_}), key="bim_gr")
        pl = c3.selectbox("Plan", [k[2] for k in cles if k[0] == sc_ and k[1] == gr], format_func=L_PLAN.get,
                          key="bim_pl")
        plan = plans[(sc_, gr, pl)]
        ich = cfg["instance"]
        if not os.path.exists(ich):
            ich = os.path.join(D_DONNEES, os.path.basename(ich))
        instance = os.path.basename(ich)
        if instance != ctx["instance"]:
            f = pd.read_excel(ich, sheet_name=None)

    fic = fichiers_ifc(D_DONNEES, instance)
    if not fic:
        st.info(tr("Aucune maquette IFC pour l'instance {i}. Importez-en une ou générez les maquettes "
                   "d'exemple dans BUILD › « Maquettes BIM (IFC) ».", i=instance))
        return
    d1, d2 = st.columns([1, 3])
    site = d1.selectbox(tr("Site"), list(fic), key="bim_site")
    r, b64, h = charger(fic[site])
    el = r["elements"]
    lien, source = lien_elements(el, f, site, D_DONNEES, instance, plan)

    mode_opts = ["Avancement du montage", "Par module", "Par activité", "Couleurs d'origine (IFC)"]
    if plan is None:
        mode_opts = mode_opts[1:]
    mode = choix_memo(d2.radio, tr("Couleurs"), mode_opts, "bim_mode", horizontal=True, format_func=tr)

    t = None
    couleurs, legende = {}, []
    act_site = [d for d in (plan or {}).get("assembly", []) if str(d["Site"]) == site]
    if mode == "Avancement du montage":
        T = max([d["Finish"] for d in act_site] or [1])
        fins = sorted(d["Finish"] for d in act_site) or [1]
        if st.session_state.get("bim_t", 0) > T + 1 or st.session_state.get("_bim_cle") != (run, site):
            st.session_state["bim_t"] = int(fins[len(fins) // 2])  # par défaut : la moitié des activités montées
            st.session_state["_bim_cle"] = (run, site)
        t = st.slider(tr("Période"), 0, int(T) + 1, key="bim_t")
        reel = st.toggle(tr("Éléments montés dans leurs couleurs réelles"), value=True, key="bim_reel") \
            if hasattr(st, "toggle") else True
        cmap = {"fini": None if reel else C_FINI, "cours": C_COURS, "afaire": C_AFAIRE, "sans": C_SANS}
        for g in el["GlobalId"]:
            c = cmap[_etat(lien.get(g), t, plan, site)]
            if c is not None:
                couleurs[g] = c
        legende = [{"couleur": [0.87, 0.84, 0.77, 1] if reel else C_FINI,
                    "texte": tr("monté (couleurs de la maquette)") if reel else tr("monté")},
                   {"couleur": C_COURS, "texte": tr("en cours")}, {"couleur": C_AFAIRE, "texte": tr("à venir")}]
    elif mode == "Par module":
        mcol = el["Module (Pset)"].replace("—", None).fillna(el["ObjectType"]).fillna(el["Type"])
        mods = list(dict.fromkeys([str(m) for m in mcol]))
        cm = {m: C_MODULES[i % len(C_MODULES)] + [1.0] for i, m in enumerate(mods)}
        for g, m in zip(el["GlobalId"], mcol):
            couleurs[g] = cm[str(m)]
        legende = [{"couleur": cm[m], "texte": m} for m in mods[:10]]
    elif mode == "Par activité":
        acts = list(dict.fromkeys(lien.get(g) for g in el["GlobalId"]))
        n = max(len(acts) - 1, 1)
        for g in el["GlobalId"]:
            k = acts.index(lien.get(g)) / n  # dégradé séquentiel : clair (tôt) → foncé (tard)
            couleurs[g] = [0.78 - 0.66 * k, 0.86 - 0.52 * k, 0.97 - 0.30 * k, 1.0]
        if acts:
            legende = [{"couleur": [0.78, 0.86, 0.97, 1], "texte": tr("première activité ({a})", a=acts[0])},
                       {"couleur": [0.12, 0.34, 0.67, 1], "texte": tr("dernière activité ({a})", a=acts[-1])}]

    deb = {d["Activity"]: d for d in act_site}
    details = {}
    for g, mo in zip(el["GlobalId"], el["Module (Pset)"]):
        a = lien.get(g)
        txt = tr("Activité : {a}", a=a or "—")
        if mo:
            txt += " · " + tr("Module : {m}", m=mo)
        if a in deb:
            txt += "<br>" + tr("Montage : t = {s:.0f} → {f:.0f}", s=deb[a]["Start"], f=deb[a]["Finish"])
        details[g] = txt

    if mode == "Avancement du montage":
        n_f = sum(1 for g in el["GlobalId"] if _etat(lien.get(g), t, plan, site) == "fini")
        n_c = sum(1 for g in el["GlobalId"] if _etat(lien.get(g), t, plan, site) == "cours")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(tr("Éléments montés"), "%d / %d" % (n_f, len(el)))
        k2.metric(tr("En cours"), n_c)
        k3.metric(tr("Avancement"), "%.0f %%" % (100 * n_f / max(len(el), 1)))
        fin = (plan or {}).get("site_completion", {}).get(site)
        k4.metric(tr("Fin du montage du site"), "%.0f" % fin if fin is not None else "—")

    visionneuse(b64, h, couleurs=couleurs if mode != "Couleurs d'origine (IFC)" else {}, details=details,
                legende=legende if mode != "Couleurs d'origine (IFC)" else [], hauteur=540, key="bim_vue")
    st.caption(tr("Clic gauche + glisser : tourner · molette : zoom · clic droit + glisser : déplacer · "
                  "cliquer un élément pour sa fiche. Géométrie calculée dans le navigateur (web-ifc)."))
    if (source == "auto").all():
        st.caption("⚠️ " + tr("Aucun élément de cette maquette ne porte de propriété « Activite » : le lien "
                              "avec les activités est une répartition automatique, à vérifier dans BUILD › "
                              "« Maquettes BIM (IFC) »."))

    t1, t2, t3 = st.tabs([tr("Quantités par étage et par type"), tr("Éléments"), tr("Quantités par activité")])
    with t1:
        st.caption(tr("Schéma {s} · projet « {p} » · {n} étages · {e} éléments",
                      s=r["schema"], p=r["projet"], n=len(r["etages"]), e=len(el)))
        if len(el):
            piv = pd.crosstab(el["Étage"], el["Type"])
            piv = piv.reindex([e for e in list(r["etages"]["Étage"]) + ["—"] if e in piv.index])
            piv[tr("Total")] = piv.sum(axis=1)
            st.dataframe(piv.rename_axis(tr("Étage")), **PLEIN)
    with t2:
        vue = el.drop(columns=["rang_etage", "_id"]).assign(**{"Activité (lien)": [lien.get(g) for g in el["GlobalId"]]})
        if t is not None:
            et = {"fini": tr("monté"), "cours": tr("en cours"), "afaire": tr("à venir"), "sans": "—"}
            vue[tr("État à t = {t}", t=t)] = [et[_etat(lien.get(g), t, plan, site)] for g in el["GlobalId"]]
        st.dataframe(vue.rename(columns=lambda c: tr(c)), hide_index=True, height=380, **PLEIN)
        st.download_button(tr("Exporter (CSV)"), vue.to_csv(index=False).encode("utf-8-sig"),
                           file_name="%s_elements_ifc.csv" % site, mime="text/csv")
    with t3:
        q = pd.DataFrame({"Activité": [lien.get(g) for g in el["GlobalId"]], "Type": el["Type"],
                          "Volume (m³)": el["Volume (m³)"],
                          "mod": [m not in (None, "", "—") for m in el["Module (Pset)"]]})
        agg = q.groupby("Activité").agg(**{"Éléments IFC": ("Type", "size"),
                                           "Éléments-modules (Pset Module)": ("mod", "sum"),
                                           "Volume (m³)": ("Volume (m³)", "sum")})
        if not q["mod"].any():
            agg = agg.drop(columns=["Éléments-modules (Pset Module)"])
        req = f.get("req_modules")
        if req is not None:
            rq = req[req["site"].astype(str) == site].groupby(req["activity"].astype(str))["quantity"].sum()
            agg["Modules requis (modèle)"] = rq.reindex(agg.index)
        if deb:
            agg["Début"] = [deb[a]["Start"] if a in deb else None for a in agg.index]
            agg["Fin"] = [deb[a]["Finish"] if a in deb else None for a in agg.index]
            agg = agg.sort_values("Début")
        st.caption(tr("Compare les éléments de la maquette aux modules requis par le modèle pour chaque activité : "
                      "un écart signale une maquette et une instance qui ne décrivent pas le même ouvrage. Les "
                      "fenêtres, portes, toiture et fondations ajoutées comptent dans « Éléments IFC », pas dans "
                      "« Éléments-modules »."))
        st.dataframe(agg.rename(columns=lambda c: tr(c)).rename_axis(tr("Activité")), **PLEIN)
