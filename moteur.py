# -*- coding: utf-8 -*-
"""
Moteur d'exécution de l'outil d'aide à la décision (modèle GA-SSGS de Yassine).

Lancé par l'interface (app.py) dans un processus séparé, pour qu'un long calcul
continue même si on ferme ou recharge le navigateur. Peut aussi s'utiliser seul :

    python moteur.py resultats/<dossier_execution>

Le dossier d'exécution contient config.json (écrit par l'interface) ; le moteur
y écrit au fur et à mesure :
    etat.json        avancement (étape courante, génération, % global)
    journal.txt      messages du modèle
    resultats.xlsx   synthèse, résultats détaillés, valeur de la replanification
    plans.pkl        ordonnancements détaillés (Gantt) de chaque plan calculé

Le code de Yassine n'est pas modifié : il est importé, et les perturbations sont
appliquées au dictionnaire produit par sa fonction read_excel_data (voir
run_scenarios.py).
"""
import copy
import json
import os
import pickle
import random
import sys
import time
import traceback

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import run_scenarios as rs  # noqa: E402

CHAMPS_PLAN = ["production", "transport", "assembly", "site_completion",
               "raw_time", "raw_cost", "costs", "violations",
               "prod_renew_used", "prod_nonrenew_consumption", "assembly_renew_used"]


def _plain(x):
    """defaultdict / numpy -> types simples (pickle lisible sans le module du modèle)."""
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(_plain(v) for v in x)
    if isinstance(x, np.generic):
        return x.item()
    return x


def optimiser(mod, data, graine):
    """Comme run_scenarios.optimise, mais renvoie aussi l'archive (T, C, pénalité) du GA."""
    mod.RANDOM_SEED = graine
    archive = mod._runner(data)
    best = min(archive, key=mod._fitness)
    return best, [(float(a.schedule["raw_time"]), float(a.schedule["raw_cost"]), float(a.penalty))
                  for a in archive]


def _ecart_prod(a, b, t):
    """Nombre de lots de production commencés avant t qui diffèrent entre deux plans (module, début)."""
    lots = lambda ind: sorted((str(r["Module"]), round(float(r["Start"]), 3)) for r in ind.schedule["production"]
                              if float(r["Start"]) < t)
    la, lb = lots(a), lots(b)
    return len(set(la) ^ set(lb))


def optimiser_a_t(mod, data, graine, genes_ref, realise, t):
    """Replanification en cours de projet : la perturbation n'est connue qu'à la période t.

    Le code de Y. Hamouda n'est pas modifié : on enveloppe, pour la durée de cette optimisation,
    la méthode FeasibleDecoder.decode du module chargé en mémoire.
      - activités de montage commencées avant t dans le plan réalisé (plan existant décodé sur les
        données perturbées) : gènes de priorité et de mode figés aux valeurs du plan existant, et
        toute différence de date de début est pénalisée (on ne refait pas le passé) ;
      - activités non commencées : gènes libres, mais un début avant t est pénalisé (causalité).
    HYPOTHÈSE : la production et le transport déjà engagés avant t ne sont pas figés explicitement ;
    ils suivent les activités figées (le décodeur produit et livre juste à temps pour le montage).
    L'écart de la production avant t entre plan réalisé et plan replanifié est mesuré dans les résultats.
    """
    index = mod.ProblemIndex(data)
    ref = np.array(genes_ref, dtype=float)
    engages = {(str(r["Site"]), str(r["Activity"])): float(r["Start"]) for r in realise.schedule["assembly"]
               if float(r["Start"]) < t}
    pos = [index.activity_slice.start + i for i, (p_, a_) in enumerate(index.activity_keys)
           if (str(p_), str(a_)) in engages]
    pos += [index.mode_slice.start + i for i, (p_, a_) in enumerate(index.mode_keys) if (str(p_), str(a_)) in engages]
    pos = np.array(pos, dtype=int)
    origine = mod.FeasibleDecoder.decode

    def decode(self, ind):
        g = np.array(ind.genes, dtype=float)
        if len(pos):
            g[pos] = ref[pos]
        ind.genes = g
        out = origine(self, ind)
        ecart = 0.0
        for r in ind.schedule["assembly"]:
            k = (str(r["Site"]), str(r["Activity"]))
            if k in engages:
                ecart += abs(float(r["Start"]) - engages[k])
            elif float(r["Start"]) < t:
                ecart += t - float(r["Start"])
        if ecart > 1e-9:
            pen = mod.BIG_PENALTY * max(1.0, ecart)
            ind.schedule["violations"].append({"Type": "Replanification a t", "Detail": f"ecart au realise {ecart:g}",
                                               "Amount": ecart})
            ind.penalty += pen
            ind.f_time += pen
            ind.f_cost += pen
        return out

    # population initiale : une partie des individus aléatoires part du plan existant (gènes libres bruités),
    # pour que le GA explore autour du plan réalisé plutôt que de repartir de zéro
    alea = mod.random_individual

    def random_individual(index_):
        if index_.n_genes == len(ref) and np.random.random() < 0.5:
            return mod.Individual(np.clip(ref + np.random.normal(0.0, 0.08, len(ref)), 0.0, 1.0))
        return alea(index_)

    mod.FeasibleDecoder.decode = decode
    mod.random_individual = random_individual
    try:
        best, arch = optimiser(mod, data, graine)
    finally:
        mod.FeasibleDecoder.decode = origine
        mod.random_individual = alea
    return best, arch, len(engages)


