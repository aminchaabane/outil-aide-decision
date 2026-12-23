# -*- coding: utf-8 -*-
"""
Expérience P1 : planification intégrée et coordination -> intégration de la chaîne hors site,
par la synchronisation des flux et la visibilité des interdépendances (mémoire de S. P. Tewining,
proposition P1 / QR1).

Trois façons de planifier le même réseau sont comparées :

  integre       le GA de Y. Hamouda sur l'instance complète (référence : usine, transport et
                montage des sites optimisés ensemble)
  projet        projet par projet : chaque site est optimisé seul sur une sous-instance (il croit
                disposer seul de l'usine et des véhicules) ; les plans sont réunis (priorité entre
                projets = échéance la plus proche) et décodés ensemble, ce qui révèle les conflits
                sur les ressources partagées
  hierarchique  production -> transport -> montage : l'usine produit tous les modules au plus tôt
                selon son propre ordre (option PREPRODUCE_ALL_MODULES_FOR_TIME du script), le
                transport suit une règle fixe (lots maximaux = capacité de stockage du site), et le
                GA n'optimise que le montage (priorités, modes, priorités entre sites)

Le code de Y. Hamouda n'est pas modifié : les contrefactuels enveloppent son décodeur, comme
moteur.optimiser_a_t. Budget de calcul : chaque décideur (le planificateur intégré, chaque site,
le planificateur du montage) reçoit la même population et le même nombre de générations, ce qui
avantage plutôt les plans découplés (le projet par projet fait 10 optimisations).

Ce module contient aussi le calcul des indicateurs (synchronisation, visibilité, intégration) et
de la médiation (H1a, H1b, H1c), utilisés par la page ANALYZE › « Intégration (P1) ».
"""
import copy
import math
from collections import defaultdict
from contextlib import contextmanager

import numpy as np
import pandas as pd

PLANS_P1 = ["integre", "projet", "sequentiel", "hierarchique"]
PLANS_DEFAUT = ["integre", "projet", "sequentiel"]
NOMS_PLANS = {"integre": "Intégré multi-projets", "projet": "Projet par projet",
              "sequentiel": "Séquentiel par phases (production, puis transport, puis montage)",
              "hierarchique": "Hiérarchique (production → transport → montage)",
              "hierarchique_jat": "Hiérarchique + livraisons juste-à-temps (test de mécanisme)"}
GENE_LOTS_MAX = 0.99   # politique de livraison du décodeur : >= 0,66 -> lot = capacité de stockage du site
GENE_LOT_BESOIN = 0.10  # < 0,33 -> lot = besoin de l'activité (juste-à-temps)


# ============================================================================
# 1. Contrefactuels de planification
# ============================================================================

def supporte_hierarchique(mod):
    return hasattr(mod, "PREPRODUCE_ALL_MODULES_FOR_TIME")


def sous_instance(data, site):
    """Données d'un seul site (projet) : le planificateur du site ignore les autres projets."""
    autres = set(data["P"]) - {site}
    d = {}
    for k, v in data.items():
        if isinstance(v, dict) and not hasattr(v, "default_factory"):
            d[k] = {kk: vv for kk, vv in v.items()
                    if not (kk in autres or (isinstance(kk, tuple) and any(x in autres for x in kk)))}
        else:
            d[k] = copy.deepcopy(v)
    d["P"] = [site]
    return d


def _ordre_echeance(data):
    """Gène de priorité des projets : échéance la plus proche = valeur la plus faible = servi d'abord."""
    P = list(data["P"])
    tri = sorted(P, key=lambda p: (float(data.get("deadline", {}).get(p, 1e9)), P.index(p)))
    n = max(1, len(P) - 1)
    return {p: (0.05 + 0.9 * i / n) if len(P) > 1 else 0.5 for i, p in enumerate(tri)}


