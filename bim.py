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

from i18n import tr, choix_memo, langue

ICI = os.path.dirname(os.path.abspath(__file__))
_viewer = components.declare_component("ifc_viewer", path=os.path.join(ICI, "composants", "ifc_viewer"))

# couleurs (RVB 0–1, alpha)
C_FINI = [0.18, 0.62, 0.35, 1.0]
C_COURS = [0.12, 0.44, 0.82, 1.0]
C_AFAIRE = [0.62, 0.67, 0.74, 0.13]
C_SANS = [0.80, 0.80, 0.80, 0.55]
C_RETARD = [0.88, 0.27, 0.17, 1.0]  # devrait être monté selon le plan de référence, ne l'est pas
C_GLISS = {"avance": [0.18, 0.62, 0.35, 1.0], "leger": [0.96, 0.66, 0.0, 1.0], "fort": [0.88, 0.27, 0.17, 1.0],
           "sans": [0.80, 0.80, 0.80, 0.55]}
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


def generer_ifc(f, site, nom_projet="Projet modulaire", par_etage=None):
    """Maquette IFC4 d'un ensemble modulaire pour un site, construite à partir de req_modules.

    Trois ailes de hauteurs différentes (style d'un modèle Revit) : aile centrale plus haute en murs-rideaux à
    meneaux avec auvent d'entrée ; aile ouest en fenêtres en bandeau ; aile est en fenêtres percées avec lames
    verticales et balcons à garde-corps. Toits en croupe avec débord, nez de dalles apparents, fondations.
    Chaque unité de module requise devient un élément (panneaux de plancher → dalles, panneaux de mur →
    façades, modules volumétriques et cellules → modules dans l'enveloppe) ; les autres éléments sont ajoutés
    pour compléter le bâtiment (Pset « GA_SSGS », propriété Origine). Les fenêtres et garde-corps suivent
    l'activité de leur mur ou de leur étage, les toitures la dernière activité, les fondations la première."""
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
    ax0 = E("IFCAXIS2PLACEMENT3D(%s,%s,%s)" % (o, dz, dx))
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
    pl_el = E("IFCLOCALPLACEMENT(%s,%s)" % (pl_bat, ax0))  # placement commun des éléments (coordonnées absolues)

    styles = {}

    def style(nom, rgb, transp=0.0):
        if nom not in styles:
            col = E("IFCCOLOURRGB($,%.3f,%.3f,%.3f)" % tuple(rgb))
            sh = E("IFCSURFACESTYLESHADING(%s,%.2f)" % (col, transp))
            styles[nom] = E("IFCSURFACESTYLE(%s,.BOTH.,(%s))" % (S(nom), sh))
        return styles[nom]

    def boite(x, y, z, lx, ly, lz):
        """Solide extrudé : rectangle lx × ly centré en (x, y), de z à z + lz."""
        p2 = E("IFCAXIS2PLACEMENT2D(%s,$)" % E("IFCCARTESIANPOINT((0.,0.))"))
        prof = E("IFCRECTANGLEPROFILEDEF(.AREA.,$,%s,%.3f,%.3f)" % (p2, max(lx, .01), max(ly, .01)))
        pos_ = E("IFCAXIS2PLACEMENT3D(%s,$,$)" % P3(x, y, z))
        return E("IFCEXTRUDEDAREASOLID(%s,%s,%s,%.3f)" % (prof, pos_, dz, max(lz, .01)))

    def brep(pts, faces):
        ids = [P3(*p) for p in pts]
        fs = []
        for fc in faces:
            boucle = E("IFCPOLYLOOP((%s))" % ",".join(ids[i] for i in fc))
            fs.append(E("IFCFACE((%s))" % E("IFCFACEOUTERBOUND(%s,.T.)" % boucle)))
        return E("IFCFACETEDBREP(%s)" % E("IFCCLOSEDSHELL((%s))" % ",".join(fs)))

    def forme(items, typ="SweptSolid"):
        for sol, sty in items:
            E("IFCSTYLEDITEM(%s,(%s),$)" % (sol, sty))
        rep = E("IFCSHAPEREPRESENTATION(%s,'Body',%s,(%s))" % (body, S(typ), ",".join(s for s, _ in items)))
        return E("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))" % rep)

    etages, contenus = {}, {}
    H_ET = 3.4

    def etage(k):
        if k not in etages:
            pl = E("IFCLOCALPLACEMENT(%s,%s)" % (pl_bat, E("IFCAXIS2PLACEMENT3D(%s,$,$)" % P3(0, 0, k * H_ET))))
            nom = "Niveau %d" % k if k else "Rez-de-chaussée"
            etages[k] = E("IFCBUILDINGSTOREY(%s,$,%s,$,$,%s,$,$,.ELEMENT.,%.2f)" % (G("etage", k), S(nom), pl,
                                                                                  k * H_ET))
            contenus[k] = []
        return etages[k]

    def element(k, typ, attrs_fin, nom, otype, items, a, module, unite, origine, vol_m3, cle, reptype="SweptSolid"):
        etage(k)
        el = E("%s(%s,$,%s,$,%s,%s,%s,$%s)" % (typ, G("el", *cle), S(nom), S(otype), pl_el, forme(items, reptype),
                                                ("," + attrs_fin) if attrs_fin else ""))
        contenus[k].append(el)
        pv = [E("IFCPROPERTYSINGLEVALUE(%s,$,IFCLABEL(%s),$)" % (S(x), S(y)))
              for x, y in (("Site", site), ("Activite", a), ("Module", module), ("Unite", unite),
                           ("Origine", origine))]
        ps = E("IFCPROPERTYSET(%s,$,'GA_SSGS',$,(%s))" % (G("ps", *cle), ",".join(pv)))
        E("IFCRELDEFINESBYPROPERTIES(%s,$,$,$,(%s),%s)" % (G("rp", *cle), el, ps))
        if vol_m3:
            qv = E("IFCQUANTITYVOLUME('NetVolume',$,$,%.3f,$)" % vol_m3)
            qs = E("IFCELEMENTQUANTITY(%s,$,'Qto_GA_SSGS',$,$,(%s))" % (G("qs", *cle), qv))
            E("IFCRELDEFINESBYPROPERTIES(%s,$,$,$,(%s),%s)" % (G("rq", *cle), el, qs))
        return el

    def ouverture(hote, cle, x, y, z, lx, ly, lz):
        ouv = E("IFCOPENINGELEMENT(%s,$,'Baie',$,$,%s,%s,$,.OPENING.)" % (
            G("ouv", *cle), pl_el, forme([(boite(x, y, z, lx, ly, lz), st_verre)])))
        E("IFCRELVOIDSELEMENT(%s,$,$,$,%s,%s)" % (G("vd", *cle), hote, ouv))
        return ouv

    MOD, AJ = "module du modèle", "architecture (ajouté)"
    st_enduit = style("Enduit clair", [0.90, 0.88, 0.82])
    st_beige = style("Bardage beige", [0.84, 0.80, 0.70])
    st_dalle = style("Nez de dalle", [0.80, 0.80, 0.80])
    st_verre = style("Vitrage", [0.45, 0.66, 0.84], 0.4)
    st_meneau = style("Meneaux", [0.20, 0.23, 0.27])
    st_lame = style("Lames bois", [0.42, 0.31, 0.22])
    st_toit = style("Toiture", [0.74, 0.30, 0.28])
    st_rive = style("Rive de toit", [0.93, 0.93, 0.93])
    st_fond = style("Fondations", [0.55, 0.55, 0.55])
    st_garde = style("Garde-corps", [0.25, 0.27, 0.30])
    st_porte = style("Porte", [0.30, 0.33, 0.36])

    # ---------------- programme : unités de modules dans l'ordre des activités ----------------
    acts = ordre_activites(f, site)
    act_mod = {a: [] for a in acts}
    for _, l in req.iterrows():
        act_mod.setdefault(str(l["activity"]), []).append((str(l["module"]), int(l["quantity"])))
    unites = []
    for a in acts:
        for mod, q in act_mod.get(a, []):
            for u in range(q):
                unites.append((a, mod, u + 1, _categorie(mod)))
    cat = {c: [x for x in unites if x[3] == c] for c in ("plancher", "mur", "toit", "cellule", "volume")}
    mods = list(dict.fromkeys(x[1] for x in unites))
    rgb_mod = {m: C_MODULES[i % len(C_MODULES)] for i, m in enumerate(mods)}
    premiere = acts[0] if acts else "—"
    derniere = acts[-1] if acts else "—"

    # ---------------- ailes : (nom, x0, y0, nx, ny, façade, +étages) ----------------
    SX, SY, EP = 6.0, 4.8, 0.3
    vol = cat["volume"] + cat["cellule"]
    ailes_def = [("Aile centrale", 0.0, 0.0, 4, 2, "rideau", 1),
                 ("Aile ouest", -18.0, 7.0, 3, 2, "bandeau", 0),
                 ("Aile est", 21.5, -13.6, 2, 3, "lames", 0)]
    cap = lambda nb: sum((nb + e) * nx * ny for _, _, _, nx, ny, _, e in ailes_def)  # noqa: E731
    nb = 1
    while cap(nb) < len(vol) and nb < 30:
        nb += 1
    ailes = []
    for nom, x0, y0, nx, ny, fac, e in ailes_def:
        ailes.append({"nom": nom, "x0": x0, "y0": y0, "nx": nx, "ny": ny, "Lx": nx * SX + 2 * EP,
                      "Ly": ny * SY + 2 * EP, "fac": fac, "n": nb + e})
    cases = [(k, w) for k in range(nb + 1) for w in range(len(ailes)) if k < ailes[w]["n"]]
    rempl = {c: [] for c in cases}
    it = iter(vol)
    for c in cases:
        w = ailes[c[1]]
        for _ in range(w["nx"] * w["ny"]):
            x = next(it, None)
            if x is None:
                break
            rempl[c].append(x)

    def repartir(liste):
        out = {c: [] for c in cases}
        for i, x in enumerate(liste):
            out[cases[min(len(cases) - 1, i * len(cases) // max(len(liste), 1))]].append(x)
        return out

    pl_c, mur_c = repartir(cat["plancher"]), repartir(cat["mur"])

    def act_case(c):
        for lst in (pl_c[c], rempl[c], mur_c[c]):
            if lst:
                return lst[0][0]
        k = c[0]
        for c2 in cases:  # même niveau, autre aile
            if c2[0] == k and (pl_c[c2] or rempl[c2]):
                return (pl_c[c2] or rempl[c2])[0][0]
        return premiere

    # ---------------- fondations ----------------
    for wi, w in enumerate(ailes):
        x0, y0, Lx, Ly = w["x0"], w["y0"], w["Lx"], w["Ly"]
        element(0, "IFCFOOTING", ".STRIP_FOOTING.", "Fondations %s" % w["nom"], "Fondations",
                [(boite(x0 + Lx / 2, y0 + Ly / 2, -0.6, Lx + 0.6, Ly + 0.6, 0.6), st_fond)], premiere, "—", "1", AJ,
                (Lx + .6) * (Ly + .6) * .6, ("fond", wi))

    for (k, wi) in cases:
        w = ailes[wi]
        x0, y0, Lx, Ly, fac = w["x0"], w["y0"], w["Lx"], w["Ly"], w["fac"]
        z = k * H_ET
        a_ref = act_case((k, wi))
        # ---- dalles (nez de dalle débordant de 10 cm) ----
        dal = pl_c[(k, wi)] or [(a_ref, None, 1, "plancher")]
        larg = (Lx + 0.2) / len(dal)
        for i, (a, mod, u, _c) in enumerate(dal):
            element(k, "IFCSLAB", ".FLOOR.", "%s-%d" % (mod, u) if mod else "Dalle %s N%d" % (w["nom"], k),
                    mod or "Dalle", [(boite(x0 - 0.1 + larg * (i + .5), y0 + Ly / 2, z, larg - .02, Ly + .2, .3),
                                      st_dalle)], a, mod or "—", str(u), MOD if mod else AJ, larg * Ly * .3,
                    ("dalle", k, wi, i))
        # ---- modules volumétriques et cellules ----
        for i, (a, mod, u, ct) in enumerate(rempl[(k, wi)]):
            cx = x0 + EP + (i % w["nx"] + .5) * SX
            cy = y0 + EP + (i // w["nx"] + .5) * SY
            lx, ly = (2.4, 2.4) if ct == "cellule" else (SX - .3, SY - .3)
            if ct == "cellule":
                cx, cy = cx - SX / 2 + 1.5, cy - SY / 2 + 1.5
            lz = H_ET - .45
            element(k, "IFCBUILDINGELEMENTPROXY", ".ELEMENT.", "%s-%d" % (mod, u), mod,
                    [(boite(cx, cy, z + .3, lx, ly, lz), style(mod, rgb_mod[mod]))], a, mod, str(u), MOD,
                    lx * ly * lz, ("vol", k, wi, i))
        # ---- façades : 4 côtés, découpés en panneaux de mur ----
        murs = mur_c[(k, wi)]
        cotes = [("S", Lx), ("E", Ly), ("N", Lx), ("O", Ly)]
        per = 2 * (Lx + Ly)
        nbc = [1, 1, 1, 1]
        if len(murs) > 4:
            nbc = [max(1, int(round(len(murs) * L / per))) for _, L in cotes]
            while sum(nbc) > len(murs) and max(nbc) > 1:
                nbc[nbc.index(max(nbc))] -= 1
            while sum(nbc) < len(murs):
                nbc[[0, 2, 1, 3][sum(nbc) % 4]] += 1
        itm = iter(murs)
        hz, zf = H_ET - .3, z + .3
        for c, ((cote, L), nseg) in enumerate(zip(cotes, nbc)):
            lseg = L / nseg
            for j in range(nseg):
                x = next(itm, None)
                a, mod, u = (x[0], x[1], x[2]) if x else (a_ref, None, 1)
                s0 = lseg * j
                hor = cote in ("S", "N")
                if cote == "S":
                    cx, cy = x0 + s0 + lseg / 2, y0 + EP / 2
                elif cote == "N":
                    cx, cy = x0 + Lx - s0 - lseg / 2, y0 + Ly - EP / 2
                elif cote == "E":
                    cx, cy = x0 + Lx - EP / 2, y0 + s0 + lseg / 2
                else:
                    cx, cy = x0 + EP / 2, y0 + Ly - s0 - lseg / 2
                ext = -1 if cote in ("S", "O") else 1  # sens vers l'extérieur

                def B(t, e, zz, l_t, l_e, lz_):
                    """Boîte dans le repère du mur : t le long du mur, e vers l'extérieur."""
                    if hor:
                        return boite(cx + t, cy + ext * e, zz, l_t, l_e, lz_)
                    return boite(cx + ext * e, cy + t, zz, l_e, l_t, lz_)
                cle = ("mur", k, wi, c, j)
                nom_m = "%s-%d" % (mod, u) if mod else "Façade %s %s N%d" % (w["nom"], cote, k)
                org = MOD if mod else AJ
                if fac == "rideau":
                    items = [(B(0, 0, zf, lseg - .04, .06, hz), st_verre)]
                    nm = max(2, int(lseg // 1.5))
                    for m in range(nm + 1):
                        items.append((B(-lseg / 2 + lseg * m / nm, .06, zf, .08, .14, hz), st_meneau))
                    for zz in (zf, zf + 1.0, zf + hz - .08):
                        items.append((B(0, .06, zz, lseg, .14, .08), st_meneau))
                    element(k, "IFCCURTAINWALL", ".NOTDEFINED.", nom_m, mod or "Mur-rideau", items, a, mod or "—",
                            str(u), org, lseg * .06 * hz, cle)
                    if k == 0 and wi == 0 and cote == "S" and j == nbc[0] // 2:  # entrée : auvent, poteaux, porte
                        element(0, "IFCSLAB", ".ROOF.", "Auvent d'entrée", "Auvent",
                                [(B(0, 1.5, z + 3.0, 6.0, 3.0, .25), st_rive)], a, "—", "1", AJ, 4.5, ("auvent",))
                        for pi_, tp in enumerate((-2.7, 2.7)):
                            element(0, "IFCCOLUMN", ".COLUMN.", "Poteau d'auvent %d" % (pi_ + 1), "Poteau",
                                    [(B(tp, 2.8, z, .22, .22, 3.0), st_meneau)], a, "—", "1", AJ, .15,
                                    ("poteau", pi_))
                        element(0, "IFCDOOR", "2.40,2.40,.DOOR.,.DOUBLE_DOOR_SINGLE_SWING.,$", "Porte d'entrée",
                                "Porte", [(B(0, .12, zf - .3, 2.4, .08, 2.4), st_porte)], a, "—", "1", AJ, None,
                                cle + ("porte",))
                elif fac == "bandeau":
                    items = [(B(0, 0, z, lseg, EP, H_ET), st_enduit)]
                    mur = element(k, "IFCWALL", ".SOLIDWALL.", nom_m, mod or "Mur extérieur", items, a, mod or "—",
                                  str(u), org, lseg * EP * H_ET, cle)
                    lb = lseg * .82
                    ouv = ouverture(mur, cle + ("b",), *(_xy(hor, cx, cy, ext, 0, 0) + (zf + .8, lb if hor else EP + .2,
                                                                                        EP + .2 if hor else lb, 1.5)))
                    fen = [(B(0, 0, zf + .8, lb, .06, 1.5), st_verre), (B(0, .05, zf + .8, lb, .1, .08), st_meneau),
                           (B(0, .05, zf + 2.22, lb, .1, .08), st_meneau)]
                    nm = max(2, int(lb // 1.2))
                    for m in range(nm + 1):
                        fen.append((B(-lb / 2 + lb * m / nm, .05, zf + .8, .07, .1, 1.5), st_meneau))
                    fe = element(k, "IFCWINDOW", "1.50,%.2f,.WINDOW.,.NOTDEFINED.,$" % lb,
                                 "Fenêtre en bandeau %s N%d-%d" % (cote, k, j + 1), "Fenêtre en bandeau", fen, a,
                                 "—", "1", AJ, None, cle + ("f",))
                    E("IFCRELFILLSELEMENT(%s,$,$,$,%s,%s)" % (G("fi", *cle), ouv, fe))
                else:  # fenêtres percées + lames verticales
                    nf = max(1, int(lseg // 3.0))
                    items = [(B(0, 0, z, lseg, EP, H_ET), st_beige)]
                    for b in range(nf):
                        t = (b + .5) / nf * lseg - lseg / 2
                        for d in (-1.05, 1.05):
                            items.append((B(t + d, .18, zf, .1, .3, hz), st_lame))
                    mur = element(k, "IFCWALL", ".SOLIDWALL.", nom_m, mod or "Mur extérieur", items, a, mod or "—",
                                  str(u), org, lseg * EP * H_ET, cle)
                    for b in range(nf):
                        t = (b + .5) / nf * lseg - lseg / 2
                        ouv = ouverture(mur, cle + (b,), *(_xy(hor, cx, cy, ext, t, 0) + (
                            zf + .7, 1.3 if hor else EP + .2, EP + .2 if hor else 1.3, 1.8)))
                        fe = element(k, "IFCWINDOW", "1.80,1.30,.WINDOW.,.DOUBLE_PANEL_VERTICAL.,$",
                                     "Fenêtre %s N%d-%d-%d" % (cote, k, j + 1, b + 1), "Fenêtre",
                                     [(B(t, 0, zf + .7, 1.3, .06, 1.8), st_verre),
                                      (B(t, .04, zf + .7, .06, .08, 1.8), st_meneau)], a, "—", "1", AJ, None,
                                     cle + (b,))
                        E("IFCRELFILLSELEMENT(%s,$,$,$,%s,%s)" % (G("fi", *(cle + (b,))), ouv, fe))
                    # balcons aux étages, sur le pignon est et le côté sud
                    if k > 0 and cote in ("S",) and j == 0:
                        bal = [(B(0, 1.0, zf - .3, min(lseg, 5.0), 2.0, .2), st_dalle)]
                        element(k, "IFCSLAB", ".FLOOR.", "Balcon N%d" % k, "Balcon", bal, a_ref, "—", "1", AJ,
                                min(lseg, 5.0) * 2 * .2, cle + ("bal",))
                        gc = [(B(0, 1.95, zf - .1, min(lseg, 5.0), .05, 1.0), st_verre),
                              (B(0, 1.95, zf + .9, min(lseg, 5.0), .08, .06), st_garde)]
                        for sgn in (-1, 1):
                            gc.append((B(sgn * min(lseg, 5.0) / 2, 1.0, zf - .1, .06, 2.0, 1.0), st_garde))
                        element(k, "IFCRAILING", ".GUARDRAIL.", "Garde-corps N%d" % k, "Garde-corps", gc, a_ref, "—",
                                "1", AJ, None, cle + ("gc",))

    # ---------------- toitures en croupe avec débord ----------------
    toits = cat["toit"]
    for wi, w in enumerate(ailes):
        x0, y0, Lx, Ly = w["x0"], w["y0"], w["Lx"], w["Ly"]
        k = w["n"]
        zt = k * H_ET
        od = 1.0
        a0, b0, a1, b1 = x0 - od, y0 - od, x0 + Lx + od, y0 + Ly + od
        t_ = toits[wi::len(ailes)] if toits else []
        a_t = t_[-1][0] if t_ else derniere
        element(k - 1, "IFCSLAB", ".ROOF.", "Rive et débord %s" % w["nom"], "Rive de toit",
                [(boite((a0 + a1) / 2, (b0 + b1) / 2, zt, a1 - a0, b1 - b0, .3), st_rive)], a_t, "—", "1", AJ,
                (a1 - a0) * (b1 - b0) * .3, ("rive", wi))
        zr = zt + .3
        H = .40 * min(a1 - a0, b1 - b0)
        cx, cy = (a0 + a1) / 2, (b0 + b1) / 2
        if (a1 - a0) >= (b1 - b0):
            d = (b1 - b0) / 2
            r0, r1 = (a0 + d, cy, zr + H), (a1 - d, cy, zr + H)
        else:
            d = (a1 - a0) / 2
            r0, r1 = (cx, b0 + d, zr + H), (cx, b1 - d, zr + H)
        pts = [(a0, b0, zr), (a1, b0, zr), (a1, b1, zr), (a0, b1, zr), r0, r1]
        if (a1 - a0) >= (b1 - b0):
            faces = [[0, 1, 2, 3][::-1], [0, 1, 5, 4], [1, 2, 5], [2, 3, 4, 5], [3, 0, 4]]
        else:
            faces = [[0, 1, 2, 3][::-1], [0, 1, 4], [1, 2, 5, 4], [2, 3, 5], [3, 0, 4, 5]]
        mods_t = ", ".join(sorted({x[1] for x in t_})) if t_ else "—"
        element(k - 1, "IFCROOF", ".HIP_ROOF.", "Toiture en croupe %s" % w["nom"], "Toiture",
                [(brep(pts, faces), st_toit)], a_t, mods_t, str(len(t_)) if t_ else "1", MOD if t_ else AJ,
                (a1 - a0) * (b1 - b0) * H / 3, ("toit", wi), reptype="Brep")

    E("IFCRELAGGREGATES(%s,$,$,$,%s,(%s))" % (G("ag3"), bat, ",".join(etages[k] for k in sorted(etages))))
    for k in sorted(etages):
        if contenus[k]:
            E("IFCRELCONTAINEDINSPATIALSTRUCTURE(%s,$,$,$,(%s),%s)" % (G("ct", k), ",".join(contenus[k]), etages[k]))
    entete = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');\n"
              "FILE_NAME(%s,'2026-01-01T00:00:00',(''),(''),'outil-aide-decision','bim.py','');\n"
              "FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n" % S(site + ".ifc"))
    return entete + "\n".join(lignes) + "\nENDSEC;\nEND-ISO-10303-21;\n"


def _xy(hor, cx, cy, ext, t, e):
    """Centre (x, y) d'un point du repère d'un mur (t le long, e vers l'extérieur)."""
    return (cx + t, cy + ext * e) if hor else (cx + ext * e, cy + t)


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


def _echeance(f, site):
    sp = f.get("site_parameters")
    if sp is None:
        return None, None
    r = sp[sp["site"].astype(str) == site]
    if not len(r):
        return None, None
    dl = pd.to_numeric(r["deadline"], errors="coerce").iloc[0] if "deadline" in r else None
    dc = pd.to_numeric(r["delay_cost"], errors="coerce").iloc[0] if "delay_cost" in r else None
    return (None if pd.isna(dl) else float(dl)), (None if dc is None or pd.isna(dc) else float(dc))


def _dec(txt):
    return txt if langue() == "en" else txt.replace(".", ",")


def _part_montee(el, lien, plan, site, t):
    return sum(1 for g in el["GlobalId"] if _etat(lien.get(g), t, plan, site) == "fini") / max(len(el), 1)


def indicateurs_retard(el, lien, plan, plan_ref, site, f, t, act_site, ref_site, gliss, PLEIN):
    """État du projet sur le site (au-dessus de la maquette) : échéance, fin prévue, retard, pénalité."""
    fin = (plan or {}).get("site_completion", {}).get(site)
    if fin is None and act_site:
        fin = max(d["Finish"] for d in act_site)
    ech, cout_j = _echeance(f, site)
    retard = max(0.0, fin - ech) if (fin is not None and ech is not None) else None

    # ligne 1 : état du projet
    k = st.columns(4)
    if ech is not None and fin is not None:
        k[0].metric(tr("Échéance du site"), "%.0f" % ech)
        k[1].metric(tr("Fin prévue du montage"), "%.0f" % fin,
                    delta=(tr("{d:.0f} pér. de retard", d=retard) if retard > 0 else
                           tr("marge de {m:.0f} pér.", m=ech - fin)),
                    delta_color="inverse" if retard > 0 else "normal")
        k[2].metric(tr("Retard du projet"), ("⛔ " + "%.0f" % retard) if retard > 0 else "✅ 0",
                    help=tr("Fin du montage du site − échéance (site_parameters), si positif."))
        k[3].metric(tr("Pénalité de retard estimée"),
                    (("$%s" % "{:,.0f}".format(retard * cout_j)) if langue() == "en" else
                     ("%s $" % "{:,.0f}".format(retard * cout_j).replace(",", " "))) if cout_j is not None else "—",
                    help=tr("Retard × coût de retard par période (site_parameters.delay_cost)."))
    else:
        k[0].metric(tr("Fin prévue du montage"), "%.0f" % fin if fin is not None else "—")
    if retard:
        st.error(tr("Le site {s} finit à t = {f:.0f}, soit {r:.0f} période(s) après son échéance ({e:.0f}).",
                    s=site, f=fin, r=retard, e=ech))
    elif ech is not None and fin is not None:
        st.success(tr("Le site {s} finit à t = {f:.0f}, dans les délais (marge de {m:.0f} période(s)).",
                      s=site, f=fin, m=ech - fin))



def indicateurs_avancement(el, lien, plan, plan_ref, site, f, t, act_site, ref_site, gliss, PLEIN):
    """Avancement à t, écart au plan de base (SPI), glissement par activité et courbe en S (sous la maquette)."""
    import plotly.graph_objects as go
    fin = (plan or {}).get("site_completion", {}).get(site)
    if fin is None and act_site:
        fin = max(d["Finish"] for d in act_site)
    fin_ref = (plan_ref or {}).get("site_completion", {}).get(site) if plan_ref else None
    if fin_ref is None and ref_site:
        fin_ref = max(d["Finish"] for d in ref_site.values())
    ech, _ = _echeance(f, site)
    # ligne 2 : avancement à t
    if t is not None:
        reel = _part_montee(el, lien, plan, site, t)
        n_c = sum(1 for g in el["GlobalId"] if _etat(lien.get(g), t, plan, site) == "cours")
        k = st.columns(4)
        k[0].metric(tr("Avancement à t = {t}", t=t), "%.0f %%" % (100 * reel),
                    help=tr("Part des éléments de la maquette montés."))
        k[1].metric(tr("Éléments montés / en cours"), "%d / %d" % (round(reel * len(el)), n_c))
        if plan_ref is not None:
            prevu = _part_montee(el, lien, plan_ref, site, t)
            n_ret = sum(1 for g in el["GlobalId"] if _etat(lien.get(g), t, plan, site) != "fini"
                        and _etat(lien.get(g), t, plan_ref, site) == "fini")
            k[2].metric(tr("Écart à l'avancement prévu"), "%+.0f pts" % (100 * (reel - prevu)),
                        delta=tr("{n} éléments en retard", n=n_ret) if n_ret else None, delta_color="inverse",
                        help=tr("Avancement du plan affiché − avancement du plan de base à la même période."))
            spi = reel / prevu if prevu > 0 else None
            k[3].metric(tr("Indice de performance des délais (SPI)"), _dec("%.2f" % spi) if spi is not None else "—",
                        help=tr("Avancement réel ÷ avancement prévu (plan de base) à t. < 1 : en retard ; "
                                "> 1 : en avance."))
        else:
            reste = [d for d in act_site if d["Finish"] > t]
            k[2].metric(tr("Activités restantes"), len(reste))
            k[3].metric(tr("Périodes restantes"), "%.0f" % max(0, (fin or t) - t))

    # glissement
    if plan_ref is not None and gliss:
        g = pd.Series(gliss)
        k = st.columns(4)
        k[0].metric(tr("Glissement de la fin du site"), "%+.0f" % ((fin or 0) - (fin_ref or 0)) if fin_ref else "—",
                    help=tr("Fin du plan affiché − fin du plan de base."))
        k[1].metric(tr("Activités retardées"), "%d / %d" % ((g > 0).sum(), len(g)))
        k[2].metric(tr("Glissement moyen"), _dec("%+.1f" % g.mean()))
        k[3].metric(tr("Activité la plus retardée"), "%s (%+.0f)" % (g.idxmax(), g.max()) if g.max() > 0 else "—")

    # courbe en S
    if act_site:
        tmax = int(max([fin or 0, fin_ref or 0, ech or 0, t or 0]) + 5)
        xs = list(range(0, tmax + 1))
        fins = sorted(d["Finish"] for d in act_site)
        fig = go.Figure()
        if ref_site:
            fr_ = sorted(d["Finish"] for d in ref_site.values())
            fig.add_scatter(x=xs, y=[100 * sum(1 for v in fr_ if v <= x) / len(fr_) for x in xs], mode="lines",
                            name=tr("Plan de base (prévu)"), line=dict(color="#8c8c8c", width=2, dash="dot", shape="hv"))
        fig.add_scatter(x=xs, y=[100 * sum(1 for v in fins if v <= x) / len(fins) for x in xs], mode="lines",
                        name=tr("Plan affiché"), line=dict(color="#257de0", width=2, shape="hv"))
        if ech is not None:
            fig.add_vline(x=ech, line=dict(color="#e0452b", width=1.5, dash="dash"))
            fig.add_annotation(x=ech, y=106, text=tr("échéance"), showarrow=False, xanchor="left", yanchor="bottom",
                               font=dict(color="#e0452b", size=11))
        if t is not None:
            fig.add_vline(x=t, line=dict(color="#5f6368", width=1))
            fig.add_annotation(x=t, y=-6, text="t = %d" % t, showarrow=False, font=dict(color="#5f6368", size=11))
        fig.update_layout(title=tr("Courbe d'avancement du montage du site {s} (% des activités terminées)", s=site),
                          plot_bgcolor="white", height=300, margin=dict(t=60, b=30, l=10, r=10),
                          legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0))
        fig.update_xaxes(title=tr("Période"), gridcolor="#e6e6e6")
        fig.update_yaxes(range=[-10, 118], ticksuffix=" %", gridcolor="#e6e6e6")
        st.plotly_chart(fig, **PLEIN)


def tableau_retards(el, lien, act_site, ref_site, gliss, PLEIN):
    n_el = pd.Series([lien.get(g) for g in el["GlobalId"]]).value_counts()
    lignes = []
    for d in sorted(act_site, key=lambda d: d["Start"]):
        a = d["Activity"]
        r = ref_site.get(a)
        gl = gliss.get(a)
        lignes.append({tr("Activité"): a, tr("Mode"): d.get("Mode"), tr("Début"): d["Start"], tr("Fin"): d["Finish"],
                       tr("Début (plan de base)"): r["Start"] if r else None,
                       tr("Fin (plan de base)"): r["Finish"] if r else None,
                       tr("Glissement"): gl,
                       tr("État"): "—" if gl is None else ("✅" if gl <= 0 else ("🟠" if gl <= 5 else "⛔")),
                       tr("Éléments IFC"): int(n_el.get(a, 0))})
    df = pd.DataFrame(lignes)
    if not ref_site:
        df = df.drop(columns=[tr("Début (plan de base)"), tr("Fin (plan de base)"), tr("Glissement"), tr("État")])
        st.caption(tr("Choisissez un plan perturbé (scénario) pour comparer chaque activité au plan de base."))
    st.dataframe(df, hide_index=True, **PLEIN)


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
        st.caption(tr("Génère, pour chaque site sans maquette, un ensemble modulaire IFC4 à partir de la feuille req_modules : trois ailes de hauteurs différentes (murs-rideaux à meneaux et auvent d'entrée ; fenêtres en bandeau ; fenêtres percées avec lames et balcons), toits en croupe avec débord. Panneaux de plancher → dalles, panneaux de mur → façades, modules volumétriques à l'intérieur. Un Pset « GA_SSGS » (Activite, Module, Origine) fait le lien avec le modèle."))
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
    plan, plan_ref, instance, f = None, None, ctx["instance"], ctx["feuilles"]
    if run != "—":
        plans = pickle.load(open(os.path.join(D_RES, run, "plans.pkl"), "rb"))
        cfg = json.load(open(os.path.join(D_RES, run, "config.json"), encoding="utf-8"))
        cles = list(plans)
        sc_ = c1.selectbox(tr("Scénario"), list(dict.fromkeys(k[0] for k in cles)), key="bim_sc")
        gr = c2.selectbox(tr("Graine"), sorted({k[1] for k in cles if k[0] == sc_}), key="bim_gr")
        pl = c3.selectbox("Plan", [k[2] for k in cles if k[0] == sc_ and k[1] == gr], format_func=L_PLAN.get,
                          key="bim_pl")
        plan = plans[(sc_, gr, pl)]
        ref = plans.get(("BASE", gr, "base"))
        plan_ref = ref if (ref is not None and (sc_, pl) != ("BASE", "base")) else None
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

    mode_opts = ["Avancement du montage", "Retard par activité", "Par module", "Par activité",
                 "Couleurs d'origine (IFC)"]
    if plan is None:
        mode_opts = mode_opts[2:]
    elif plan_ref is None:
        mode_opts.remove("Retard par activité")
    mode = choix_memo(d2.radio, tr("Couleurs"), mode_opts, "bim_mode", horizontal=True, format_func=tr)

    t = None
    couleurs, legende = {}, []
    act_site = [d for d in (plan or {}).get("assembly", []) if str(d["Site"]) == site]
    ref_site = {d["Activity"]: d for d in (plan_ref or {}).get("assembly", []) if str(d["Site"]) == site}
    gliss = {d["Activity"]: d["Finish"] - ref_site[d["Activity"]]["Finish"] for d in act_site
             if d["Activity"] in ref_site}
    if mode == "Avancement du montage":
        T = max([d["Finish"] for d in act_site] + [d["Finish"] for d in ref_site.values()] or [1])
        fins = sorted(d["Finish"] for d in act_site) or [1]
        cle_t = (run, sc_ if plan else None, gr if plan else None, pl if plan else None, site)
        if st.session_state.get("bim_t", 0) > T + 1 or st.session_state.get("_bim_cle") != cle_t:
            t0 = int(fins[len(fins) // 2])  # par défaut : la moitié des activités montées
            if ref_site:  # plan perturbé : période où le retard sur le plan de base est le plus grand
                fr_ = sorted(d["Finish"] for d in ref_site.values())
                ecarts = [(sum(1 for v in fr_ if v <= x) / len(fr_) - sum(1 for v in fins if v <= x) / len(fins), x)
                          for x in range(0, int(T) + 2)]
                m = max(ecarts, key=lambda e: (e[0], -e[1]))
                if m[0] > 0:
                    t0 = m[1]
            st.session_state["bim_t"] = t0
            st.session_state["_bim_cle"] = cle_t
        t = st.slider(tr("Période"), 0, int(T) + 1, key="bim_t")
        reel = st.toggle(tr("Éléments montés dans leurs couleurs réelles"), value=True, key="bim_reel") \
            if hasattr(st, "toggle") else True
        cmap = {"fini": None if reel else C_FINI, "cours": C_COURS, "afaire": C_AFAIRE, "sans": C_SANS}
        for g in el["GlobalId"]:
            e = _etat(lien.get(g), t, plan, site)
            if plan_ref is not None and e != "fini" and _etat(lien.get(g), t, plan_ref, site) == "fini":
                couleurs[g] = C_RETARD
                continue
            c = cmap[e]
            if c is not None:
                couleurs[g] = c
        legende = [{"couleur": [0.87, 0.84, 0.77, 1] if reel else C_FINI,
                    "texte": tr("monté (couleurs de la maquette)") if reel else tr("monté")},
                   {"couleur": C_COURS, "texte": tr("en cours")}, {"couleur": C_AFAIRE, "texte": tr("à venir")}]
        if plan_ref is not None:
            legende.append({"couleur": C_RETARD, "texte": tr("en retard (monté dans le plan de base à cette date)")})
    elif mode == "Retard par activité":
        for g in el["GlobalId"]:
            d = gliss.get(lien.get(g))
            k = "sans" if d is None else ("avance" if d <= 0 else ("leger" if d <= 5 else "fort"))
            couleurs[g] = C_GLISS[k]
        legende = [{"couleur": C_GLISS["avance"], "texte": tr("à l'heure ou en avance")},
                   {"couleur": C_GLISS["leger"], "texte": tr("retard de 1 à 5 périodes")},
                   {"couleur": C_GLISS["fort"], "texte": tr("retard de plus de 5 périodes")}]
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
        if a in gliss:
            txt += "<br>" + tr("Plan de base : fin t = {f:.0f} · glissement {d:+.0f}", f=ref_site[a]["Finish"],
                               d=gliss[a])
        details[g] = txt

    suivi = plan is not None and mode in ("Avancement du montage", "Retard par activité")
    if suivi:
        indicateurs_retard(el, lien, plan, plan_ref, site, f, t, act_site, ref_site, gliss, PLEIN)

    visionneuse(b64, h, couleurs=couleurs if mode != "Couleurs d'origine (IFC)" else {}, details=details,
                legende=legende if mode != "Couleurs d'origine (IFC)" else [], hauteur=540, key="bim_vue")
    st.caption(tr("Clic gauche + glisser : tourner · molette : zoom · clic droit + glisser : déplacer · "
                  "cliquer un élément pour sa fiche. Géométrie calculée dans le navigateur (web-ifc)."))
    if suivi:
        indicateurs_avancement(el, lien, plan, plan_ref, site, f, t, act_site, ref_site, gliss, PLEIN)
    if (source == "auto").all():
        st.caption("⚠️ " + tr("Aucun élément de cette maquette ne porte de propriété « Activite » : le lien "
                              "avec les activités est une répartition automatique, à vérifier dans BUILD › "
                              "« Maquettes BIM (IFC) »."))

    noms_t = [tr("Quantités par étage et par type"), tr("Éléments"), tr("Quantités par activité")]
    if act_site:
        noms_t.append(tr("Retards par activité"))
    onglets = st.tabs(noms_t)
    t1, t2, t3 = onglets[:3]
    if act_site:
        with onglets[3]:
            tableau_retards(el, lien, act_site, ref_site, gliss, PLEIN)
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
