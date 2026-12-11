# -*- coding: utf-8 -*-
"""
GA + SSGS avec decodeur faisable pour la planification integree:
production usine + transport + assemblage sur site.

Cette version ne fait PAS appel a Pyomo/Gurobi.

Objectif principal:
    min T_global_max

Indicateur secondaire:
    C_total

Principe:
    L'individu GA encode seulement des priorites:
        - priorite des projets
        - priorite des activites
        - choix/priorite des modes
        - priorite des vehicules

    Le decodeur construit ensuite un planning en decalant les decisions
    jusqu'a respecter:
        - precedences de production et d'assemblage
        - capacite de production par lot
        - ressources renouvelables de production
        - ressources non renouvelables de production gerees par stock initial
          et livraisons planifiees dans le temps
        - stock initial usine et capacite stock usine (mode just-in-time)
        - compatibilite vehicule-module
        - capacite et disponibilite des vehicules
        - temps de chargement, trajet, dechargement, retour
        - ressources renouvelables et non renouvelables d'assemblage
        - disponibilite des modules avant assemblage
        - capacite et cout de stockage site
        - cout de retard

Justification scientifique:
    Genetic Algorithm + Serial Schedule Generation Scheme (GA-SSGS) est une
    approche classique pour les problemes RCPSP/MRCPSP et les problemes de
    planification de projets avec contraintes de ressources. Le GA explore
    les priorites et le decodeur SSGS construit un planning faisable.

Remarque:
    Methode heuristique. Elle ne prouve pas l'optimalite, mais elle est faite
    pour les grandes instances ou le modele exact devient trop lent.
"""

import math
import os
import random
from dataclasses import dataclass
from collections import defaultdict

import numpy as np
import pandas as pd


# ==========================================================
# PARAMETRES UTILISATEUR
# ==========================================================

INPUT_FILE = r"C:/Users/hammo/OneDrive - ETS/Bureau/alum/case study 2.xlsx"
OUTPUT_FILE = r"C:/Users/hammo/OneDrive - ETS/Bureau/alum/output min time case study.xlsx"

RANDOM_SEED = 42
HORIZON = 300

POP_SIZE = 80
N_GENERATIONS = 500
ELITE_SIZE = 12
TOURNAMENT_SIZE = 4
CROSSOVER_PROB = 0.90
MUTATION_PROB = 0.10
MUTATION_SIGMA = 0.15

# Arret si aucune amelioration pendant plusieurs generations.
MAX_STALL_GENERATIONS = 45

# Intensification locale: améliore la qualité autour des meilleures solutions.
LOCAL_SEARCH_EVERY = 10
LOCAL_SEARCH_TOP = 8
LOCAL_SEARCH_TRIALS = 12

# Petit poids sur le cout pour departager deux makespans presque identiques.
COST_TIE_BREAK_WEIGHT = 1e-6

# Pour min-time, on prepare les modules manquants le plus tot possible.
# Cela permet de chevaucher production et assemblage des predecesseurs.
PREPRODUCE_ALL_MODULES_FOR_TIME = False

# Pour min-time pur, on force le choix des modes les plus rapides.
FORCE_FASTEST_ASSEMBLY_MODES = True

BIG_PENALTY = 1_000_000_000.0
TIME_START = 1


# ==========================================================
# OUTILS
# ==========================================================

def ceil_int(x):
    return int(math.ceil(float(x)))


def period_range(start, duration, horizon):
    s = max(1, ceil_int(start))
    d = max(1, ceil_int(duration))
    return range(s, min(horizon, s + d - 1) + 1)


def safe_float(x, default=0.0):
    try:
        if pd.isna(x):
            return default
        return float(x)
    except Exception:
        return default


def read_optional_sheet(file_path, sheet_name):
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except Exception:
        return pd.DataFrame()


def get_total_batch_duration(m, O_m, precedence, operation_time):
    ops = O_m[m]
    pred = {o: [] for o in ops}
    for o1, o2 in precedence.get(m, []):
        pred[o2].append(o1)

    memo = {}

    def est(o):
        if o in memo:
            return memo[o]
        if not pred[o]:
            memo[o] = 0
            return 0
        memo[o] = max(est(p) + operation_time[m][p] for p in pred[o])
        return memo[o]

    if not ops:
        return 1
    return ceil_int(max(est(o) + operation_time[m][o] for o in ops))


def get_operation_offsets(m, O_m, precedence, operation_time):
    ops = O_m[m]
    pred = {o: [] for o in ops}
    for o1, o2 in precedence.get(m, []):
        pred[o2].append(o1)

    memo = {}

    def est(o):
        if o in memo:
            return memo[o]
        if not pred[o]:
            memo[o] = 0
            return 0
        memo[o] = max(est(p) + operation_time[m][p] for p in pred[o])
        return memo[o]

    return {o: ceil_int(est(o)) for o in ops}


# ==========================================================
# LECTURE EXCEL
# ==========================================================