def reunir_genes(mod, data, plans_sites):
    """Assemble les chromosomes optimisés site par site en un chromosome de l'instance complète."""
    idx = mod.ProblemIndex(data)
    g = np.full(idx.n_genes, 0.5)
    prio = _ordre_echeance(data)
    for i, p in enumerate(idx.project_keys):
        g[idx.project_slice.start + i] = prio[p]
    veh = defaultdict(list)
    for p, (sub_idx, sub_genes) in plans_sites.items():
        sg = np.asarray(sub_genes, dtype=float)
        for nom_sl, cles in (("activity", "activity_keys"), ("mode", "mode_keys"), ("delivery", "delivery_keys")):
            if not hasattr(idx, nom_sl + "_slice"):  # le modèle min-coût n'a pas de gènes de livraison
                continue
            sl_sub, sl = getattr(sub_idx, nom_sl + "_slice"), getattr(idx, nom_sl + "_slice")
            pos = {k: j for j, k in enumerate(getattr(idx, cles))}
            for j, k in enumerate(getattr(sub_idx, cles)):
                if k in pos:
                    g[sl.start + pos[k]] = sg[sl_sub.start + j]
        for j, v in enumerate(sub_idx.vehicle_keys):
            veh[v].append(sg[sub_idx.vehicle_slice.start + j])
    for j, v in enumerate(idx.vehicle_keys):
        if veh.get(v):
            g[idx.vehicle_slice.start + j] = float(np.mean(veh[v]))
    return g


def plan_projet_par_projet(mod, data, graine, optimiser, log=print):
    """Optimise chaque site seul, puis décode l'ensemble. Renvoie (plan conjoint, fins locales attendues)."""
    plans_sites, attendu, couts = {}, {}, {}
    for p in data["P"]:
        d_p = sous_instance(data, p)
        best, _ = optimiser(mod, d_p, graine)
        plans_sites[p] = (mod.ProblemIndex(d_p), np.array(best.genes, dtype=float))
        ok = best.penalty <= 1e-6
        attendu[p] = float(best.schedule["site_completion"].get(p, np.nan)) if ok else np.nan
        couts[p] = float(best.schedule["raw_cost"]) if ok else np.nan
        log(f"  {p} planifié seul : fin attendue {attendu[p]:.0f}, coût {couts[p]:.0f}")
    genes = reunir_genes(mod, data, plans_sites)
    return genes, attendu, couts


def agregats_isoles(attendu, couts):
    """Agrégats du modèle exact projet par projet de Y. Hamouda (projets_non_integres_min_*.py) :
    plans isolés additionnés, sans décodage conjoint."""
    v = [x for x in attendu.values() if not pd.isna(x)]
    c = [x for x in couts.values() if not pd.isna(x)]
    return {"Isoles_T_successif": float(sum(v)) if v else np.nan,
            "Isoles_T_parallele_sans_conflit": float(max(v)) if v else np.nan,
            "Isoles_C_somme": float(sum(c)) if len(c) == len(couts) else np.nan}


@contextmanager
def regles_hierarchiques(mod, data, lot=GENE_LOTS_MAX):
    """Pendant le bloc : production poussée (usine planifiée seule) et livraisons par règle fixe."""
    idx = mod.ProblemIndex(data)
    sl_del, sl_veh = idx.delivery_slice, idx.vehicle_slice
    origine = mod.FeasibleDecoder.decode
    pre = mod.PREPRODUCE_ALL_MODULES_FOR_TIME

    def decode(self, ind):
        g = np.array(ind.genes, dtype=float)
        if len(g) == idx.n_genes:
            g[sl_del] = lot
            g[sl_veh] = 0.5
        ind.genes = g
        return origine(self, ind)

    mod.FeasibleDecoder.decode = decode
    mod.PREPRODUCE_ALL_MODULES_FOR_TIME = True
    try:
        yield
    finally:
        mod.FeasibleDecoder.decode = origine
        mod.PREPRODUCE_ALL_MODULES_FOR_TIME = pre