class Execution:
    def __init__(self, dossier):
        self.dossier = dossier
        with open(os.path.join(dossier, "config.json"), encoding="utf-8") as f:
            self.cfg = json.load(f)
        self.journal = open(os.path.join(dossier, "journal.txt"), "a", encoding="utf-8")
        self.etat = {"statut": "en_cours", "debut": time.time(), "etape": "", "etape_no": 0,
                     "nb_etapes": 1, "generation": 0, "nb_generations": 0, "pid": os.getpid()}

    # --- suivi -----------------------------------------------------------
    def log(self, *args, **_):
        msg = " ".join(str(a) for a in args)
        self.journal.write(msg + "\n")
        self.journal.flush()
        if msg.startswith("Generation"):
            try:
                self.etat["generation"] = int(msg.split()[1].split("/")[0])
            except (IndexError, ValueError):
                pass
            self.ecrire_etat()

    def ecrire_etat(self):
        e = dict(self.etat)
        n, k = max(1, e["nb_etapes"]), e["etape_no"]
        frac_gen = e["generation"] / e["nb_generations"] if e["nb_generations"] else 0
        e["avancement"] = min(1.0, (max(0, k - 1) + frac_gen) / n) if e["statut"] == "en_cours" else 1.0
        e["duree_s"] = round(time.time() - e["debut"], 1)
        tmp = os.path.join(self.dossier, "etat.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(e, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(self.dossier, "etat.json"))

    def etape(self, texte):
        self.etat["etape_no"] += 1
        self.etat["etape"] = texte
        self.etat["generation"] = 0
        self.log(f"\n>>> [{self.etat['etape_no']}/{self.etat['nb_etapes']}] {texte}")
        self.ecrire_etat()

    # --- calcul ------------------------------------------------------------
    def lancer(self):
        c = self.cfg
        mod = rs.load_model(c["modele"])
        mod.print = self.log  # les print() du modèle vont dans le journal
        mod.HORIZON = int(c["horizon"])
        mod.N_GENERATIONS = int(c["generations"])
        mod.POP_SIZE = int(c["population"])
        mod.ELITE_SIZE = int(c["elite"]) if c.get("elite") else max(2, min(mod.ELITE_SIZE, mod.POP_SIZE // 6))
        if hasattr(mod, "MAX_STALL_GENERATIONS") and c.get("arret_stagnation"):
            mod.MAX_STALL_GENERATIONS = int(c["arret_stagnation"])
        if hasattr(mod, "FORCE_FASTEST_ASSEMBLY_MODES"):
            mod.FORCE_FASTEST_ASSEMBLY_MODES = not c.get("modes_libres", True)
        if hasattr(mod, "TIME_EPSILON") and c.get("epsilon") is not None:
            mod.TIME_EPSILON = float(c["epsilon"])
        if hasattr(mod, "COST_EPSILON") and c.get("epsilon") is not None:
            mod.COST_EPSILON = float(c["epsilon"])
        self.etat["nb_generations"] = mod.N_GENERATIONS
        self.objectif = mod._objective

        sc = pd.DataFrame(c.get("scenarios", []))
        noms = list(dict.fromkeys(sc["scenario"])) if not sc.empty else []
        replan = c.get("replanification", True)
        graines = [int(g) for g in c["graines"]]
        # plan de base repris d'une exécution précédente (même modèle, même instance) : pas de réoptimisation
        genes_base = {}
        if c.get("plan_base"):
            with open(os.path.join(os.path.dirname(self.dossier), c["plan_base"], "plans.pkl"), "rb") as fb:
                anciens = pickle.load(fb)
            genes_base = {k[1]: v["genes"] for k, v in anciens.items() if k[0] == "BASE" and v.get("genes") is not None}
            if not genes_base:
                raise ValueError(f"Aucun plan de base réutilisable dans {c['plan_base']}")
        self.etat["nb_etapes"] = len(graines) * ((0 if genes_base else 1) + (len(noms) if replan else 0)) or 1

        self.log(f"Modèle : {os.path.basename(c['modele'])} ({mod._objective})")
        self.log(f"Instance : {os.path.basename(c['instance'])} | horizon {mod.HORIZON} | "
                 f"pop {mod.POP_SIZE} | générations {mod.N_GENERATIONS} | graines {graines}")
        base_data = mod.read_excel_data(c["instance"], mod.HORIZON)
        if c.get("experience_p1"):
            return self.lancer_p1(mod, base_data, sc, noms, graines)

        lignes, journal_p, plans = [], [], {}
        for g in graines:
            d0 = copy.deepcopy(base_data)
            if genes_base:
                gb = genes_base.get(g, next(iter(genes_base.values())))
                base, arch = rs.decode_genes(mod, d0, gb), None
                self.log(f"Graine {g} : plan de base repris de {c['plan_base']} "
                         f"T={base.schedule['raw_time']:.1f} C={base.schedule['raw_cost']:.0f}")
            else:
                self.etape(f"Graine {g} : plan de base ({mod._objective})")
                base, arch = optimiser(mod, d0, g)
            lignes.append({"Scenario": "BASE", "Graine": g, "Plan": "base", **rs.kpis(base)})
            plans[("BASE", g, "base")] = self.extraire(base, d0, arch)
            plans[("BASE", g, "base")]["genes"] = [float(x) for x in base.genes]

            for nom in noms:
                data = copy.deepcopy(base_data)
                rng = random.Random(f"{nom}-{g}")
                for _, r in sc[sc["scenario"] == nom].iterrows():
                    for ligne in rs.apply_perturbation(data, r.to_dict(), rng):
                        journal_p.append({"Scenario": nom, "Graine": g, "Detail": ligne})
                sans = rs.decode_genes(mod, data, base.genes)
                lignes.append({"Scenario": nom, "Graine": g, "Plan": "sans_replanif", **rs.kpis(sans)})
                plans[(nom, g, "sans_replanif")] = self.extraire(sans, data)
                self.log(f"{nom} : plan existant décodé (absorption) T={sans.schedule['raw_time']:.1f}")
                if replan:
                    t_r = int(c.get("t_replanif") or 0)
                    self.etape(f"Graine {g} : {nom} : réoptimisation" + (f" à t = {t_r}" if t_r > 1 else ""))
                    if t_r > 1:
                        avec, arch, n_fig = optimiser_a_t(mod, data, g, base.genes, sans, t_r)
                        self.log(f"{nom} : replanification à t = {t_r} ({n_fig} activités déjà commencées figées)")
                    else:
                        avec, arch = optimiser(mod, data, g)
                    avec = min([avec, sans], key=mod._fitness)
                    lignes.append({"Scenario": nom, "Graine": g, "Plan": "avec_replanif", **rs.kpis(avec),
                                   **({"t_replanif": t_r, "Ecart_production_avant_t": _ecart_prod(sans, avec, t_r)}
                                      if t_r > 1 else {})})
                    plans[(nom, g, "avec_replanif")] = self.extraire(avec, data, arch)

        self.ecrire_sorties(pd.DataFrame(lignes), sc, pd.DataFrame(journal_p), plans, mod)

    # --- expérience P1 (planification intégrée vs découplée) ----------------
    def lancer_p1(self, mod, base_data, sc, noms, graines):
        """Compare le plan intégré, le projet par projet et le hiérarchique (voir integration_p1.py).

        Feuilles standard (Resultats, plans.pkl) : le plan intégré seul, pour que les autres pages
        fonctionnent comme d'habitude (avec_replanif = délai de détection le plus court).
        Feuilles P1_* et plans_p1.pkl : toutes les façons de planifier.
        """
        import integration_p1 as P1
        c = self.cfg
        x = c["experience_p1"]
        types = [p for p in P1.PLANS_P1 if p in x.get("plans", P1.PLANS_P1)]
        if "integre" not in types:
            types = ["integre"] + types
        types = [p for p in types if p in P1.PLANS_P1]
        if "hierarchique" in types and not P1.supporte_hierarchique(mod):
            raise ValueError("Le plan hiérarchique demande un modèle min-durée (option "
                             "PREPRODUCE_ALL_MODULES_FOR_TIME) : choisissez « Minimiser la durée ».")
        deltas = sorted({int(d) for d in x.get("deltas", [0, 10, 30])})
        mecanisme = bool(x.get("mecanisme", True)) and "hierarchique" in types
        k_jat = int(x.get("k_jat", 5))
        n_sites = len(base_data["P"])
        n_opt_type = {"integre": 1, "projet": n_sites, "hierarchique": 1, "sequentiel": 1}
        self.etat["nb_etapes"] = len(graines) * (sum(n_opt_type[t] for t in types) + len(noms) * len(deltas))
        self.log(f"Expérience P1 : {', '.join(types)} | délais de détection {deltas} | scénarios {len(noms)}")

        lignes_std, lignes, journal_p, plans_std, plans_p1 = [], [], [], {}, {}

        def ligne(tp, nom, g, plan, ind, data, attendu=None, **extra):
            if tp == "projet" and tp in isoles:
                extra = {**extra, **isoles[tp]}
            ext = self.extraire(ind, data)
            r = {"Planification": tp, "Scenario": nom, "Graine": g, "Plan": plan, **extra, **rs.kpis(ind)}
            if r["Faisable"]:
                r.update(P1.tous_indicateurs(ext, data, tp, attendu, k_jat))
                ext["courbes"] = P1.courbes_cumulees(ext, data)
            ext["attendu"] = attendu or {}
            lignes.append(r)
            # plans_p1.pkl reste léger : la page P1 n'utilise que les courbes cumulées et les fins de site
            plans_p1[(tp, nom, g, plan + (f"_d{extra['Delai_detection']}" if "Delai_detection" in extra else ""))] = {
                k: ext.get(k) for k in ("courbes", "attendu", "site_completion", "raw_time", "raw_cost", "penalty")}
            return ext

        for g in graines:
            genes, attendus, isoles = {}, {}, {}
            d0 = copy.deepcopy(base_data)
            for tp in types:
                if tp == "integre":
                    self.etape(f"Graine {g} : plan intégré multi-projets")
                    best, arch = optimiser(mod, d0, g)
                    genes[tp] = np.array(best.genes, dtype=float)
                    lignes_std.append({"Scenario": "BASE", "Graine": g, "Plan": "base", **rs.kpis(best)})
                    plans_std[("BASE", g, "base")] = self.extraire(best, d0, arch)
                    plans_std[("BASE", g, "base")]["genes"] = [float(v) for v in best.genes]
                elif tp == "projet":
                    def opt_site(m_, d_, g_):
                        self.etape(f"Graine {g} : projet par projet, {d_['P'][0]} planifié seul")
                        return optimiser(m_, d_, g_)
                    genes[tp], attendus[tp], couts_loc = P1.plan_projet_par_projet(mod, d0, g, opt_site, self.log)
                    isoles[tp] = P1.agregats_isoles(attendus[tp], couts_loc)
                elif tp == "sequentiel":
                    self.etape(f"Graine {g} : plan séquentiel par phases (production, puis transport, puis montage)")
                    with P1.barrieres_phases(mod, d0):
                        best, _ = optimiser(mod, d0, g)
                    genes[tp] = np.array(best.genes, dtype=float)
                else:
                    self.etape(f"Graine {g} : plan hiérarchique (usine → transport → montage)")
                    with P1.regles_hierarchiques(mod, d0):
                        best, _ = optimiser(mod, d0, g)
                    genes[tp] = np.array(best.genes, dtype=float)
                ind = P1.decoder(mod, d0, genes[tp], tp)
                self.log(f"{P1.NOMS_PLANS[tp]} : T={ind.schedule['raw_time']:.1f} C={ind.schedule['raw_cost']:.0f}"
                         f" pénalité={ind.penalty:g}")
                ligne(tp, "BASE", g, "base", ind, d0, attendus.get(tp))
            if mecanisme:
                ind = P1.decoder(mod, d0, genes["hierarchique"], "hierarchique_jat")
                ligne("hierarchique_jat", "BASE", g, "base", ind, d0)

            for nom in noms:
                data = copy.deepcopy(base_data)
                rng = random.Random(f"{nom}-{g}")
                lignes_sc = [r.to_dict() for _, r in sc[sc["scenario"] == nom].iterrows()]
                for r in lignes_sc:
                    for l_ in rs.apply_perturbation(data, r, rng):
                        journal_p.append({"Scenario": nom, "Graine": g, "Detail": l_})
                sans = {}
                for tp in types + (["hierarchique_jat"] if mecanisme else []):
                    src = genes["hierarchique"] if tp == "hierarchique_jat" else genes[tp]
                    sans[tp] = P1.decoder(mod, data, src, tp)
                    ligne(tp, nom, g, "sans_replanif", sans[tp], data, attendus.get(tp))
                lignes_std.append({"Scenario": nom, "Graine": g, "Plan": "sans_replanif", **rs.kpis(sans["integre"])})
                plans_std[(nom, g, "sans_replanif")] = self.extraire(sans["integre"], data)
                t0 = P1.debut_perturbation(lignes_sc)
                for k, dl in enumerate(deltas):
                    t_r = t0 + dl
                    self.etape(f"Graine {g} : {nom} : plan intégré replanifié à t = {t_r} (détection après {dl} pér.)")
                    if t_r > 1:
                        avec, arch, _ = optimiser_a_t(mod, data, g, genes["integre"], sans["integre"], t_r)
                    else:
                        avec, arch = optimiser(mod, data, g)
                    avec = min([avec, sans["integre"]], key=mod._fitness)
                    ligne("integre", nom, g, "avec_replanif", avec, data, Delai_detection=dl, t_replanif=t_r)
                    if k == 0:
                        lignes_std.append({"Scenario": nom, "Graine": g, "Plan": "avec_replanif", **rs.kpis(avec),
                                           **({"t_replanif": t_r} if t_r > 1 else {})})
                        plans_std[(nom, g, "avec_replanif")] = self.extraire(avec, data, arch)

        self.cfg["replanification"] = bool(noms)
        self.cfg["t_replanif"] = None
        self.ecrire_sorties(pd.DataFrame(lignes_std), sc, pd.DataFrame(journal_p), plans_std, mod)
        res = pd.DataFrame(lignes)
        with pd.ExcelWriter(os.path.join(self.dossier, "resultats.xlsx"), engine="openpyxl", mode="a") as w:
            res.to_excel(w, sheet_name="P1_Resultats", index=False)
            pd.DataFrame([{"Plans": ", ".join(types),
                           "Sequentiel_par_phases": "barrières du modèle exact de Y. Hamouda : aucune livraison avant la "
                                                    "fin de toute la production, aucun montage d'un site avant la fin du "
                                                    "transport vers ce site ; GA sous ces barrières (plan re-daté)", "Delais_detection": str(deltas), "k_JAT": k_jat,
                           "Test_mecanisme": mecanisme,
                           "Budget": "même population et générations pour chaque décideur "
                                     "(intégré ; chaque site en projet par projet ; montage en hiérarchique)",
                           "Priorite_projets_projet_par_projet": "échéance la plus proche",
                           "Livraisons_hierarchique": "lots maximaux (capacité de stockage du site)"}]).to_excel(
                w, sheet_name="P1_Parametres", index=False)
        with open(os.path.join(self.dossier, "plans_p1.pkl"), "wb") as f:
            pickle.dump(plans_p1, f)

    def extraire(self, ind, data=None, archive=None):
        s = ind.schedule
        d = {k: _plain(s.get(k)) for k in CHAMPS_PLAN}
        d["penalty"] = float(ind.penalty)
        d["objectif"] = self.objectif
        if archive is not None:
            d["archive"] = archive
        if data is not None:  # capacités (éventuellement perturbées) utilisées pour ce plan
            d["cap_renouv"] = _plain(data.get("available_renewable", {}))
            d["cap_montage"] = _plain(data.get("rra_by_project", {}))
            d["appro_initial"] = _plain(data.get("initial_nonrenewable", {}))
            d["appro_livraisons"] = _plain(data.get("nonrenewable_deliveries", {}))
        return d

    def ecrire_sorties(self, res, sc, journal_p, plans, mod):
        ref = res[res["Plan"] == "base"].set_index("Graine")[["T_global_max", "C_total"]]
        res["dT_vs_base"] = res["T_global_max"] - res["Graine"].map(ref["T_global_max"])
        res["dC_vs_base"] = res["C_total"] - res["Graine"].map(ref["C_total"])
        res["dT_%"] = 100 * res["dT_vs_base"] / res["Graine"].map(ref["T_global_max"])
        res["dC_%"] = 100 * res["dC_vs_base"] / res["Graine"].map(ref["C_total"])
        synth = (res.groupby(["Scenario", "Plan"], sort=False)
                 .agg(n=("Graine", "count"), Taux_faisable=("Faisable", "mean"),
                      T_moy=("T_global_max", "mean"), T_et=("T_global_max", "std"),
                      T_max=("T_global_max", "max"),
                      C_moy=("C_total", "mean"), C_et=("C_total", "std"), C_max=("C_total", "max"),
                      dT_moy=("dT_vs_base", "mean"), dC_moy=("dC_vs_base", "mean"),
                      dT_pct_moy=("dT_%", "mean"), dC_pct_moy=("dC_%", "mean"))
                 .reset_index())
        val = pd.DataFrame()
        if (res["Plan"] == "avec_replanif").any():
            piv = res[res["Plan"] != "base"].pivot_table(
                index=["Scenario", "Graine"], columns="Plan", values=["T_global_max", "C_total"])
            if ("T_global_max", "avec_replanif") in piv.columns and ("T_global_max", "sans_replanif") in piv.columns:
                val = pd.DataFrame({
                    "Gain_T_replanif": piv[("T_global_max", "sans_replanif")] - piv[("T_global_max", "avec_replanif")],
                    "Gain_C_replanif": piv[("C_total", "sans_replanif")] - piv[("C_total", "avec_replanif")],
                }).reset_index()
        c = self.cfg
        with pd.ExcelWriter(os.path.join(self.dossier, "resultats.xlsx"), engine="openpyxl") as w:
            synth.to_excel(w, sheet_name="Synthese", index=False)
            res.to_excel(w, sheet_name="Resultats", index=False)
            if not val.empty:
                val.to_excel(w, sheet_name="Valeur_replanif", index=False)
            if not sc.empty:
                sc.to_excel(w, sheet_name="Scenarios", index=False)
            journal_p.to_excel(w, sheet_name="Journal_perturb", index=False)
            pd.DataFrame([{"Modele": os.path.basename(c["modele"]), "Objectif": mod._objective,
                           "Instance": os.path.basename(c["instance"]), "Graines": str(c["graines"]),
                           "Generations": mod.N_GENERATIONS, "Population": mod.POP_SIZE,
                           "Horizon": mod.HORIZON, "Modes_libres": c.get("modes_libres"),
                           "Replanification": c.get("replanification"),
                           "t_replanif": c.get("t_replanif"),
                           "Epsilon": c.get("epsilon"),
                           "Duree_s": round(time.time() - self.etat["debut"], 1)}]).to_excel(
                w, sheet_name="Parametres", index=False)
        with open(os.path.join(self.dossier, "plans.pkl"), "wb") as f:
            pickle.dump(plans, f)


def main(dossier):
    ex = Execution(dossier)
    try:
        ex.lancer()
        ex.etat["statut"] = "termine"
        ex.log("\nTerminé.")
    except Exception as e:  # noqa: BLE001
        ex.etat["statut"] = "erreur"
        ex.etat["erreur"] = f"{type(e).__name__}: {e}"
        ex.log(traceback.format_exc())
    ex.ecrire_etat()


if __name__ == "__main__":
    main(sys.argv[1])