def read_excel_data(file_path, horizon=150):
    if not os.path.exists(file_path):
        raise FileNotFoundError(file_path)

    xl = pd.ExcelFile(file_path)
    print(f"Sheets: {xl.sheet_names}")

    initial_stock_df = pd.read_excel(file_path, sheet_name="initial_stock")
    req_modules_df = pd.read_excel(file_path, sheet_name="req_modules")

    M = initial_stock_df["module"].unique().tolist()
    P = req_modules_df["site"].unique().tolist()
    T = list(range(1, int(horizon) + 1))

    operation_time_df = pd.read_excel(file_path, sheet_name="operation_time")
    operation_time = {}
    O_m = {}
    for m in M:
        ops = operation_time_df[operation_time_df["module"] == m]
        operation_time[m] = {
            row["operation"]: safe_float(row["time"], 1.0)
            for _, row in ops.iterrows()
        }
        O_m[m] = ops["operation"].tolist()

    precedence_df = pd.read_excel(file_path, sheet_name="precedence")
    precedence = {
        m: [
            (row["operation1"], row["operation2"])
            for _, row in precedence_df[precedence_df["module"] == m].iterrows()
        ]
        for m in M
    }

    prod_capacity_df = pd.read_excel(file_path, sheet_name="prod_capacity")
    stock_capacity_df = pd.read_excel(file_path, sheet_name="stock_capacity")
    prod_capacity = {
        row["module"]: safe_float(row["capacity"], 1.0)
        for _, row in prod_capacity_df.iterrows()
    }
    stock_capacity = {
        row["module"]: safe_float(row["capacity"], float("inf"))
        for _, row in stock_capacity_df.iterrows()
    }
    initial_stock = {
        row["module"]: safe_float(row["stock"], 0.0)
        for _, row in initial_stock_df.iterrows()
    }
    stock_cost = {
        row["module"]: safe_float(row["stock_cost"], 0.0)
        for _, row in initial_stock_df.iterrows()
    }

    renewable_resource_usage_df = pd.read_excel(file_path, sheet_name="renewable_resource_usage")
    nonrenewable_resource_usage_df = pd.read_excel(file_path, sheet_name="nonrenewable_resource_usage")
    R_renewable = renewable_resource_usage_df["resource"].dropna().unique().tolist()
    R_nonrenewable = nonrenewable_resource_usage_df["resource"].dropna().unique().tolist()

    available_renewable_df = pd.read_excel(file_path, sheet_name="available_renewable")
    available_renewable = defaultdict(dict)
    for _, row in available_renewable_df.iterrows():
        r = row["resource"]
        av = safe_float(row["availability"], 0.0)
        for t in T:
            available_renewable[r][t] = av

    available_nonrenewable_df = pd.read_excel(file_path, sheet_name="available_nonrenewable")
    initial_nonrenewable = {
        row["resource"]: safe_float(row["availability"], 0.0)
        for _, row in available_nonrenewable_df.iterrows()
    }
    nonrenewable_deliveries = {
        r: {t: 0.0 for t in T}
        for r in R_nonrenewable
    }

    def add_nonrenewable_calendar(calendar_df, reset_resource_initial=False):
        required_cols = {"resource", "period", "quantity"}
        missing_cols = required_cols - set(calendar_df.columns)
        if missing_cols:
            raise ValueError(
                "Calendar sheets for nonrenewable resources must contain "
                "columns: resource, period, quantity"
            )

        if reset_resource_initial:
            for r in calendar_df["resource"].dropna().unique().tolist():
                initial_nonrenewable[r] = 0.0

        for _, row in calendar_df.iterrows():
            r = row["resource"]
            t = int(safe_float(row["period"], 0.0))
            q = max(0.0, safe_float(row["quantity"], 0.0))
            if r not in nonrenewable_deliveries:
                nonrenewable_deliveries[r] = {tau: 0.0 for tau in T}
                if r not in R_nonrenewable:
                    R_nonrenewable.append(r)
            if t <= TIME_START:
                initial_nonrenewable[r] = initial_nonrenewable.get(r, 0.0) + q
            elif t <= horizon:
                nonrenewable_deliveries[r][t] += q

    initial_nonrenewable_df = read_optional_sheet(file_path, "initial_nonrenewable")
    if not initial_nonrenewable_df.empty:
        if {"resource", "period", "quantity"}.issubset(set(initial_nonrenewable_df.columns)):
            add_nonrenewable_calendar(initial_nonrenewable_df, reset_resource_initial=True)
        elif "initial_stock" in initial_nonrenewable_df.columns:
            for _, row in initial_nonrenewable_df.iterrows():
                initial_nonrenewable[row["resource"]] = safe_float(row["initial_stock"], 0.0)
        elif "availability" in initial_nonrenewable_df.columns:
            for _, row in initial_nonrenewable_df.iterrows():
                initial_nonrenewable[row["resource"]] = safe_float(row["availability"], 0.0)

    deliveries_df = read_optional_sheet(file_path, "nonrenewable_deliveries")
    if not deliveries_df.empty:
        add_nonrenewable_calendar(deliveries_df, reset_resource_initial=False)

    renewable_resource_usage = {
        (row["module"], row["operation"], row["resource"]): safe_float(row["usage"], 0.0)
        for _, row in renewable_resource_usage_df.iterrows()
        if pd.notna(row["usage"])
    }
    nonrenewable_resource_usage = {
        (row["module"], row["operation"], row["resource"]): safe_float(row["usage"], 0.0)
        for _, row in nonrenewable_resource_usage_df.iterrows()
        if pd.notna(row["usage"])
    }

    vehicle_availability_df = pd.read_excel(file_path, sheet_name="vehicle_availability")
    V = vehicle_availability_df["vehicle"].unique().tolist()
    cap = {
        row["vehicle"]: safe_float(row["capacity"], 1.0)
        for _, row in vehicle_availability_df.iterrows()
    }
    cost_to_site = {}
    for _, row in vehicle_availability_df.iterrows():
        v = row["vehicle"]
        cost_to_site[v] = {}
        for p in P:
            col = f"cost_to_{p}"
            cost_to_site[v][p] = safe_float(row[col], BIG_PENALTY) if col in row else BIG_PENALTY

    vehicle_module_mapping_df = pd.read_excel(file_path, sheet_name="vehicle_module_mapping")
    V_m = {
        m: vehicle_module_mapping_df[vehicle_module_mapping_df["module"] == m]["vehicle"].tolist()
        for m in M
    }

    travel_times_df = pd.read_excel(file_path, sheet_name="travel_times")
    t_trajet = {
        (row["from"], row["to"]): safe_float(row["travel_time"], 0.0)
        for _, row in travel_times_df.iterrows()
    }

    module_times_df = pd.read_excel(file_path, sheet_name="module_times")
    t_charge = {
        row["module"]: safe_float(row["loading_time"], 0.0)
        for _, row in module_times_df.iterrows()
    }
    t_decharge = {
        row["module"]: safe_float(row["unloading_time"], 0.0)
        for _, row in module_times_df.iterrows()
    }

    assembly_params_df = pd.read_excel(file_path, sheet_name="assembly_params")
    A = {
        p: assembly_params_df[assembly_params_df["site"] == p]["activity"].unique().tolist()
        for p in P
    }
    MODES = {}
    for _, row in assembly_params_df.drop_duplicates(["activity", "site"]).iterrows():
        a, p = row["activity"], row["site"]
        MODES[(a, p)] = assembly_params_df[
            (assembly_params_df["activity"] == a) & (assembly_params_df["site"] == p)
        ]["mode"].unique().tolist()

    t_act_mode = {
        (row["activity"], row["site"], row["mode"]): safe_float(row["time"], 1.0)
        for _, row in assembly_params_df.iterrows()
    }
    assembly_cost = {
        (row["activity"], row["site"], row["mode"]): safe_float(row["cost"], 0.0)
        for _, row in assembly_params_df.iterrows()
    }

    rra_by_project_df = pd.read_excel(file_path, sheet_name="rra_by_project")
    rnra_df = pd.read_excel(file_path, sheet_name="rnra")
    RRA = rra_by_project_df["resource"].dropna().unique().tolist()
    RNRA = rnra_df["resource"].dropna().unique().tolist()
    rra_by_project = {
        (row["site"], row["resource"]): safe_float(row["availability"], 0.0)
        for _, row in rra_by_project_df.iterrows()
    }
    rnra = {
        (row["site"], row["resource"]): safe_float(row["availability"], 0.0)
        for _, row in rnra_df.iterrows()
    }

    rr_usage_mode_df = pd.read_excel(file_path, sheet_name="rr_usage_mode")
    rnr_usage_mode_df = pd.read_excel(file_path, sheet_name="rnr_usage_mode")
    rr_usage_mode = {
        (row["activity"], row["site"], row["mode"], row["resource"]): safe_float(row["usage"], 0.0)
        for _, row in rr_usage_mode_df.iterrows()
        if pd.notna(row["usage"])
    }
    rnr_usage_mode = {
        (row["activity"], row["site"], row["mode"], row["resource"]): safe_float(row["usage"], 0.0)
        for _, row in rnr_usage_mode_df.iterrows()
        if pd.notna(row["usage"])
    }

    precedence_assembly_df = pd.read_excel(file_path, sheet_name="precedence_assembly")
    precedence_act = {
        (row["activity1"], row["activity2"], row["site"]): 1
        for _, row in precedence_assembly_df.iterrows()
    }

    site_params_df = pd.read_excel(file_path, sheet_name="site_parameters")
    deadline = {
        row["site"]: safe_float(row["deadline"], horizon)
        for _, row in site_params_df.iterrows()
    }
    delay_cost = {
        row["site"]: safe_float(row["delay_cost"], 0.0)
        for _, row in site_params_df.iterrows()
    }

    site_module_stock_cost_df = pd.read_excel(file_path, sheet_name="site_module_stock_cost")
    site_stock_cost = {
        (row["site"], row["module"]): safe_float(row["stock_cost"], 0.0)
        for _, row in site_module_stock_cost_df.iterrows()
    }

    site_module_stock_capacity_df = pd.read_excel(file_path, sheet_name="site_module_stock_capacity")
    site_stock_capacity = {
        (row["site"], row["module"]): safe_float(row["stock_capacity"], float("inf"))
        for _, row in site_module_stock_capacity_df.iterrows()
    }

    req_modules = {
        (row["activity"], row["site"], row["module"]): safe_float(row["quantity"], 0.0)
        for _, row in req_modules_df.iterrows()
    }

    batch_duration = {
        m: get_total_batch_duration(m, O_m, precedence, operation_time)
        for m in M
    }
    operation_offsets = {
        m: get_operation_offsets(m, O_m, precedence, operation_time)
        for m in M
    }

    return {
        "T": T,
        "H": max(T),
        "M": M,
        "P": P,
        "V": V,
        "A": A,
        "MODES": MODES,
        "O_m": O_m,
        "operation_time": operation_time,
        "precedence": precedence,
        "batch_duration": batch_duration,
        "operation_offsets": operation_offsets,
        "prod_capacity": prod_capacity,
        "stock_capacity": stock_capacity,
        "initial_stock": initial_stock,
        "stock_cost": stock_cost,
        "R_renewable": R_renewable,
        "R_nonrenewable": R_nonrenewable,
        "available_renewable": available_renewable,
        "initial_nonrenewable": initial_nonrenewable,
        "nonrenewable_deliveries": nonrenewable_deliveries,
        "renewable_resource_usage": renewable_resource_usage,
        "nonrenewable_resource_usage": nonrenewable_resource_usage,
        "cap": cap,
        "cost_to_site": cost_to_site,
        "V_m": V_m,
        "t_trajet": t_trajet,
        "t_charge": t_charge,
        "t_decharge": t_decharge,
        "t_act_mode": t_act_mode,
        "assembly_cost": assembly_cost,
        "RRA": RRA,
        "RNRA": RNRA,
        "rra_by_project": rra_by_project,
        "rnra": rnra,
        "rr_usage_mode": rr_usage_mode,
        "rnr_usage_mode": rnr_usage_mode,
        "precedence_act": precedence_act,
        "req_modules": req_modules,
        "deadline": deadline,
        "delay_cost": delay_cost,
        "site_stock_cost": site_stock_cost,
        "site_stock_capacity": site_stock_capacity,
    }