# --- Séquentiel par phases (définition du modèle exact de Y. Hamouda, sequentiel_min_*.py) -------------
#   1) aucune livraison avant la fin de TOUTE la production ;
#   2) aucune activité d'un site avant la fin du transport vers ce site.
# Le plan décodé par le GA est re-daté pour respecter ces deux barrières : mêmes lots de production,
# mêmes voyages (véhicule, quantités, durées) relancés au plus tôt après la fin de la production dans
# l'ordre d'origine de chaque véhicule, puis montage réordonnancé (SGS en série, ressources du site)
# après la fin du transport vers le site. Les coûts de stock sont recalculés (FIFO), le transport et
# l'assemblage gardent leur coût, les pénalités de retard suivent les nouvelles fins de site.

def _fifo_cout(entrees, sorties, cout_unitaire):
    return sum(q * w for q, w in _fifo(entrees, sorties)) * cout_unitaire


def sequentialiser(mod, data, sched):
    """Renvoie (schedule re-daté selon les barrières de phases, pénalité supplémentaire)."""
    t0 = getattr(mod, "TIME_START", 1)
    H = int(data["H"]) if "H" in data else max(data["T"])
    prod = [dict(r) for r in sched.get("production") or []]
    f_prod = max([float(r["Finish"]) for r in prod], default=float(t0))
    # 1) transport : chaque véhicule reprend ses voyages dans le même ordre, au plus tôt après f_prod
    libre = defaultdict(lambda: float(t0))
    trans = []
    for r in sorted(sched.get("transport") or [], key=lambda r: (float(r["Depart"]), str(r["Vehicle"]))):
        d0 = float(r["Depart"])
        dep = max(f_prod, libre[r["Vehicle"]])
        n = dict(r)
        n["Depart"] = dep
        n["Arrive"] = dep + float(r["Arrive"]) - d0
        n["ReturnAvailable"] = dep + float(r["ReturnAvailable"]) - d0
        libre[r["Vehicle"]] = n["ReturnAvailable"]
        trans.append(n)
    fin_transport = defaultdict(lambda: float(t0))
    for r in trans:
        fin_transport[r["Site"]] = max(fin_transport[r["Site"]], float(r["Arrive"]))
    # 2) montage : SGS en série par site, ordre d'origine, début >= fin du transport vers le site
    preds = defaultdict(list)
    for (a1, a2, p), flag in data["precedence_act"].items():
        if flag:
            preds[(p, a2)].append(a1)
    occ = defaultdict(lambda: defaultdict(float))
    fin, ass, penal = {}, [], 0.0
    restant = sorted(sched.get("assembly") or [], key=lambda r: (float(r["Start"]), str(r["Site"])))
    while restant:  # ordre d'origine, en respectant les précédences (déjà vraies dans le plan d'origine)
        r = next(x for x in restant if all((x["Site"], a) in fin for a in preds[(x["Site"], x["Activity"])]))
        restant.remove(r)
        p, a, mo = r["Site"], r["Activity"], r["Mode"]
        dur = float(data["t_act_mode"][(a, p, mo)])
        st = int(math.ceil(max([fin_transport[p]] + [fin[(p, b)] for b in preds[(p, a)]])))
        usage = {k: data["rr_usage_mode"].get((a, p, mo, k), 0.0) for k in data["RRA"]}

        def libre_a(t):
            return all(occ[(p, k)][u] + q <= data["rra_by_project"].get((p, k), 0.0) + 1e-9
                       for k, q in usage.items() if q > 0
                       for u in range(t, t + max(1, int(math.ceil(dur)))))
        while not libre_a(st) and st <= H + 10 * H:
            st += 1
        for k, q in usage.items():
            if q > 0:
                for u in range(st, st + max(1, int(math.ceil(dur)))):
                    occ[(p, k)][u] += q
        fin[(p, a)] = st + dur
        n = dict(r)
        n["Start"], n["Finish"] = st, st + dur
        ass.append(n)
    completion = {p: max([fin[(p, a)] for a in data["A"][p] if (p, a) in fin], default=float(H))
                  for p in data["P"]}
    T = max(completion.values()) if completion else float(H)
    viol = list(sched.get("violations") or [])
    if T > H:
        penal += getattr(mod, "BIG_PENALTY", 1e9) * (T - H)
        viol.append({"Type": "Global horizon (séquentiel par phases)",
                     "Detail": f"Makespan {T:g} > H {H}", "Amount": T - H})
    # 3) coûts
    c = dict(sched.get("costs") or {})
    debut = {(r["Site"], r["Activity"]): float(r["Start"]) for r in ass}
    usine = site = 0.0
    for m in data["M"]:
        ent = [(t0, float(data["initial_stock"].get(m, 0.0)))] + \
              [(float(r["Finish"]), float(r["Qty"])) for r in prod if r["Module"] == m]
        usine += _fifo_cout(ent, [(float(r["Depart"]), float(r["Qty"])) for r in trans if r["Module"] == m],
                            data["stock_cost"].get(m, 0.0))
        for p in data["P"]:
            arr = [(float(r["Arrive"]), float(r["Qty"])) for r in trans if r["Site"] == p and r["Module"] == m]
            if arr:
                conso = [(debut[(p, a)], q) for (a, pp, mm), q in data["req_modules"].items()
                         if pp == p and mm == m and (p, a) in debut and q > 0]
                site += _fifo_cout(arr, conso, data["site_stock_cost"].get((p, m), 0.0))
    c["FactoryStockCost"], c["SiteStockCost"] = usine, site
    c["DelayCost"] = sum(max(0.0, completion[p] - data["deadline"].get(p, H)) * data["delay_cost"].get(p, 0.0)
                         for p in data["P"])
    out = dict(sched)
    out.update({"production": prod, "transport": trans, "assembly": ass, "site_completion": completion,
                "raw_time": T, "costs": c,
                "raw_cost": sum(c.get(k, 0.0) for k in ("FactoryStockCost", "TransportCost", "SiteStockCost",
                                                        "AssemblyCost", "DelayCost")),
                "fin_production": f_prod, "fin_transport": dict(fin_transport), "violations": viol})
    return out, penal


