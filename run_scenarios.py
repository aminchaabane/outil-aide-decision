# -*- coding: utf-8 -*-
"""
Banc d'essai de scenarios de perturbation pour les modeles GA-SSGS de Yassine.

Le code de Yassine n'est PAS modifie : ce script importe un de ses fichiers
(ex. ga_ssgs_min_time_rnr_deliveries.py), lit l'instance Excel avec sa propre
fonction read_excel_data, applique une perturbation au dictionnaire de donnees,
puis compare trois plans :

  base           plan optimise sur les donnees nominales
  sans_replanif  le meme plan (memes priorites = memes genes) decode sur les
                 donnees perturbees : le decodeur SSGS decale les activites,
                 sans nouvelle optimisation  -> capacite d'ABSORPTION
  avec_replanif  nouvelle optimisation GA sur les donnees perturbees
                 -> capacite d'ADAPTATION / reconfiguration

Usage :
  python run_scenarios.py --model chemin/ga_ssgs_min_time_rnr_deliveries.py \
      --input instance.xlsx --scenarios scenarios.xlsx --out resultats.xlsx \
      --seeds 1 2 3 --generations 150 --pop 60

Fichier de scenarios (Excel ou CSV), une ligne par perturbation ; plusieurs
lignes avec le meme nom de scenario se cumulent :
  scenario      nom du scenario (ex. S1_retard_acier_10)
  perturbation  voir PERTURBATIONS ci-dessous
  target        ressource, site, vehicule ou module vise ; vide ou * = tous
  from_period   debut de la fenetre (vide = 1)
  to_period     fin de la fenetre (vide = horizon)
  magnitude     ampleur (periodes de retard, fraction perdue, unites ajoutees...)
  prob          probabilite par livraison (uniquement delivery_random_delay)

PERTURBATIONS
  delivery_delay         decale de `magnitude` periodes les livraisons de la
                         ressource non renouvelable `target` prevues dans la fenetre
  delivery_random_delay  chaque livraison de la fenetre est retardee avec la
                         probabilite `prob`, d'un nombre entier tire dans
                         [1, magnitude] (le tirage depend de la graine)
  delivery_shortfall     retire la fraction `magnitude` des quantites livrees
                         dans la fenetre (1.0 = livraison annulee)
  safety_stock           ajoute `magnitude` unites au stock initial de `target`
                         (tampon ; son cout n'est pas compte par le modele)
  prod_capacity_loss     retire la fraction `magnitude` de la ressource
                         renouvelable d'usine `target` pendant la fenetre
  site_crew_loss         retire la fraction `magnitude` de la ressource
                         renouvelable d'assemblage `target` sur le site
                         indique par la colonne site (tout l'horizon : le
                         modele n'a pas de calendrier pour ces ressources)
  travel_time_increase   multiplie par (1 + magnitude) les temps de trajet
                         vers/depuis le site `target`
  vehicle_unavailable    rend le vehicule `target` incompatible avec tous les
                         modules (tout l'horizon)
  site_stock_capacity    multiplie par `magnitude` la capacite de stockage
                         site (target = site)
  deadline_shift         ajoute `magnitude` periodes a l'echeance du site `target`
"""

import argparse
import copy
import importlib.util
import math
import os
import random
import sys
import time

import numpy as np
import pandas as pd


# ----------------------------------------------------------------------
# Chargement du modele de Yassine
# ----------------------------------------------------------------------

