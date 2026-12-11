# -*- coding: utf-8 -*-
"""Tracés routiers des liaisons du réseau (fournisseurs -> usine -> sites).

Deux sources :
* **réseau autoroutier simplifié** embarqué (Montréal–Québec–Estrie–Mauricie–Outaouais–Bas-Saint-Laurent) :
  plus court chemin (Dijkstra) sur les grands axes (A-10, A-15, A-20, A-30, A-35, A-40, A-50, A-55, A-73),
  sans Internet ; c'est une approximation (nœuds positionnés à quelques km près) ;
* **tracés routiers exacts** calculés par OSRM (OpenStreetMap, serveur de démonstration public, Internet
  requis), enregistrés dans donnees/routes/<instance>.json et réutilisés tant que les coordonnées des
  extrémités ne changent pas.
Hors de la zone couverte, le tracé est une courbe directe (signalée comme telle).
"""
import heapq
import json
import math
import os

# --------------------------------------------------------------------------------------------
# Réseau autoroutier simplifié (lat, lon approximatives des échangeurs et villes)
# --------------------------------------------------------------------------------------------
NOEUDS = {
    "Montréal": (45.503, -73.570), "Longueuil": (45.531, -73.500), "Boucherville": (45.600, -73.445),
    "Brossard": (45.455, -73.455), "Laval": (45.585, -73.720), "Mirabel": (45.680, -73.920),
    "Saint-Jérôme": (45.780, -74.000), "Lachute": (45.650, -74.330), "Gatineau": (45.480, -75.700),
    "Repentigny": (45.750, -73.470), "Berthierville": (46.080, -73.180), "Louiseville": (46.250, -72.940),
    "Trois-Rivières": (46.350, -72.570), "Portneuf": (46.700, -71.880), "Québec": (46.810, -71.260),
    "Lévis": (46.750, -71.250), "Laurier-Station": (46.530, -71.630), "Saint-Albert": (45.990, -72.200),
    "Drummondville": (45.870, -72.470), "Saint-Hyacinthe": (45.630, -72.950), "Beloeil": (45.560, -73.200),
    "Varennes": (45.680, -73.430), "Contrecœur": (45.850, -73.240), "Sorel-Tracy": (46.030, -73.110),
    "Nicolet": (46.230, -72.620), "Bécancour": (46.340, -72.430), "Richmond": (45.660, -72.150),
    "Windsor": (45.570, -72.000), "Sherbrooke": (45.400, -71.930), "Magog": (45.270, -72.150),
    "Bromont": (45.320, -72.650), "Granby": (45.380, -72.720), "Chambly": (45.430, -73.310),
    "Saint-Jean-sur-Richelieu": (45.320, -73.270), "Victoriaville": (46.057, -71.958),
    "Sainte-Marie": (46.440, -71.030), "Saint-Georges": (46.118, -70.670), "Montmagny": (46.980, -70.550),
    "Rivière-du-Loup": (47.830, -69.540), "Rimouski": (48.449, -68.523),
}
AXES = {
    "A-20": ["Montréal", "Longueuil", "Boucherville", "Beloeil", "Saint-Hyacinthe", "Drummondville",
             "Saint-Albert", "Laurier-Station", "Lévis", "Montmagny", "Rivière-du-Loup", "Rimouski"],
    "A-40": ["Montréal", "Repentigny", "Berthierville", "Louiseville", "Trois-Rivières", "Portneuf", "Québec"],
    "A-15": ["Montréal", "Laval", "Mirabel", "Saint-Jérôme"],
    "A-50": ["Mirabel", "Lachute", "Gatineau"],
    "A-30": ["Brossard", "Boucherville", "Varennes", "Contrecœur", "Sorel-Tracy"],
    "R-132": ["Sorel-Tracy", "Nicolet", "Bécancour"],
    "A-55": ["Trois-Rivières", "Bécancour", "Drummondville", "Richmond", "Windsor", "Sherbrooke"],
    "A-10": ["Montréal", "Brossard", "Chambly", "Granby", "Bromont", "Magog", "Sherbrooke"],
    "A-35": ["Chambly", "Saint-Jean-sur-Richelieu"],
    "R-955/116": ["Saint-Albert", "Victoriaville"],
    "A-73": ["Québec", "Lévis", "Sainte-Marie", "Saint-Georges"],
}
V_AUTOROUTE, V_LOCAL = 95.0, 55.0   # km/h (pour la durée indicative)
RAYON_ACCES = 70.0                   # km : au-delà, le point est hors de la zone couverte