@contextmanager
def barrieres_phases(mod, data):
    """Pendant le bloc, chaque décodage produit un plan séquentiel par phases (le GA optimise sous ces barrières)."""
    origine = mod.FeasibleDecoder.decode

    def decode(self, ind):
        out = origine(self, ind)
        res = out if out is not None else ind
        s, pen = sequentialiser(mod, self.data, res.schedule)
        res.schedule = s
        res.penalty = float(res.penalty) + pen
        res.f_time = s["raw_time"] + res.penalty
        res.f_cost = s["raw_cost"] + res.penalty
        return out

    mod.FeasibleDecoder.decode = decode
    try:
        yield
    finally:
        mod.FeasibleDecoder.decode = origine


def decoder(mod, data, genes, plan):
    """Décode un chromosome selon la logique de planification du plan (sans optimisation)."""
    import run_scenarios as rs
    if plan == "sequentiel":
        with barrieres_phases(mod, data):
            return rs.decode_genes(mod, data, genes)
    if plan in ("hierarchique", "hierarchique_jat"):
        with regles_hierarchiques(mod, data, GENE_LOT_BESOIN if plan == "hierarchique_jat" else GENE_LOTS_MAX):
            return rs.decode_genes(mod, data, genes)
    return rs.decode_genes(mod, data, genes)


def debut_perturbation(lignes, defaut=1):
    """Première période touchée par un scénario (colonne from_period ; vide = début du projet)."""
    v = []
    for r in lignes:
        try:
            x = float(r.get("from_period"))
            if not math.isnan(x):
                v.append(int(x))
        except (TypeError, ValueError):
            pass
    return min(v) if v else defaut