# ==========================================================
# REPRESENTATION NSGA-II
# ==========================================================

@dataclass
class Individual:
    genes: np.ndarray
    f_time: float = None
    f_cost: float = None
    penalty: float = 0.0
    rank: int = None
    crowding: float = 0.0
    schedule: dict = None


class ProblemIndex:
    def __init__(self, data):
        self.data = data
        self.project_keys = list(data["P"])
        self.activity_keys = [(p, a) for p in data["P"] for a in data["A"][p]]
        self.mode_keys = [(p, a) for p in data["P"] for a in data["A"][p]]
        self.vehicle_keys = list(data["V"])
        self.delivery_keys = [(p, m) for p in data["P"] for m in data["M"]]

        i = 0
        self.project_slice = slice(i, i + len(self.project_keys))
        i += len(self.project_keys)
        self.activity_slice = slice(i, i + len(self.activity_keys))
        i += len(self.activity_keys)
        self.mode_slice = slice(i, i + len(self.mode_keys))
        i += len(self.mode_keys)
        self.vehicle_slice = slice(i, i + len(self.vehicle_keys))
        i += len(self.vehicle_keys)
        self.delivery_slice = slice(i, i + len(self.delivery_keys))
        i += len(self.delivery_keys)
        self.n_genes = i


def random_individual(index):
    return Individual(np.random.random(index.n_genes))


def seeded_individual(index, mode_policy="cost", project_policy="deadline", activity_policy="demand", delivery_level=None):
    """Construit un individu initial guide, puis legerement bruité."""
    data = index.data
    genes = np.random.random(index.n_genes) * 0.05

    if project_policy == "deadline":
        ordered = sorted(index.project_keys, key=lambda p: data["deadline"].get(p, data["H"]))
    elif project_policy == "demand":
        ordered = sorted(
            index.project_keys,
            key=lambda p: -sum(
                data["req_modules"].get((a, p, m), 0.0)
                for a in data["A"][p]
                for m in data["M"]
            ),
        )
    elif project_policy == "reverse_deadline":
        ordered = sorted(index.project_keys, key=lambda p: data["deadline"].get(p, data["H"]), reverse=True)
    elif project_policy == "input":
        ordered = list(index.project_keys)
    else:
        ordered = list(index.project_keys)
        random.shuffle(ordered)
    rank = {p: i / max(1, len(ordered)) for i, p in enumerate(ordered)}
    for i, p in enumerate(index.project_keys):
        genes[index.project_slice.start + i] = min(0.999, rank[p] + random.random() * 0.02)

    activity_scores = {}
    for p, a in index.activity_keys:
        demand = sum(data["req_modules"].get((a, p, m), 0.0) for m in data["M"])
        modes = data["MODES"][(a, p)]
        min_cost = min(data["assembly_cost"][(a, p, mode)] for mode in modes)
        min_time = min(data["t_act_mode"][(a, p, mode)] for mode in modes)
        if activity_policy == "low_cost":
            score = min_cost
        elif activity_policy == "short_time":
            score = min_time
        elif activity_policy == "late_demand":
            score = -demand
        else:
            score = -demand
        activity_scores[(p, a)] = score

    ordered_activities = sorted(index.activity_keys, key=lambda pa: activity_scores[pa])
    act_rank = {pa: i / max(1, len(ordered_activities)) for i, pa in enumerate(ordered_activities)}
    for i, pa in enumerate(index.activity_keys):
        genes[index.activity_slice.start + i] = min(0.999, act_rank[pa] + random.random() * 0.02)

    for i, (p, a) in enumerate(index.mode_keys):
        modes = data["MODES"][(a, p)]
        if mode_policy == "time":
            best_pos = min(
                range(len(modes)),
                key=lambda k: data["t_act_mode"][(a, p, modes[k])],
            )
        elif mode_policy == "balanced":
            best_pos = min(
                range(len(modes)),
                key=lambda k: (
                    data["assembly_cost"][(a, p, modes[k])]
                    + 100.0 * data["t_act_mode"][(a, p, modes[k])]
                ),
            )
        else:
            best_pos = min(
                range(len(modes)),
                key=lambda k: data["assembly_cost"][(a, p, modes[k])],
            )
        genes[index.mode_slice.start + i] = min(0.999, (best_pos + 0.10) / len(modes))

    for i, v in enumerate(index.vehicle_keys):
        avg_cost = np.mean([data["cost_to_site"].get(v, {}).get(p, BIG_PENALTY) for p in data["P"]])
        avg_cap = max(1.0, data["cap"].get(v, 1.0))
        genes[index.vehicle_slice.start + i] = avg_cost / avg_cap
    lo = genes[index.vehicle_slice].min()
    hi = genes[index.vehicle_slice].max()
    if hi > lo:
        genes[index.vehicle_slice] = (genes[index.vehicle_slice] - lo) / (hi - lo + 1e-9)
    genes[index.vehicle_slice] = np.clip(genes[index.vehicle_slice] + np.random.random(len(index.vehicle_keys)) * 0.03, 0.0, 0.999)

    # Gene de consolidation des livraisons:
    # proche de 0 = livraison juste-a-temps, proche de 1 = groupage plus fort.
    for i, _ in enumerate(index.delivery_keys):
        if delivery_level == "strong":
            genes[index.delivery_slice.start + i] = random.uniform(0.85, 0.999)
        elif delivery_level == "jit":
            genes[index.delivery_slice.start + i] = random.uniform(0.00, 0.20)
        elif delivery_level == "medium":
            genes[index.delivery_slice.start + i] = random.uniform(0.35, 0.70)
        elif mode_policy == "cost":
            genes[index.delivery_slice.start + i] = random.uniform(0.55, 0.98)
        elif mode_policy == "time":
            genes[index.delivery_slice.start + i] = random.uniform(0.05, 0.45)
        else:
            genes[index.delivery_slice.start + i] = random.uniform(0.30, 0.75)

    return Individual(np.clip(genes, 0.0, 0.999999))


# ==========================================================
# DECODEUR FAISABLE
# ==========================================================