def km(a, b):
    """Distance orthodromique (km) entre (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


_GRAPHE = {}
for _ax, _ns in AXES.items():
    for _a, _b in zip(_ns, _ns[1:]):
        _d = km(NOEUDS[_a], NOEUDS[_b]) * 1.12  # sinuosité
        _GRAPHE.setdefault(_a, []).append((_b, _d, _ax))
        _GRAPHE.setdefault(_b, []).append((_a, _d, _ax))


def _proches(p, k=3):
    return sorted(NOEUDS, key=lambda n: km(p, NOEUDS[n]))[:k]


def _dijkstra(src, dst):
    dist, prec, fil = {src: 0.0}, {}, [(0.0, src)]
    while fil:
        d, n = heapq.heappop(fil)
        if n == dst:
            break
        if d > dist.get(n, 1e18):
            continue
        for m, w, ax in _GRAPHE.get(n, []):
            if d + w < dist.get(m, 1e18):
                dist[m], prec[m] = d + w, (n, ax)
                heapq.heappush(fil, (d + w, m))
    if dst not in dist:
        return None, None, []
    chemin, axes, n = [dst], [], dst
    while n != src:
        n, ax = prec[n]
        chemin.append(n)
        axes.append(ax)
    return chemin[::-1], dist[dst], list(dict.fromkeys(axes[::-1]))


def courbe(a, b, n=24, flèche=0.08):
    """Courbe directe (lat, lon) de a vers b, légèrement bombée (repli hors zone couverte)."""
    (y0, x0), (y1, x1) = a, b
    nx, ny = -(y1 - y0), (x1 - x0)
    out = []
    for i in range(n + 1):
        t = i / n
        k = 4 * flèche * t * (1 - t)
        out.append([x0 + (x1 - x0) * t + nx * k, y0 + (y1 - y0) * t + ny * k])
    return out


def route_simplifiee(a, b):
    """Tracé (liste [lon, lat]), longueur (km), durée (h), axes empruntés, source."""
    if km(a, b) < 3:
        return [[a[1], a[0]], [b[1], b[0]]], km(a, b), km(a, b) / V_LOCAL, [], "direct"
    meilleur = None
    for na in _proches(a):
        for nb in _proches(b):
            acc_a, acc_b = km(a, NOEUDS[na]), km(b, NOEUDS[nb])
            if acc_a > RAYON_ACCES or acc_b > RAYON_ACCES:
                continue
            ch, d, axes = _dijkstra(na, nb) if na != nb else ([na], 0.0, [])
            if ch is None:
                continue
            tot = acc_a * 1.25 + d + acc_b * 1.25
            if meilleur is None or tot < meilleur[0]:
                meilleur = (tot, ch, d, acc_a, acc_b, axes)
    # si le détour par le réseau est absurde (> 2,3 × la distance directe), rester en direct
    if meilleur is None or meilleur[0] > 2.3 * km(a, b) * 1.25 + 5:
        d = km(a, b) * 1.25
        return courbe(a, b), d, d / V_LOCAL, [], "direct"
    tot, ch, d, acc_a, acc_b, axes = meilleur
    pts = [[a[1], a[0]]] + [[NOEUDS[n][1], NOEUDS[n][0]] for n in ch] + [[b[1], b[0]]]
    # supprimer un nœud d'accès qui ferait faire demi-tour
    propre = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - propre[-1][0]) + abs(p[1] - propre[-1][1]) > 1e-6:
            propre.append(p)
    h = d / V_AUTOROUTE + (acc_a + acc_b) * 1.25 / V_LOCAL
    return propre, tot, h, axes, "réseau simplifié"


# --------------------------------------------------------------------------------------------
# OSRM (tracés exacts, Internet)
# --------------------------------------------------------------------------------------------
URL_OSRM = "https://router.project-osrm.org/route/v1/driving/{lo1},{la1};{lo2},{la2}?overview=full&geometries=geojson"


def _alleger(path, n_max=400):
    if len(path) <= n_max:
        return path
    pas = len(path) / float(n_max)
    out = [path[int(i * pas)] for i in range(n_max)]
    return out + [path[-1]]


def route_osrm(a, b, timeout=15):
    """Tracé routier réel via OSRM. Renvoie (path [lon, lat], km, heures) ou lève une exception."""
    import urllib.request
    url = URL_OSRM.format(lo1=a[1], la1=a[0], lo2=b[1], la2=b[0])
    req = urllib.request.Request(url, headers={"User-Agent": "outil-aide-decision/1.0 (Streamlit app)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode("utf-8"))
    if d.get("code") != "Ok" or not d.get("routes"):
        raise ValueError(d.get("message") or d.get("code") or "OSRM")
    ro = d["routes"][0]
    return _alleger([[float(x), float(y)] for x, y in ro["geometry"]["coordinates"]]), \
        ro["distance"] / 1000.0, ro["duration"] / 3600.0


def chemin_cache(d_donnees, instance):
    return os.path.join(d_donnees, "routes", os.path.splitext(os.path.basename(instance))[0] + ".json")


def lire_cache(d_donnees, instance):
    ch = chemin_cache(d_donnees, instance)
    if os.path.exists(ch):
        try:
            with open(ch, encoding="utf-8") as fo:
                return json.load(fo)
        except Exception:
            return {}
    return {}


def ecrire_cache(d_donnees, instance, cache):
    ch = chemin_cache(d_donnees, instance)
    os.makedirs(os.path.dirname(ch), exist_ok=True)
    with open(ch, "w", encoding="utf-8") as fo:
        json.dump(cache, fo, ensure_ascii=False)


def _cle(a_nom, b_nom):
    return "%s|%s" % (a_nom, b_nom)


def _meme(p, q):
    return abs(p[0] - q[0]) < 1e-4 and abs(p[1] - q[1]) < 1e-4


def liaisons(pos, sites, fourn):
    """Liaisons du réseau : (origine, destination, type)."""
    out = [(m, "factory", "appro") for m in fourn]
    out += [("factory", s, "livraison") for s in sites]
    return out


def routes_reseau(pos, sites, fourn, cache=None):
    """Dict (a, b) -> {path [[lon, lat]...], km, h, axes, source} pour toutes les liaisons.
    Utilise le tracé OSRM en cache s'il correspond aux coordonnées actuelles, sinon le réseau simplifié."""
    cache = cache or {}
    out = {}
    for a_n, b_n, typ in liaisons(pos, sites, fourn):
        a = (float(pos.loc[a_n, "lat"]), float(pos.loc[a_n, "lon"]))
        b = (float(pos.loc[b_n, "lat"]), float(pos.loc[b_n, "lon"]))
        c = cache.get(_cle(a_n, b_n))
        if c and _meme(c["a"], a) and _meme(c["b"], b):
            out[(a_n, b_n)] = {"path": c["path"], "km": c["km"], "h": c["h"], "axes": [], "source": "OSRM",
                               "type": typ}
        else:
            p, d, h, axes, src = route_simplifiee(a, b)
            out[(a_n, b_n)] = {"path": p, "km": d, "h": h, "axes": axes, "source": src, "type": typ}
    return out