# ============================================================================
# 2. Indicateurs
# ============================================================================

def _fifo(entrees, sorties):
    """Appariement premier entré, premier sorti. entrees / sorties : listes (t, qté).
    Renvoie la liste des (qté, attente) appariées."""
    E = sorted([[float(t), float(q)] for t, q in entrees if q > 1e-9])
    S = sorted([[float(t), float(q)] for t, q in sorties if q > 1e-9])
    out, i = [], 0
    for ts, qs in S:
        while qs > 1e-9 and i < len(E):
            q = min(qs, E[i][1])
            out.append((q, max(0.0, ts - E[i][0])))
            qs -= q
            E[i][1] -= q
            if E[i][1] <= 1e-9:
                i += 1
    return out


def _moy(paires):
    q = sum(a for a, _ in paires)
    return sum(a * b for a, b in paires) / q if q > 1e-9 else np.nan


def indicateurs_synchro(plan, data, k_jat=5):
    """Indicateurs de synchronisation des flux d'un plan (dictionnaire extrait par le moteur)."""
    prod = plan.get("production") or []
    trans = plan.get("transport") or []
    ass = plan.get("assembly") or []
    T = float(plan.get("raw_time") or 0) or 1.0
    M = list(data["M"])
    debut = {(str(r["Site"]), str(r["Activity"])): float(r["Start"]) for r in ass}

    attente_usine, attente_site, bout_en_bout = [], [], []
    stock_usine = stock_site = 0.0
    for m in M:
        ent = [(1.0, float(data["initial_stock"].get(m, 0.0)))]
        ent += [(float(r["Finish"]), float(r["Qty"])) for r in prod if r["Module"] == m]
        dep = [(float(r["Depart"]), float(r["Qty"])) for r in trans if r["Module"] == m]
        a_u = _fifo(ent, dep)
        attente_usine += a_u
        stock_usine += sum(q * w for q, w in a_u)
        # bout en bout : disponibilité usine -> pose (toutes destinations confondues)
        conso_m = [(debut[(p, a)], q) for (a, p, mm), q in data["req_modules"].items()
                   if mm == m and (str(p), str(a)) in debut and q > 0]
        bout_en_bout += _fifo(ent, conso_m)
    for p in data["P"]:
        for m in M:
            arr = [(float(r["Arrive"]), float(r["Qty"])) for r in trans if r["Site"] == p and r["Module"] == m]
            if not arr:
                continue
            conso = [(debut[(str(p), str(a))], q) for (a, pp, mm), q in data["req_modules"].items()
                     if pp == p and mm == m and (str(p), str(a)) in debut and q > 0]
            a_s = _fifo(arr, conso)
            attente_site += a_s
            stock_site += sum(q * w for q, w in a_s)
    q_site = sum(q for q, _ in attente_site)
    jat = sum(q for q, w in attente_site if w <= k_jat) / q_site if q_site > 1e-9 else np.nan
    return {
        "Attente_usine_depart": _moy(attente_usine),
        "Attente_livraison_montage": _moy(attente_site),
        "Delai_usine_pose": _moy(bout_en_bout),
        "Stock_moyen_usine": stock_usine / T,
        "Stock_moyen_sites": stock_site / T,
        "Taux_JAT": jat,
    }


def interdependances(data):
    """Inventaire des interdépendances du réseau, par famille.
    production-montage et transport-montage : une par couple (site, module) demandé ;
    partage entre sites : une par paire de sites qui demandent un même module (usine et véhicules communs)."""
    demande = defaultdict(set)
    for (a, p, m), q in data["req_modules"].items():
        if q > 0 and p in data["P"]:
            demande[m].add(p)
    couples = sum(len(s) for s in demande.values())
    paires = set()
    for s in demande.values():
        s = sorted(s)
        paires |= {(s[i], s[j]) for i in range(len(s)) for j in range(i + 1, len(s))}
    return {"production_montage": couples, "transport_montage": couples, "partage_sites": len(paires)}