class FeasibleDecoder:
    def __init__(self, data, index):
        self.data = data
        self.index = index
        self.H = data["H"]

    def decode(self, ind):
        data = self.data
        index = self.index
        H = self.H
        genes = ind.genes

        project_gene = genes[index.project_slice]
        activity_gene = genes[index.activity_slice]
        mode_gene = genes[index.mode_slice]
        vehicle_gene = genes[index.vehicle_slice]
        delivery_gene = genes[index.delivery_slice]

        project_rank = {
            p: project_gene[i]
            for i, p in enumerate(index.project_keys)
        }
        activity_rank = {
            key: activity_gene[i]
            for i, key in enumerate(index.activity_keys)
        }
        vehicle_rank = {
            v: vehicle_gene[i]
            for i, v in enumerate(index.vehicle_keys)
        }
        delivery_policy = {
            key: delivery_gene[i]
            for i, key in enumerate(index.delivery_keys)
        }

        mode_choice = {}
        for i, (p, a) in enumerate(index.mode_keys):
            modes = data["MODES"][(a, p)]
            if FORCE_FASTEST_ASSEMBLY_MODES:
                mode_choice[(p, a)] = min(
                    modes,
                    key=lambda mode: data["t_act_mode"][(a, p, mode)],
                )
            else:
                pos = min(int(mode_gene[i] * len(modes)), len(modes) - 1)
                mode_choice[(p, a)] = modes[pos]

        assembly_preds = {(p, a): [] for p in data["P"] for a in data["A"][p]}
        assembly_succs = {(p, a): [] for p in data["P"] for a in data["A"][p]}
        for (a1, a2, p), flag in data["precedence_act"].items():
            if flag:
                assembly_preds[(p, a2)].append((p, a1))
                assembly_succs[(p, a1)].append((p, a2))

        critical_tail = {}

        def calc_critical_tail(p, a):
            if (p, a) in critical_tail:
                return critical_tail[(p, a)]
            mode = min(data["MODES"][(a, p)], key=lambda mm: data["t_act_mode"][(a, p, mm)])
            dur = data["t_act_mode"][(a, p, mode)]
            succs = assembly_succs.get((p, a), [])
            if not succs:
                critical_tail[(p, a)] = dur
            else:
                critical_tail[(p, a)] = dur + max(calc_critical_tail(sp, sa) for sp, sa in succs)
            return critical_tail[(p, a)]

        for pp in data["P"]:
            for aa in data["A"][pp]:
                calc_critical_tail(pp, aa)

        prod_renew_used = {
            r: {t: 0.0 for t in data["T"]}
            for r in data["R_renewable"]
        }
        prod_nonrenew_consumption = {
            r: {t: 0.0 for t in data["T"]}
            for r in data["R_nonrenewable"]
        }
        assembly_renew_used = {
            (p, r): {t: 0.0 for t in data["T"]}
            for p in data["P"]
            for r in data["RRA"]
        }
        assembly_nonrenew_left = {
            (p, r): float(data["rnra"].get((p, r), 0.0))
            for p in data["P"]
            for r in data["RNRA"]
        }
        assembly_nonrenew_consumption = {
            (p, r): {t: 0.0 for t in data["T"]}
            for p in data["P"]
            for r in data["RNRA"]
        }

        factory_stock = {
            m: float(data["initial_stock"].get(m, 0.0))
            for m in data["M"]
        }
        factory_stock_last = {m: TIME_START for m in data["M"]}
        module_prod_next = {m: TIME_START for m in data["M"]}
        preproduced_qty = defaultdict(float)
        preproduced_ready = defaultdict(lambda: TIME_START)
        vehicle_next = {v: TIME_START for v in data["V"]}
        site_inventory_qty = defaultdict(float)
        site_inventory_arrival = defaultdict(lambda: TIME_START)

        production_rows = []
        transport_rows = []
        assembly_rows = []
        violations = []

        costs = defaultdict(float)
        penalty = 0.0

        def add_violation(kind, detail, amount=1.0):
            nonlocal penalty
            violations.append({"Type": kind, "Detail": detail, "Amount": amount})
            penalty += BIG_PENALTY * max(1.0, float(amount))

        def production_nonrenewable_needs(m, start, qty):
            needs = defaultdict(float)
            for o in data["O_m"][m]:
                t_use = ceil_int(start + data["operation_offsets"][m].get(o, 0))
                if t_use < TIME_START or t_use > H:
                    continue
                for r in data["R_nonrenewable"]:
                    use = data["nonrenewable_resource_usage"].get((m, o, r), 0.0)
                    if use > 0:
                        needs[(r, t_use)] += use * qty
            return needs

        def production_nonrenewable_feasible(m, start, qty):
            needs = production_nonrenewable_needs(m, start, qty)
            needs_by_resource = defaultdict(lambda: defaultdict(float))
            for (r, t), q in needs.items():
                needs_by_resource[r][t] += q

            for r, resource_needs in needs_by_resource.items():
                stock = float(data["initial_nonrenewable"].get(r, 0.0))
                for t in data["T"]:
                    stock += data["nonrenewable_deliveries"].get(r, {}).get(t, 0.0)
                    stock -= prod_nonrenew_consumption.get(r, {}).get(t, 0.0)
                    stock -= resource_needs.get(t, 0.0)
                    if stock < -1e-9:
                        return False
            return True

        def production_nonrenewable_balance_ok():
            for r in data["R_nonrenewable"]:
                stock = float(data["initial_nonrenewable"].get(r, 0.0))
                for t in data["T"]:
                    stock += data["nonrenewable_deliveries"].get(r, {}).get(t, 0.0)
                    stock -= prod_nonrenew_consumption.get(r, {}).get(t, 0.0)
                    if stock < -1e-9:
                        add_violation(
                            "Production nonrenewable stock",
                            f"{r}, period {t}: StockEnd={stock}",
                            abs(stock),
                        )
                        return False
            return True

        def reserve_production_nonrenewable(m, start, qty):
            for (r, t), q in production_nonrenewable_needs(m, start, qty).items():
                prod_nonrenew_consumption[r][t] += q

        def production_batch_feasible(m, start):
            for o in data["O_m"][m]:
                offset = data["operation_offsets"][m].get(o, 0)
                dur = data["operation_time"][m].get(o, 1.0)
                for r in data["R_renewable"]:
                    use = data["renewable_resource_usage"].get((m, o, r), 0.0)
                    if use <= 0:
                        continue
                    for t in period_range(start + offset, dur, H):
                        if prod_renew_used[r][t] + use > data["available_renewable"][r][t] + 1e-9:
                            return False
            return True

        def reserve_production_batch(m, start, qty):
            for o in data["O_m"][m]:
                offset = data["operation_offsets"][m].get(o, 0)
                dur = data["operation_time"][m].get(o, 1.0)
                for r in data["R_renewable"]:
                    use = data["renewable_resource_usage"].get((m, o, r), 0.0)
                    if use <= 0:
                        continue
                    for t in period_range(start + offset, dur, H):
                        prod_renew_used[r][t] += use
            reserve_production_nonrenewable(m, start, qty)

            finish = start + data["batch_duration"].get(m, 1)
            production_rows.append({
                "Module": m,
                "Start": start,
                "Finish": finish,
                "Qty": qty,
            })
            return finish

        def schedule_production(m, qty, not_before):
            if qty <= 1e-9:
                return not_before

            cap_m = max(1.0, float(data["prod_capacity"].get(m, qty)))
            remaining = qty
            # Min-time: les lots d'un meme module peuvent etre lances en chevauchement
            # si les ressources de production le permettent.
            ready = max(TIME_START, ceil_int(not_before))

            while remaining > 1e-9:
                q = min(remaining, cap_m)

                t = ready
                while (
                    t <= H
                    and (
                        not production_batch_feasible(m, t)
                        or not production_nonrenewable_feasible(m, t, q)
                    )
                ):
                    t += 1
                if t > H:
                    add_violation(
                        "Production horizon/resource",
                        f"{m} cannot be produced within horizon with available resources",
                        q,
                    )
                    return H + BIG_PENALTY

                finish = reserve_production_batch(m, t, q)
                ready = t + 1
                remaining -= q

            module_prod_next[m] = max(module_prod_next[m], finish)
            return module_prod_next[m]

        def choose_vehicle(m, p, earliest, qty):
            compatible = [v for v in data["V_m"].get(m, []) if v in data["V"]]
            if not compatible:
                return None
            return min(
                compatible,
                key=lambda v: (
                    max(vehicle_next[v], earliest),
                    data["t_trajet"].get(("factory", p), data["t_trajet"].get(("usine", p), 0.0)),
                    math.ceil(qty / max(1.0, float(data["cap"].get(v, 1.0))))
                    * data["cost_to_site"].get(v, {}).get(p, BIG_PENALTY),
                    vehicle_rank.get(v, 0.5),
                ),
            )

        def consume_factory_stock(m, qty, time_used):
            available = min(factory_stock[m], qty)
            if available <= 1e-9:
                return 0.0
            hold = max(0.0, time_used - factory_stock_last[m])
            costs["FactoryStockCost"] += hold * factory_stock[m] * data["stock_cost"].get(m, 0.0)
            factory_stock[m] -= available
            factory_stock_last[m] = time_used
            return available

        def remaining_demand_for_site_module(p, m):
            return sum(
                data["req_modules"].get((a, p, m), 0.0)
                for pp, a in unscheduled
                if pp == p
            )

        def preproduce_all_modules_for_time():
            for m in data["M"]:
                total_demand = sum(
                    data["req_modules"].get((a, p, m), 0.0)
                    for p in data["P"]
                    for a in data["A"][p]
                )
                missing = max(0.0, total_demand - factory_stock[m])
                if missing <= 1e-9:
                    continue
                ready = schedule_production(m, missing, TIME_START)
                preproduced_qty[m] += missing
                preproduced_ready[m] = max(preproduced_ready[m], ready)

        def produce_and_transport(m, p, need_qty, earliest_need):
            if need_qty <= 1e-9:
                return [(0.0, earliest_need)]

            inv_key = (p, m)
            if site_inventory_qty[inv_key] >= need_qty - 1e-9:
                site_inventory_qty[inv_key] -= need_qty
                return [(need_qty, site_inventory_arrival[inv_key])]

            used_from_site = site_inventory_qty[inv_key]
            used_from_site_arrival = site_inventory_arrival[inv_key]
            need_after_stock = need_qty - site_inventory_qty[inv_key]
            site_inventory_qty[inv_key] = 0.0

            cap_site = data["site_stock_capacity"].get((p, m), float("inf"))
            remaining_total = max(need_after_stock, remaining_demand_for_site_module(p, m))
            pol = delivery_policy.get((p, m), 0.5)
            if pol < 0.33:
                qty = need_after_stock
            elif pol < 0.66:
                qty = min(remaining_total, max(need_after_stock, cap_site * 0.50))
            else:
                qty = min(remaining_total, cap_site)

            qty = max(need_after_stock, qty)

            if qty > cap_site + 1e-9:
                add_violation("Site stock capacity", f"{p}, {m}: delivery {qty} exceeds capacity", qty - cap_site)
                qty = need_after_stock

            from_initial = consume_factory_stock(m, qty, earliest_need)
            missing = max(0.0, qty - from_initial)
            prod_ready = earliest_need
            from_preproduced = min(preproduced_qty[m], missing)
            if from_preproduced > 1e-9:
                preproduced_qty[m] -= from_preproduced
                missing -= from_preproduced
                prod_ready = max(prod_ready, preproduced_ready[m])
            if missing > 1e-9:
                prod_ready = schedule_production(m, missing, TIME_START)

            remaining = qty
            last_arrival = TIME_START
            trip_id = 0
            while remaining > 1e-9:
                v = choose_vehicle(m, p, prod_ready, remaining)
                if v is None:
                    add_violation("Vehicle compatibility", f"No vehicle for module {m}", remaining)
                    return [(need_qty, H + BIG_PENALTY)]

                cap_v = max(1.0, float(data["cap"].get(v, 1.0)))
                trip_qty = min(remaining, cap_v)
                trip_id += 1

                load_time = data["t_charge"].get(m, 0.0) * trip_qty
                unload_time = data["t_decharge"].get(m, 0.0) * trip_qty
                out_time = data["t_trajet"].get(("factory", p), data["t_trajet"].get(("usine", p), 0.0))
                back_time = data["t_trajet"].get((p, "factory"), data["t_trajet"].get((p, "usine"), out_time))

                # Min-time: depart des que possible, meme si cela augmente le stock site.
                depart = max(vehicle_next[v], prod_ready, TIME_START)
                arrive = depart + load_time + out_time + unload_time
                vehicle_next[v] = arrive + back_time
                last_arrival = max(last_arrival, arrive)

                trip_cost = data["cost_to_site"].get(v, {}).get(p, BIG_PENALTY)
                costs["TransportCost"] += trip_cost
                transport_rows.append({
                    "Site": p,
                    "Module": m,
                    "Vehicle": v,
                    "Trip": trip_id,
                    "Qty": trip_qty,
                    "Depart": depart,
                    "Arrive": arrive,
                    "ReturnAvailable": vehicle_next[v],
                    "TransportCost": trip_cost,
                })
                remaining -= trip_qty

            extra_qty = max(0.0, qty - need_after_stock)
            if extra_qty > 1e-9:
                site_inventory_qty[inv_key] += extra_qty
                site_inventory_arrival[inv_key] = last_arrival

            lots = []
            if used_from_site > 1e-9:
                lots.append((used_from_site, used_from_site_arrival))
            lots.append((need_after_stock, last_arrival))
            return lots

        def assembly_resources_feasible(p, a, mode, start):
            dur = data["t_act_mode"][(a, p, mode)]
            for r in data["RRA"]:
                use = data["rr_usage_mode"].get((a, p, mode, r), 0.0)
                if use <= 0:
                    continue
                avail = data["rra_by_project"].get((p, r), 0.0)
                for t in period_range(start, dur, H):
                    if assembly_renew_used[(p, r)][t] + use > avail + 1e-9:
                        return False
            return True

        def reserve_assembly_resources(p, a, mode, start):
            dur = data["t_act_mode"][(a, p, mode)]
            for r in data["RRA"]:
                use = data["rr_usage_mode"].get((a, p, mode, r), 0.0)
                if use <= 0:
                    continue
                for t in period_range(start, dur, H):
                    assembly_renew_used[(p, r)][t] += use
            for r in data["RNRA"]:
                use = data["rnr_usage_mode"].get((a, p, mode, r), 0.0)
                if use <= 0:
                    continue
                assembly_nonrenew_left[(p, r)] -= use
                if TIME_START <= ceil_int(start) <= H:
                    assembly_nonrenew_consumption[(p, r)][ceil_int(start)] += use

        def schedule_assembly_activity(p, a, pred_ready):
            mode = mode_choice[(p, a)]

            for r in data["RNRA"]:
                use = data["rnr_usage_mode"].get((a, p, mode, r), 0.0)
                if assembly_nonrenew_left[(p, r)] + 1e-9 < use:
                    add_violation("Assembly nonrenewable", f"{p}, {a}, resource {r}", use)
                    return H + BIG_PENALTY

            module_arrivals = {}
            module_ready = pred_ready
            for m in data["M"]:
                qty = float(data["req_modules"].get((a, p, m), 0.0))
                if qty <= 1e-9:
                    continue
                lots = produce_and_transport(m, p, qty, pred_ready)
                module_arrivals[m] = lots
                module_ready = max(module_ready, max(arrival for _, arrival in lots))

            start = ceil_int(module_ready)
            while start <= H and not assembly_resources_feasible(p, a, mode, start):
                start += 1
            if start > H:
                add_violation("Assembly horizon", f"{p}, {a} cannot start within horizon", 1.0)
                start = H + BIG_PENALTY

            for m, lots in module_arrivals.items():
                for qty, arrival in lots:
                    if qty <= 1e-9 or arrival >= start:
                        continue
                    costs["SiteStockCost"] += (
                        (start - arrival)
                        * qty
                        * data["site_stock_cost"].get((p, m), 0.0)
                    )

            reserve_assembly_resources(p, a, mode, start)
            finish = start + data["t_act_mode"][(a, p, mode)]
            ass_cost = data["assembly_cost"][(a, p, mode)]
            costs["AssemblyCost"] += ass_cost

            assembly_rows.append({
                "Site": p,
                "Activity": a,
                "Mode": mode,
                "Start": start,
                "Finish": finish,
                "Duration": data["t_act_mode"][(a, p, mode)],
                "AssemblyCost": ass_cost,
            })
            return finish

        if PREPRODUCE_ALL_MODULES_FOR_TIME:
            preproduce_all_modules_for_time()

        unscheduled = {(p, a) for p in data["P"] for a in data["A"][p]}
        done = set()
        finish_time = {}

        while unscheduled:
            eligible = []
            for p, a in unscheduled:
                preds = assembly_preds.get((p, a), [])
                if all((pp, aa) in done for pp, aa in preds):
                    eligible.append((p, a))

            if not eligible:
                add_violation("Assembly precedence cycle", "No eligible activity", len(unscheduled))
                break

            def time_priority(pa):
                pp, aa = pa
                pred_ready_pa = TIME_START
                for pred_p, pred_a in assembly_preds.get((pp, aa), []):
                    pred_ready_pa = max(pred_ready_pa, finish_time.get((pred_p, pred_a), TIME_START))
                mode_pa = mode_choice[(pp, aa)]
                duration_pa = data["t_act_mode"][(aa, pp, mode_pa)]
                demand_pa = sum(data["req_modules"].get((aa, pp, m), 0.0) for m in data["M"])
                return (
                    pred_ready_pa,
                    -critical_tail.get((pp, aa), duration_pa),
                    -demand_pa,
                    duration_pa,
                    activity_rank.get(pa, 0.5),
                    project_rank.get(pp, 0.5),
                )

            p, a = min(eligible, key=time_priority)

            pred_ready = TIME_START
            for pp, aa in assembly_preds.get((p, a), []):
                pred_ready = max(pred_ready, finish_time.get((pp, aa), TIME_START))

            finish = schedule_assembly_activity(p, a, pred_ready)
            finish_time[(p, a)] = finish
            done.add((p, a))
            unscheduled.remove((p, a))

        def recompute_stock_costs_from_schedule():
            """Recalcule les couts de stockage avec les dates reelles du planning.

            Usine: cout entre disponibilite du module (stock initial ou fin de production)
            et depart du transport.

            Site: cout entre arrivee du module sur site et debut de l'activite qui le
            consomme.
            """
            factory_cost = 0.0
            site_cost = 0.0

            for m in data["M"]:
                supplies = []
                init_qty = float(data["initial_stock"].get(m, 0.0))
                if init_qty > 1e-9:
                    supplies.append([TIME_START, init_qty])
                for row in production_rows:
                    if row["Module"] == m and row["Qty"] > 1e-9:
                        supplies.append([float(row["Finish"]), float(row["Qty"])])
                supplies.sort(key=lambda x: x[0])

                departures = []
                for row in transport_rows:
                    if row["Module"] == m and row["Qty"] > 1e-9:
                        departures.append([float(row["Depart"]), float(row["Qty"])])
                departures.sort(key=lambda x: x[0])

                supply_idx = 0
                for depart, demand_qty in departures:
                    remaining = demand_qty
                    while remaining > 1e-9 and supply_idx < len(supplies):
                        ready_time, supply_qty = supplies[supply_idx]
                        used = min(remaining, supply_qty)
                        factory_cost += (
                            max(0.0, depart - ready_time)
                            * used
                            * data["stock_cost"].get(m, 0.0)
                        )
                        supplies[supply_idx][1] -= used
                        remaining -= used
                        if supplies[supply_idx][1] <= 1e-9:
                            supply_idx += 1
                    if remaining > 1e-9:
                        add_violation("Factory stock balance", f"{m}: missing {remaining}", remaining)

            for p in data["P"]:
                for m in data["M"]:
                    arrivals = []
                    for row in transport_rows:
                        if row["Site"] == p and row["Module"] == m and row["Qty"] > 1e-9:
                            arrivals.append([float(row["Arrive"]), float(row["Qty"])])
                    arrivals.sort(key=lambda x: x[0])

                    consumptions = []
                    for row in assembly_rows:
                        a = row["Activity"]
                        qty = float(data["req_modules"].get((a, p, m), 0.0))
                        if row["Site"] == p and qty > 1e-9:
                            consumptions.append([float(row["Start"]), qty, a])
                    consumptions.sort(key=lambda x: x[0])

                    arrival_idx = 0
                    for start, demand_qty, activity in consumptions:
                        remaining = demand_qty
                        while remaining > 1e-9 and arrival_idx < len(arrivals):
                            arrive_time, arrival_qty = arrivals[arrival_idx]
                            used = min(remaining, arrival_qty)
                            if arrive_time > start + 1e-9:
                                add_violation(
                                    "Site module availability",
                                    f"{p}, {activity}, {m}: arrive {arrive_time} > start {start}",
                                    used,
                                )
                            site_cost += (
                                max(0.0, start - arrive_time)
                                * used
                                * data["site_stock_cost"].get((p, m), 0.0)
                            )
                            arrivals[arrival_idx][1] -= used
                            remaining -= used
                            if arrivals[arrival_idx][1] <= 1e-9:
                                arrival_idx += 1
                        if remaining > 1e-9:
                            add_violation(
                                "Site stock balance",
                                f"{p}, {activity}, {m}: missing {remaining}",
                                remaining,
                            )

            return factory_cost, site_cost

        site_completion = {}
        for p in data["P"]:
            vals = [finish_time[(p, a)] for a in data["A"][p] if (p, a) in finish_time]
            site_completion[p] = max(vals) if vals else H + BIG_PENALTY

        makespan = max(site_completion.values()) if site_completion else H + BIG_PENALTY
        costs["DelayCost"] = sum(
            max(0.0, site_completion[p] - data["deadline"].get(p, H))
            * data["delay_cost"].get(p, 0.0)
            for p in data["P"]
        )

        costs["FactoryStockCost"], costs["SiteStockCost"] = recompute_stock_costs_from_schedule()
        production_nonrenewable_balance_ok()

        raw_cost = (
            costs["FactoryStockCost"]
            + costs["TransportCost"]
            + costs["SiteStockCost"]
            + costs["AssemblyCost"]
            + costs["DelayCost"]
        )

        if makespan > H:
            add_violation("Global horizon", f"Makespan {makespan} > H {H}", makespan - H)

        ind.f_time = makespan + penalty
        ind.f_cost = raw_cost + penalty
        ind.penalty = penalty
        ind.schedule = {
            "raw_time": makespan,
            "raw_cost": raw_cost,
            "site_completion": site_completion,
            "costs": dict(costs),
            "assembly": assembly_rows,
            "transport": transport_rows,
            "production": production_rows,
            "prod_renew_used": prod_renew_used,
            "prod_nonrenew_consumption": prod_nonrenew_consumption,
            "assembly_renew_used": assembly_renew_used,
            "assembly_nonrenew_consumption": assembly_nonrenew_consumption,
            "violations": violations,
        }
        return ind