def load_model(path):
    spec = importlib.util.spec_from_file_location("modele_yassine", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if hasattr(mod, "run_ga_min_time"):
        mod._runner = mod.run_ga_min_time
        mod._fitness = mod.fitness_min_time
        mod._objective = "min_time"
    elif hasattr(mod, "run_ga_min_cost"):
        mod._runner = mod.run_ga_min_cost
        mod._fitness = mod.fitness_min_cost
        mod._objective = "min_cost"
    else:
        raise ValueError("Fichier modele non reconnu (run_ga_min_time / run_ga_min_cost absent)")
    return mod


def optimise(mod, data, seed):
    """Lance le GA du modele et renvoie la meilleure solution de l'archive."""
    mod.RANDOM_SEED = seed
    archive = mod._runner(data)
    return min(archive, key=mod._fitness)


def decode_genes(mod, data, genes):
    index = mod.ProblemIndex(data)
    if index.n_genes != len(genes):
        raise ValueError("La perturbation a change la taille du chromosome "
                         "(projets, activites, vehicules ou modules modifies).")
    decoder = mod.FeasibleDecoder(data, index)
    return decoder.decode(mod.Individual(np.array(genes, dtype=float)))


# ----------------------------------------------------------------------
# Perturbations appliquees au dictionnaire `data`
# ----------------------------------------------------------------------

def _targets(value, universe):
    if value is None or (isinstance(value, float) and math.isnan(value)) or str(value).strip() in ("", "*"):
        return list(universe)
    return [v.strip() for v in str(value).split(";") if v.strip() in universe]


def _num(value, default):
    try:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def apply_perturbation(data, row, rng):
    kind = str(row["perturbation"]).strip()
    H = data["H"]
    t0 = int(_num(row.get("from_period"), 1))
    t1 = int(_num(row.get("to_period"), H))
    mag = _num(row.get("magnitude"), 0.0)
    log = []

    if kind in ("delivery_delay", "delivery_random_delay", "delivery_shortfall"):
        if "nonrenewable_deliveries" not in data:
            raise ValueError("Ce modele ne lit pas de calendrier de livraisons : utiliser "
                             "une variante *_rnr_deliveries pour les perturbations de livraison.")
        for r in _targets(row.get("target"), data["nonrenewable_deliveries"].keys()):
            cal = data["nonrenewable_deliveries"][r]
            moves = [(t, q) for t, q in cal.items() if q > 0 and t0 <= t <= t1]
            for t, q in moves:
                if kind == "delivery_shortfall":
                    lost = q * min(1.0, max(0.0, mag))
                    cal[t] -= lost
                    log.append(f"{r}: livraison t={t} reduite de {lost:g}")
                    continue
                if kind == "delivery_delay":
                    d = int(round(mag))
                else:
                    if rng.random() >= _num(row.get("prob"), 0.5):
                        continue
                    d = rng.randint(1, max(1, int(round(mag))))
                cal[t] -= q
                if t + d <= H:
                    cal[t + d] += q
                    log.append(f"{r}: livraison t={t} -> t={t + d} ({q:g})")
                else:
                    log.append(f"{r}: livraison t={t} perdue (hors horizon)")

    elif kind == "safety_stock":
        for r in _targets(row.get("target"), data["initial_nonrenewable"].keys()):
            data["initial_nonrenewable"][r] += mag
            log.append(f"{r}: +{mag:g} en stock initial")

    elif kind == "prod_capacity_loss":
        for r in _targets(row.get("target"), data["available_renewable"].keys()):
            for t in range(max(1, t0), min(H, t1) + 1):
                data["available_renewable"][r][t] *= (1.0 - mag)
            log.append(f"{r}: -{mag:.0%} de capacite sur [{t0},{t1}]")

    elif kind == "site_crew_loss":
        sites = _targets(row.get("site"), data["P"])
        for r in _targets(row.get("target"), data["RRA"]):
            for p in sites:
                key = (p, r)
                if key in data["rra_by_project"]:
                    data["rra_by_project"][key] *= (1.0 - mag)
                    log.append(f"{p}/{r}: -{mag:.0%} sur tout l'horizon")

    elif kind == "travel_time_increase":
        sites = _targets(row.get("target"), data["P"])
        for (a, b), tt in list(data["t_trajet"].items()):
            if a in sites or b in sites:
                data["t_trajet"][(a, b)] = tt * (1.0 + mag)
        log.append(f"trajets {sites}: x{1 + mag:g}")

    elif kind == "vehicle_unavailable":
        for v in _targets(row.get("target"), data["V"]):
            for m in data["V_m"]:
                data["V_m"][m] = [x for x in data["V_m"][m] if x != v]
            log.append(f"vehicule {v} indisponible")

    elif kind == "site_stock_capacity":
        sites = _targets(row.get("target"), data["P"])
        for (p, m), c in list(data["site_stock_capacity"].items()):
            if p in sites:
                data["site_stock_capacity"][(p, m)] = c * mag
        log.append(f"capacite stock site {sites}: x{mag:g}")

    elif kind == "deadline_shift":
        for p in _targets(row.get("target"), data["P"]):
            data["deadline"][p] += mag
            log.append(f"echeance {p}: {mag:+g}")

    else:
        raise ValueError(f"Perturbation inconnue : {kind}")
    return log


# ----------------------------------------------------------------------
# Indicateurs
# ----------------------------------------------------------------------

def kpis(ind):
    s = ind.schedule
    c = s["costs"]
    ok = ind.penalty <= 1e-6
    # Plan infaisable (activite impossible a placer, budget/delai depasse...) :
    # T et C ne sont pas interpretables, on les laisse vides et on garde le type de violation.
    row = {
        "Faisable": ok,
        "Violations": len(s["violations"]),
        "Type_violation": "; ".join(sorted({v["Type"] for v in s["violations"]})),
        "T_global_max": s["raw_time"] if ok else np.nan,
        "C_total": s["raw_cost"] if ok else np.nan,
        "Cout_stock_usine": c.get("FactoryStockCost", 0.0),
        "Cout_transport": c.get("TransportCost", 0.0),
        "Cout_stock_site": c.get("SiteStockCost", 0.0),
        "Cout_assemblage": c.get("AssemblyCost", 0.0),
        "Cout_retard": c.get("DelayCost", 0.0),
        "Nb_voyages": len(s["transport"]),
    }
    for p, v in s["site_completion"].items():
        row[f"Fin_{p}"] = v if ok else np.nan
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--scenarios", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--horizon", type=int, default=None)
    ap.add_argument("--generations", type=int, default=None)
    ap.add_argument("--pop", type=int, default=None)
    ap.add_argument("--free-modes", action="store_true",
                    help="FORCE_FASTEST_ASSEMBLY_MODES = False (le choix de mode redevient un levier)")
    ap.add_argument("--no-replan", action="store_true",
                    help="ne pas reoptimiser apres perturbation (plus rapide)")
    args = ap.parse_args()

    mod = load_model(args.model)
    if args.horizon:
        mod.HORIZON = args.horizon
    if args.free_modes and hasattr(mod, "FORCE_FASTEST_ASSEMBLY_MODES"):
        mod.FORCE_FASTEST_ASSEMBLY_MODES = False
    if args.generations:
        mod.N_GENERATIONS = args.generations
    if args.pop:
        mod.POP_SIZE = args.pop
        mod.ELITE_SIZE = min(mod.ELITE_SIZE, max(2, args.pop // 6))

    if args.scenarios.lower().endswith(".csv"):
        sc = pd.read_csv(args.scenarios)
    else:
        sc = pd.read_excel(args.scenarios)

    base_data = mod.read_excel_data(args.input, mod.HORIZON)
    rows, logs = [], []
    t_start = time.time()

    for seed in args.seeds:
        print(f"\n=== Graine {seed} : optimisation nominale ({mod._objective})")
        base = optimise(mod, copy.deepcopy(base_data), seed)
        base_k = kpis(base)
        rows.append({"Scenario": "BASE", "Graine": seed, "Plan": "base", **base_k})

        for name, group in sc.groupby("scenario", sort=False):
            data = copy.deepcopy(base_data)
            rng = random.Random(f"{name}-{seed}")
            for _, r in group.iterrows():
                for line in apply_perturbation(data, r.to_dict(), rng):
                    logs.append({"Scenario": name, "Graine": seed, "Detail": line})

            no_rep = decode_genes(mod, data, base.genes)
            rows.append({"Scenario": name, "Graine": seed, "Plan": "sans_replanif", **kpis(no_rep)})
            if not args.no_replan:
                print(f"--- {name} : reoptimisation")
                rep = optimise(mod, data, seed)
                # Le GA est heuristique : s'il trouve pire que le plan existant,
                # le decideur garde le plan existant (replanifier ne peut pas nuire).
                rep = min([rep, no_rep], key=mod._fitness)
                rows.append({"Scenario": name, "Graine": seed, "Plan": "avec_replanif", **kpis(rep)})

    res = pd.DataFrame(rows)
    base_ref = res[res["Plan"] == "base"].set_index("Graine")[["T_global_max", "C_total"]]
    res["dT_vs_base"] = res.apply(lambda r: r["T_global_max"] - base_ref.loc[r["Graine"], "T_global_max"], axis=1)
    res["dC_vs_base"] = res.apply(lambda r: r["C_total"] - base_ref.loc[r["Graine"], "C_total"], axis=1)
    res["dT_%"] = 100 * res["dT_vs_base"] / res["Graine"].map(base_ref["T_global_max"])
    res["dC_%"] = 100 * res["dC_vs_base"] / res["Graine"].map(base_ref["C_total"])

    synth = (res.groupby(["Scenario", "Plan"], sort=False)
             .agg(n=("Graine", "count"),
                  Taux_faisable=("Faisable", "mean"),
                  T_moy=("T_global_max", "mean"), T_et=("T_global_max", "std"),
                  T_max=("T_global_max", "max"),
                  C_moy=("C_total", "mean"), C_et=("C_total", "std"),
                  C_max=("C_total", "max"),
                  dT_moy=("dT_vs_base", "mean"), dC_moy=("dC_vs_base", "mean"),
                  dT_pct_moy=("dT_%", "mean"), dC_pct_moy=("dC_%", "mean"))
             .reset_index())

    # Valeur de la replanification = gain de l'adaptation par rapport a l'absorption seule
    if not args.no_replan:
        piv = res[res["Plan"] != "base"].pivot_table(
            index=["Scenario", "Graine"], columns="Plan", values=["T_global_max", "C_total"])
        val = pd.DataFrame({
            "Gain_T_replanif": piv[("T_global_max", "sans_replanif")] - piv[("T_global_max", "avec_replanif")],
            "Gain_C_replanif": piv[("C_total", "sans_replanif")] - piv[("C_total", "avec_replanif")],
        }).reset_index()
    else:
        val = pd.DataFrame()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with pd.ExcelWriter(args.out, engine="openpyxl") as w:
        synth.to_excel(w, sheet_name="Synthese", index=False)
        res.to_excel(w, sheet_name="Resultats", index=False)
        if not val.empty:
            val.to_excel(w, sheet_name="Valeur_replanif", index=False)
        sc.to_excel(w, sheet_name="Scenarios", index=False)
        pd.DataFrame(logs).to_excel(w, sheet_name="Journal_perturb", index=False)
        pd.DataFrame([{"Modele": os.path.basename(args.model), "Objectif": mod._objective,
                       "Instance": os.path.basename(args.input), "Graines": str(args.seeds),
                       "Generations": mod.N_GENERATIONS, "Population": mod.POP_SIZE,
                       "Horizon": mod.HORIZON,
                       "Duree_s": round(time.time() - t_start, 1)}]).to_excel(
            w, sheet_name="Parametres", index=False)
    print(f"\nResultats : {args.out}")


if __name__ == "__main__":
    main()