VUES = {  # familles d'interdépendances que chaque façon de planifier prend en compte au moment du plan
    "integre": {"production_montage", "transport_montage", "partage_sites"},
    "projet": {"production_montage", "transport_montage"},
    "hierarchique": {"partage_sites"},
    "sequentiel": {"partage_sites"},
    "hierarchique_jat": {"partage_sites", "transport_montage"},
}


def visibilite(plan_type, data):
    inv = interdependances(data)
    tot = sum(inv.values())
    vu = sum(v for k, v in inv.items() if k in VUES.get(plan_type, set()))
    return {"Interdependances_vues_%": 100.0 * vu / tot if tot else np.nan,
            **{f"Interd_{k}": v for k, v in inv.items()}}


def conflits(plan, attendu):
    """Écart entre les fins de site que chaque planificateur local attendait et les fins réelles."""
    if not attendu:
        return {"Conflits_sites_decales": 0, "Conflits_glissement_total": 0.0}
    fin = plan.get("site_completion") or {}
    ecarts = [float(fin.get(p, np.nan)) - float(t) for p, t in attendu.items()
              if not (pd.isna(t) or pd.isna(fin.get(p, np.nan)))]
    return {"Conflits_sites_decales": int(sum(1 for e in ecarts if e > 0.5)),
            "Conflits_glissement_total": float(sum(max(0.0, e) for e in ecarts))}


def integration(plan, data):
    fin = plan.get("site_completion") or {}
    retards = [max(0.0, float(fin[p]) - float(data["deadline"][p])) for p in data["P"]
               if p in fin and p in data.get("deadline", {})]
    return {"Sites_en_retard": int(sum(1 for r in retards if r > 0.5)),
            "Retard_total": float(sum(retards)),
            "Ecart_type_retards": float(np.std(retards)) if retards else np.nan}


def courbes_cumulees(plan, data):
    """Courbes cumulées (toutes les unités de modules) : disponibles à l'usine, livrées sur site, posées."""
    T = int(float(plan.get("raw_time") or 0)) + 1
    if T <= 1:
        return {}
    debut = {(str(r["Site"]), str(r["Activity"])): float(r["Start"]) for r in plan.get("assembly") or []}
    ev = {"usine": [(1.0, sum(float(data["initial_stock"].get(m, 0.0)) for m in data["M"]))],
          "livre": [], "pose": []}
    ev["usine"] += [(float(r["Finish"]), float(r["Qty"])) for r in plan.get("production") or []]
    ev["livre"] = [(float(r["Arrive"]), float(r["Qty"])) for r in plan.get("transport") or []]
    ev["pose"] = [(debut[(str(p), str(a))], float(q)) for (a, p, m), q in data["req_modules"].items()
                  if (str(p), str(a)) in debut and q > 0]
    t = np.arange(1, T + 1)
    out = {"t": t.tolist()}
    for k, e in ev.items():
        if not e:
            out[k] = [0.0] * len(t)
            continue
        tt = np.array([x for x, _ in e])
        qq = np.array([y for _, y in e])
        # marche d'escalier : quantité cumulée arrivée au plus tard en t
        out[k] = [float(qq[tt <= x].sum()) for x in t]
    return out


def tous_indicateurs(plan, data, plan_type, attendu=None, k_jat=5):
    return {**indicateurs_synchro(plan, data, k_jat), **visibilite(plan_type, data),
            **conflits(plan, attendu or {}), **integration(plan, data)}


# ============================================================================
# 3. Analyse : H1a (effet total), H1b (vers les médiateurs), H1c (médiation)
# ============================================================================