# ==========================================================
# NSGA-II
# ==========================================================

def dominates(a, b):
    return (
        a.f_time <= b.f_time
        and a.f_cost <= b.f_cost
        and (a.f_time < b.f_time or a.f_cost < b.f_cost)
    )


def fast_non_dominated_sort(pop):
    fronts = []
    dominated_by_i = {i: [] for i in range(len(pop))}
    domination_count = {i: 0 for i in range(len(pop))}
    first = []

    for i, p in enumerate(pop):
        for j, q in enumerate(pop):
            if i == j:
                continue
            if dominates(p, q):
                dominated_by_i[i].append(j)
            elif dominates(q, p):
                domination_count[i] += 1
        if domination_count[i] == 0:
            p.rank = 0
            first.append(i)

    fronts.append(first)
    k = 0
    while k < len(fronts) and fronts[k]:
        nxt = []
        for i in fronts[k]:
            for j in dominated_by_i[i]:
                domination_count[j] -= 1
                if domination_count[j] == 0:
                    pop[j].rank = k + 1
                    nxt.append(j)
        if nxt:
            fronts.append(nxt)
        k += 1
    return fronts


def assign_crowding(pop, front):
    if not front:
        return
    for i in front:
        pop[i].crowding = 0.0
    if len(front) <= 2:
        for i in front:
            pop[i].crowding = float("inf")
        return

    for attr in ("f_time", "f_cost"):
        ordered = sorted(front, key=lambda i: getattr(pop[i], attr))
        pop[ordered[0]].crowding = float("inf")
        pop[ordered[-1]].crowding = float("inf")
        min_v = getattr(pop[ordered[0]], attr)
        max_v = getattr(pop[ordered[-1]], attr)
        if abs(max_v - min_v) <= 1e-12:
            continue
        for left, mid, right in zip(ordered[:-2], ordered[1:-1], ordered[2:]):
            pop[mid].crowding += (
                getattr(pop[right], attr) - getattr(pop[left], attr)
            ) / (max_v - min_v)