def calculer_osrm(pos, sites, fourn, cache, progression=None):
    """Calcule les tracés OSRM manquants ou périmés. Renvoie (cache mis à jour, nb calculés, erreurs)."""
    import time
    legs = liaisons(pos, sites, fourn)
    n, err = 0, []
    for i, (a_n, b_n, _t) in enumerate(legs):
        a = (float(pos.loc[a_n, "lat"]), float(pos.loc[a_n, "lon"]))
        b = (float(pos.loc[b_n, "lat"]), float(pos.loc[b_n, "lon"]))
        c = cache.get(_cle(a_n, b_n))
        if c and _meme(c["a"], a) and _meme(c["b"], b):
            continue
        try:
            p, d, h = route_osrm(a, b)
            cache[_cle(a_n, b_n)] = {"a": list(a), "b": list(b), "path": p, "km": d, "h": h}
            n += 1
        except Exception as e:  # noqa: BLE001
            err.append("%s → %s : %s" % (a_n, b_n, e))
        if progression:
            progression((i + 1) / float(len(legs)))
        time.sleep(1.0)  # politesse envers le serveur public
    return cache, n, err


# --------------------------------------------------------------------------------------------
# Géométrie le long d'un tracé
# --------------------------------------------------------------------------------------------
def _cumul(path):
    c = [0.0]
    for p, q in zip(path, path[1:]):
        c.append(c[-1] + km((p[1], p[0]), (q[1], q[0])))
    return c


def point_sur(path, x, cumul=None):
    """Point [lon, lat] à la fraction x (0–1) de la longueur du tracé, et cap (degrés, 0 = est, sens trigo)."""
    x = min(max(x, 0.0), 1.0)
    c = cumul or _cumul(path)
    L = c[-1] or 1e-9
    cible = x * L
    for i in range(1, len(path)):
        if c[i] >= cible or i == len(path) - 1:
            seg = (c[i] - c[i - 1]) or 1e-9
            u = (cible - c[i - 1]) / seg
            p, q = path[i - 1], path[i]
            lon = p[0] + (q[0] - p[0]) * u
            lat = p[1] + (q[1] - p[1]) * u
            ang = math.degrees(math.atan2(q[1] - p[1], (q[0] - p[0]) * math.cos(math.radians(lat))))
            return [lon, lat], ang
    return list(path[-1]), 0.0


def sous_chemin(path, x0, x1, cumul=None):
    """Portion du tracé entre les fractions x0 et x1."""
    c = cumul or _cumul(path)
    L = c[-1] or 1e-9
    a, _ = point_sur(path, x0, c)
    b, _ = point_sur(path, x1, c)
    milieu = [p for p, d in zip(path, c) if x0 * L < d < x1 * L]
    return [a] + milieu + [b]