INDICATEURS_M = {
    "Delai_usine_pose": "Délai usine → pose (périodes)",
    "Attente_livraison_montage": "Attente livraison → montage (périodes)",
    "Attente_usine_depart": "Attente usine → départ (périodes)",
    "Stock_moyen_usine": "Stock moyen à l'usine (modules)",
    "Stock_moyen_sites": "Stock moyen sur les sites (modules)",
    "Taux_JAT": "Taux juste-à-temps (part livrée ≤ k périodes avant le besoin)",
    "Conflits_glissement_total": "Conflits non anticipés (glissement total des fins de site)",
}
SENS_M = {"Taux_JAT": -1}  # un taux JAT plus élevé = meilleure synchronisation (les autres : plus bas = mieux)
INDICATEURS_Y = {
    "T_global_max": "Durée totale T (périodes)",
    "C_total": "Coût total C ($)",
    "Retard_total": "Retard total sur les échéances (périodes)",
    "Cout_retard": "Pénalités de retard ($)",
}


_T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145,
         2.131, 2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048,
         2.045, 2.042]


def t975(ddl):
    """Quantile 97,5 % de la loi de Student (même table que lancement.py)."""
    return _T975[ddl - 1] if ddl <= 30 else 1.96 + 2.4 / ddl


N_MIN_IC = 3     # situations appariées minimales pour un verdict H1a / H1b
N_MIN_BOOT = 5   # situations minimales pour l'IC bootstrap de l'effet indirect (H1c)


def ic95(x):
    x = np.asarray([v for v in x if not pd.isna(v)], dtype=float)
    n = len(x)
    if n == 0:
        return np.nan, np.nan, np.nan, 0
    m = float(x.mean())
    if n < 2:
        return m, np.nan, np.nan, n
    h = float(t975(n - 1) * x.std(ddof=1) / math.sqrt(n))
    return m, m - h, m + h, n


def ecarts_apparies(df, contraste, col):
    """Écart (plan découplé − intégré) apparié par situation (scénario × graine)."""
    a = df[df["Planification"] == contraste].set_index(["Scenario", "Graine"])[col]
    b = df[df["Planification"] == "integre"].set_index(["Scenario", "Graine"])[col]
    j = pd.concat([a.rename("x"), b.rename("ref")], axis=1).dropna()
    return (j["x"] - j["ref"]).values


def _ols(X, y):
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta


def mediation(df, contraste, m_col, y_col, n_boot=1000, graine=0):
    """Médiation simple X -> M -> Y (X = 1 pour le plan découplé, 0 pour l'intégré), effets fixes de situation.
    a : X -> M ; b : M -> Y à X constant ; c : effet total ; c' : effet direct ; indirect = a × b
    (IC bootstrap percentile en rééchantillonnant les situations)."""
    d = df[df["Planification"].isin(["integre", contraste])][["Scenario", "Graine", "Planification", m_col, y_col]]
    d = d.dropna()
    if d.empty or d["Planification"].nunique() < 2:
        return None
    d = d.assign(X=(d["Planification"] == contraste).astype(float),
                 sit=d["Scenario"].astype(str) + "§" + d["Graine"].astype(str))
    sits = d["sit"].unique()

    def effets(dd):
        # effets fixes de situation : on centre M, Y et X dans chaque situation
        z = dd.copy()
        for c in ("X", m_col, y_col):
            z[c] = z[c] - z.groupby("sit")[c].transform("mean")
        X, M, Y = z["X"].values, z[m_col].values.astype(float), z[y_col].values.astype(float)
        if np.allclose(X, 0):
            return None
        a = _ols(X[:, None], M)[0]
        c = _ols(X[:, None], Y)[0]
        if np.allclose(M, 0):
            return a, 0.0, c, c
        cp, b = _ols(np.column_stack([X, M]), Y)
        return a, b, c, cp

    e = effets(d)
    if e is None:
        return None
    a, b, c, cp = e
    rng = np.random.default_rng(graine)
    boot = []
    groupes = {s: d[d["sit"] == s] for s in sits}
    for _ in range(n_boot):
        tir = rng.choice(sits, len(sits), replace=True)
        dd = pd.concat([groupes[s].assign(sit=f"{s}#{i}") for i, s in enumerate(tir)])
        r = effets(dd)
        if r is not None:
            boot.append(r[0] * r[1])
    lo, hi = (np.percentile(boot, [2.5, 97.5]) if len(boot) >= 20 else (np.nan, np.nan))
    return {"a": a, "b": b, "c": c, "c_prime": cp, "indirect": a * b, "ic_bas": float(lo), "ic_haut": float(hi),
            "part_mediee": (a * b / c) if abs(c) > 1e-9 else np.nan, "n_situations": len(sits)}