def tournament(pop):
    a, b = random.sample(pop, 2)
    if a.rank < b.rank:
        return a
    if b.rank < a.rank:
        return b
    return a if a.crowding >= b.crowding else b


def crossover(p1, p2):
    if random.random() > CROSSOVER_PROB:
        return p1.genes.copy(), p2.genes.copy()
    alpha = np.random.random(p1.genes.shape)
    c1 = alpha * p1.genes + (1.0 - alpha) * p2.genes
    c2 = alpha * p2.genes + (1.0 - alpha) * p1.genes
    return c1, c2


def mutate(genes):
    out = genes.copy()
    mask = np.random.random(out.shape) < MUTATION_PROB
    out[mask] += np.random.normal(0.0, MUTATION_SIGMA, out.shape)[mask]
    return np.clip(out, 0.0, 0.999999)


def mutate_local(genes, sigma=0.04, prob=0.18):
    out = genes.copy()
    mask = np.random.random(out.shape) < prob
    out[mask] += np.random.normal(0.0, sigma, out.shape)[mask]
    return np.clip(out, 0.0, 0.999999)


def path_relink_genes(g1, g2):
    """Melange dirige entre une bonne solution et une autre solution elite."""
    alpha = np.random.uniform(0.65, 0.90, size=g1.shape)
    child = alpha * g1 + (1.0 - alpha) * g2
    return np.clip(child, 0.0, 0.999999)