def verdict_h1a(df, contraste):
    """H1a : le plan découplé fait-il moins bien que l'intégré (T ou C), IC 95 % apparié ?"""
    lignes = []
    for col in ("T_global_max", "C_total", "Retard_total"):
        m, lo, hi, n = ic95(ecarts_apparies(df, contraste, col))
        lignes.append({"Indicateur": col, "Ecart_moyen": m, "IC_bas": lo, "IC_haut": hi, "n": n})
    t = pd.DataFrame(lignes)
    pire = (t["IC_bas"] > 0).sum()
    mieux = (t["IC_haut"] < 0).sum()
    if t["n"].max() < N_MIN_IC:
        v = "indicative (moins de 3 situations)"
    elif pire and not mieux:
        v = "appuyée"
    elif pire and mieux:
        v = "nuancée"
    else:
        v = "non appuyée"
    return v, t


def verdict_h1b(df, contraste):
    """H1b : le plan découplé synchronise-t-il moins bien (indicateurs de synchronisation) ?"""
    lignes = []
    for col in ("Delai_usine_pose", "Attente_livraison_montage", "Stock_moyen_usine", "Stock_moyen_sites", "Taux_JAT",
                "Conflits_glissement_total"):
        if col not in df:
            continue
        d = ecarts_apparies(df, contraste, col) * SENS_M.get(col, 1)
        m, lo, hi, n = ic95(d)
        lignes.append({"Indicateur": col, "Desynchronisation_moyenne": m, "IC_bas": lo, "IC_haut": hi, "n": n})
    t = pd.DataFrame(lignes)
    pire = int((t["IC_bas"] > 0).sum())
    mieux = int((t["IC_haut"] < 0).sum())
    if t["n"].max() < N_MIN_IC:
        v = "indicative (moins de 3 situations)"
    else:
        v = "appuyée" if pire and not mieux else "nuancée" if pire else "non appuyée"
    return v, t


def verdict_h1c(med):
    if med is None:
        return "non calculable"
    if pd.isna(med["ic_bas"]) or med["n_situations"] < N_MIN_BOOT:
        return "non calculable (moins de 5 situations)"
    if med["ic_bas"] > 0 or med["ic_haut"] < 0:
        if np.sign(med["indirect"]) == np.sign(med["c"]) and abs(med["c"]) > 1e-9:
            return "appuyée"
        return "nuancée (effet indirect de sens opposé à l'effet total)"
    return "non appuyée"


def test_mecanisme(df, y_col="C_total"):
    """Part de l'écart hiérarchique − intégré qui disparaît quand on impose seulement des livraisons JAT.
    df : une ligne par plan et par situation (plan de base et plans existants sous perturbation)."""
    piv = df.pivot_table(index=["Scenario", "Graine"], columns="Planification",
                                                         values=y_col)
    if not {"integre", "hierarchique", "hierarchique_jat"} <= set(piv.columns):
        return None
    ecart = piv["hierarchique"] - piv["integre"]
    gain = piv["hierarchique"] - piv["hierarchique_jat"]
    ok = ecart.abs() > 1e-9
    if not ok.any():
        return None
    part = (gain[ok] / ecart[ok]).clip(-2, 2)
    return {"ecart_moyen": float(ecart.mean()), "gain_jat_moyen": float(gain.mean()),
            "part_comblee": float(part.mean()), "n": int(ok.sum())}