def select_next_population(combined, pop_size):
    fronts = fast_non_dominated_sort(combined)
    for f in fronts:
        assign_crowding(combined, f)

    new_pop = []
    for f in fronts:
        if len(new_pop) + len(f) <= pop_size:
            new_pop.extend(combined[i] for i in f)
        else:
            ordered = sorted(f, key=lambda i: combined[i].crowding, reverse=True)
            new_pop.extend(combined[i] for i in ordered[:pop_size - len(new_pop)])
            break
    return new_pop


def run_nsga2(data):
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    index = ProblemIndex(data)
    decoder = FeasibleDecoder(data, index)

    pop = []
    for i in range(POP_SIZE):
        ind = decoder.decode(random_individual(index))
        pop.append(ind)
        if (i + 1) % 10 == 0 or i == 0:
            print(f"Initial evaluation {i + 1}/{POP_SIZE}")

    fronts = fast_non_dominated_sort(pop)
    for f in fronts:
        assign_crowding(pop, f)

    for gen in range(1, N_GENERATIONS + 1):
        offspring = []
        while len(offspring) < POP_SIZE:
            p1 = tournament(pop)
            p2 = tournament(pop)
            g1, g2 = crossover(p1, p2)
            offspring.append(decoder.decode(Individual(mutate(g1))))
            if len(offspring) < POP_SIZE:
                offspring.append(decoder.decode(Individual(mutate(g2))))

        pop = select_next_population(pop + offspring, POP_SIZE)

        if gen == 1 or gen % 10 == 0:
            nd = [x for x in pop if x.rank == 0]
            feasible = [x for x in nd if x.penalty <= 1e-6]
            pool = feasible if feasible else nd
            best_time = min(x.schedule["raw_time"] for x in pool)
            best_cost = min(x.schedule["raw_cost"] for x in pool)
            print(
                f"Generation {gen:4d}/{N_GENERATIONS} | Pareto {len(nd):3d} "
                f"| feasible {len(feasible):3d} | best T {best_time:.2f} | best C {best_cost:.2f}"
            )

    fronts = fast_non_dominated_sort(pop)
    pareto = [pop[i] for i in fronts[0]]
    pareto = sorted(pareto, key=lambda x: (x.schedule["raw_time"], x.schedule["raw_cost"]))
    return pareto


# ==========================================================
# GA RAPIDE MONO-OBJECTIF MIN-COST
# ==========================================================

def fitness_min_time(ind):
    return ind.f_time + COST_TIE_BREAK_WEIGHT * ind.schedule["raw_cost"]


def tournament_min_time(pop):
    cand = random.sample(pop, min(TOURNAMENT_SIZE, len(pop)))
    return min(cand, key=fitness_min_time)


def unique_archive(candidates, max_size=30):
    seen = set()
    out = []
    for ind in sorted(candidates, key=fitness_min_time):
        key = (
            round(ind.schedule["raw_cost"], 4),
            round(ind.schedule["raw_time"], 4),
            round(ind.penalty, 4),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(ind)
        if len(out) >= max_size:
            break
    return out


def run_ga_min_time(data):
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    index = ProblemIndex(data)
    decoder = FeasibleDecoder(data, index)

    initial = [
        seeded_individual(index, "time", "deadline", "short_time", "strong"),
        seeded_individual(index, "time", "demand", "short_time", "strong"),
        seeded_individual(index, "time", "input", "short_time", "medium"),
        seeded_individual(index, "time", "reverse_deadline", "short_time", "medium"),
        seeded_individual(index, "balanced", "deadline", "short_time", "medium"),
        seeded_individual(index, "balanced", "demand", "demand", "medium"),
        seeded_individual(index, "cost", "deadline", "demand", "jit"),
        seeded_individual(index, "cost", "demand", "demand", "medium"),
    ]
    while len(initial) < POP_SIZE:
        initial.append(random_individual(index))

    pop = []
    for i, ind in enumerate(initial[:POP_SIZE], start=1):
        pop.append(decoder.decode(ind))
        if i == 1 or i % 10 == 0:
            print(f"Initial evaluation {i}/{POP_SIZE}")

    pop = sorted(pop, key=fitness_min_time)
    archive = unique_archive(pop)
    best = archive[0]
    best_fit = fitness_min_time(best)
    stall = 0

    print(
        f"Initial best | T={best.schedule['raw_time']:.2f} "
        f"| C={best.schedule['raw_cost']:.2f} | penalty={best.penalty:.1f}"
    )

    for gen in range(1, N_GENERATIONS + 1):
        pop = sorted(pop, key=fitness_min_time)
        new_pop = pop[:ELITE_SIZE]

        while len(new_pop) < POP_SIZE:
            p1 = tournament_min_time(pop)
            p2 = tournament_min_time(pop)
            if random.random() < 0.20:
                g1 = path_relink_genes(p1.genes, p2.genes)
                g2 = path_relink_genes(p2.genes, p1.genes)
            else:
                g1, g2 = crossover(p1, p2)
            new_pop.append(decoder.decode(Individual(mutate(g1))))
            if len(new_pop) < POP_SIZE:
                new_pop.append(decoder.decode(Individual(mutate(g2))))

        pop = sorted(new_pop, key=fitness_min_time)

        if gen % LOCAL_SEARCH_EVERY == 0:
            improved = []
            for base in pop[:LOCAL_SEARCH_TOP]:
                best_local = base
                for _ in range(LOCAL_SEARCH_TRIALS):
                    cand = decoder.decode(Individual(mutate_local(best_local.genes)))
                    if fitness_min_time(cand) < fitness_min_time(best_local):
                        best_local = cand
                improved.append(best_local)
            pop = sorted(pop + improved, key=fitness_min_time)[:POP_SIZE]

        archive = unique_archive(archive + pop)

        current = archive[0]
        current_fit = fitness_min_time(current)
        if current_fit + 1e-6 < best_fit:
            best = current
            best_fit = current_fit
            stall = 0
        else:
            stall += 1

        if gen == 1 or gen % 5 == 0 or stall == 0:
            feasible_count = sum(1 for x in pop if x.penalty <= 1e-6)
            print(
                f"Generation {gen:4d}/{N_GENERATIONS} | "
                f"best T={best.schedule['raw_time']:.2f} | "
                f"C={best.schedule['raw_cost']:.2f} | "
                f"penalty={best.penalty:.1f} | feasible pop={feasible_count}/{POP_SIZE}"
            )

        if stall >= MAX_STALL_GENERATIONS:
            print(f"Early stop: no improvement for {MAX_STALL_GENERATIONS} generations.")
            break

    return archive


# ==========================================================
# EXPORT
# ==========================================================

def build_resource_usage_tables(ind, data, sol_id):
    s = ind.schedule
    prod_rr = []
    prod_rnr = []
    ass_rr = []
    ass_rnr = []

    for r in data["R_renewable"]:
        for t in data["T"]:
            usage = s["prod_renew_used"].get(r, {}).get(t, 0.0)
            if usage > 1e-9:
                prod_rr.append({
                    "Solution": sol_id,
                    "Period": t,
                    "Resource": r,
                    "Usage": usage,
                    "Availability": data["available_renewable"].get(r, {}).get(t, 0.0),
                })

    for r in data["R_nonrenewable"]:
        stock = float(data["initial_nonrenewable"].get(r, 0.0))
        for t in data["T"]:
            delivery = data["nonrenewable_deliveries"].get(r, {}).get(t, 0.0)
            consumption = s["prod_nonrenew_consumption"].get(r, {}).get(t, 0.0)
            stock = stock + delivery - consumption
            if delivery > 1e-9 or consumption > 1e-9:
                prod_rnr.append({
                    "Solution": sol_id,
                    "Period": t,
                    "Resource": r,
                    "InitialStock": data["initial_nonrenewable"].get(r, 0.0),
                    "Delivery": delivery,
                    "Consumption": consumption,
                    "StockEnd": stock,
                })

    for p in data["P"]:
        for r in data["RRA"]:
            for t in data["T"]:
                usage = s["assembly_renew_used"].get((p, r), {}).get(t, 0.0)
                if usage > 1e-9:
                    ass_rr.append({
                        "Solution": sol_id,
                        "Site": p,
                        "Period": t,
                        "Resource": r,
                        "Usage": usage,
                        "Availability": data["rra_by_project"].get((p, r), 0.0),
                    })

        for r in data["RNRA"]:
            stock = float(data["rnra"].get((p, r), 0.0))
            for t in data["T"]:
                consumption = s["assembly_nonrenew_consumption"].get((p, r), {}).get(t, 0.0)
                stock -= consumption
                if consumption > 1e-9:
                    ass_rnr.append({
                        "Solution": sol_id,
                        "Site": p,
                        "Period": t,
                        "Resource": r,
                        "InitialStock": data["rnra"].get((p, r), 0.0),
                        "Consumption": consumption,
                        "StockEnd": stock,
                    })

    return prod_rr, prod_rnr, ass_rr, ass_rnr


def build_schedule_table(ind, data, sol_id):
    s = ind.schedule
    relevant_periods = set()
    for row in s["production"]:
        relevant_periods.update(range(ceil_int(row["Start"]), ceil_int(row["Finish"]) + 1))
    for row in s["transport"]:
        relevant_periods.update(range(ceil_int(row["Depart"]), ceil_int(row["Arrive"]) + 1))
    for row in s["assembly"]:
        relevant_periods.update(range(ceil_int(row["Start"]), ceil_int(row["Finish"]) + 1))

    if not relevant_periods:
        relevant_periods = set(range(1, min(data["H"], 20) + 1))
    first_period = max(1, min(relevant_periods))
    last_period = min(data["H"], max(relevant_periods))
    periods = list(range(first_period, last_period + 1))

    rows = []

    def empty_row(location, module, event):
        row = {"Solution": sol_id, "Location": location, "Module": module, "Events": event}
        for t in periods:
            row[f"Period_{t}"] = "-"
        return row

    for m in data["M"]:
        starts = defaultdict(float)
        finishes = defaultdict(float)
        departures = defaultdict(float)
        for row in s["production"]:
            if row["Module"] == m:
                starts[ceil_int(row["Start"])] += row["Qty"]
                finishes[ceil_int(row["Finish"])] += row["Qty"]
        for row in s["transport"]:
            if row["Module"] == m:
                departures[ceil_int(row["Depart"])] += row["Qty"]

        stock = float(data["initial_stock"].get(m, 0.0))
        stock_by_period = {}
        for t in periods:
            stock += finishes[t] - departures[t]
            stock_by_period[t] = stock

        for event in ["Stock initial", "Lots demarres", "Production finie", "Livraisons sortie", "Stock final"]:
            row = empty_row("FACTORY", str(m), event)
            for t in periods:
                val = 0.0
                if event == "Stock initial":
                    val = data["initial_stock"].get(m, 0.0) if t == first_period else stock_by_period.get(t - 1, 0.0)
                elif event == "Lots demarres":
                    val = starts[t]
                elif event == "Production finie":
                    val = finishes[t]
                elif event == "Livraisons sortie":
                    val = departures[t]
                elif event == "Stock final":
                    val = stock_by_period[t]
                if abs(val) > 1e-9:
                    row[f"Period_{t}"] = int(round(val))
            rows.append(row)

    total_demand = {
        (p, m): sum(data["req_modules"].get((a, p, m), 0.0) for a in data["A"][p])
        for p in data["P"]
        for m in data["M"]
    }

    for p in data["P"]:
        for m in data["M"]:
            delivered = defaultdict(float)
            used = defaultdict(float)
            for row in s["transport"]:
                if row["Site"] == p and row["Module"] == m:
                    delivered[ceil_int(row["Arrive"])] += row["Qty"]
            for row in s["assembly"]:
                if row["Site"] != p:
                    continue
                a = row["Activity"]
                qty = data["req_modules"].get((a, p, m), 0.0)
                if qty > 1e-9:
                    used[ceil_int(row["Start"])] += qty

            stock = 0.0
            stock_by_period = {}
            for t in periods:
                stock += delivered[t] - used[t]
                stock_by_period[t] = stock

            for event in ["Demande du site", "Modules livres", "Modules utilises", "Inventaire final"]:
                row = empty_row(str(p), str(m), event)
                for t in periods:
                    val = 0.0
                    if event == "Demande du site":
                        val = total_demand.get((p, m), 0.0)
                    elif event == "Modules livres":
                        val = delivered[t]
                    elif event == "Modules utilises":
                        val = used[t]
                    elif event == "Inventaire final":
                        val = stock_by_period[t]
                    if abs(val) > 1e-9:
                        row[f"Period_{t}"] = int(round(val))
                rows.append(row)

    return rows


def export_results(solutions, output_file, data=None):
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    summary = []
    all_assembly = []
    all_transport = []
    all_production = []
    all_violations = []
    all_prod_rr = []
    all_prod_rnr = []
    all_ass_rr = []
    all_ass_rnr = []
    all_schedule_table = []

    for sol_id, ind in enumerate(solutions, start=1):
        s = ind.schedule
        c = s["costs"]
        row = {
            "Solution": sol_id,
            "Feasible": ind.penalty <= 1e-6,
            "T_global_max": s["raw_time"],
            "C_total": s["raw_cost"],
            "Penalty": ind.penalty,
            "FactoryStockCost": c.get("FactoryStockCost", 0.0),
            "TransportCost": c.get("TransportCost", 0.0),
            "SiteStockCost": c.get("SiteStockCost", 0.0),
            "AssemblyCost": c.get("AssemblyCost", 0.0),
            "DelayCost": c.get("DelayCost", 0.0),
        }
        for p, val in s["site_completion"].items():
            row[f"Completion_{p}"] = val
        summary.append(row)

        for r in s["assembly"]:
            all_assembly.append({"Solution": sol_id, **r})
        for r in s["transport"]:
            all_transport.append({"Solution": sol_id, **r})
        for r in s["production"]:
            all_production.append({"Solution": sol_id, **r})
        for r in s["violations"]:
            all_violations.append({"Solution": sol_id, **r})
        if data is not None:
            prod_rr, prod_rnr, ass_rr, ass_rnr = build_resource_usage_tables(ind, data, sol_id)
            all_prod_rr.extend(prod_rr)
            all_prod_rnr.extend(prod_rnr)
            all_ass_rr.extend(ass_rr)
            all_ass_rnr.extend(ass_rnr)
            all_schedule_table.extend(build_schedule_table(ind, data, sol_id))

    summary_df = pd.DataFrame(summary)
    feasible_df = summary_df[summary_df["Feasible"] == True].copy()

    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Solutions_Summary", index=False)
        if not feasible_df.empty:
            feasible_df.sort_values("C_total").head(1).to_excel(writer, sheet_name="Best_Min_Cost", index=False)
            feasible_df.sort_values("T_global_max").head(1).to_excel(writer, sheet_name="Best_Min_Time", index=False)
        pd.DataFrame(all_assembly).to_excel(writer, sheet_name="Assembly", index=False)
        pd.DataFrame(all_transport).to_excel(writer, sheet_name="Transport", index=False)
        pd.DataFrame(all_production).to_excel(writer, sheet_name="Production", index=False)
        pd.DataFrame(all_prod_rr).to_excel(writer, sheet_name="Prod_Renewable_Usage", index=False)
        pd.DataFrame(all_prod_rnr).to_excel(writer, sheet_name="Prod_Nonrenew_Stock", index=False)
        pd.DataFrame(all_ass_rr).to_excel(writer, sheet_name="Assembly_Renewable_Usage", index=False)
        pd.DataFrame(all_ass_rnr).to_excel(writer, sheet_name="Assembly_Nonrenew_Usage", index=False)
        pd.DataFrame(all_schedule_table).to_excel(writer, sheet_name="Schedule_Table", index=False)
        pd.DataFrame(all_violations).to_excel(writer, sheet_name="Violations", index=False)

    print(f"Results saved: {output_file}")


def main():
    data = read_excel_data(INPUT_FILE, HORIZON)
    solutions = run_ga_min_time(data)
    export_results(solutions, OUTPUT_FILE, data)

    feasible = [x for x in solutions if x.penalty <= 1e-6]
    if feasible:
        best_cost = min(feasible, key=lambda x: x.schedule["raw_cost"])
        best_time = min(feasible, key=lambda x: x.schedule["raw_time"])
        print("\nBest feasible min-time:")
        print(f"  T_global_max = {best_time.schedule['raw_time']:.2f}")
        print(f"  C_total = {best_time.schedule['raw_cost']:.2f}")
        print("\nBest feasible min-cost found during search:")
        print(f"  C_total = {best_cost.schedule['raw_cost']:.2f}")
        print(f"  T_global_max = {best_cost.schedule['raw_time']:.2f}")
    else:
        print("\nNo fully feasible solution found. See Violations sheet.")


if __name__ == "__main__":
    main()
