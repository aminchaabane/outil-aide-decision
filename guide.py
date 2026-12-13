# -*- coding: utf-8 -*-
"""Parcours guidé : du modèle aux scénarios, au lancement puis aux conclusions, en cinq étapes,
avec des valeurs par défaut et une aide (ⓘ) sur chaque paramètre."""
import json
import os

import pandas as pd
import streamlit as st

from i18n import tr, choix_memo, langue
from lancement import PRESETS, PRESET_DEFAUT, aide, creer_execution, duree_optimisation, ic95

_VST = tuple(int(x) for x in st.__version__.split(".")[:2])
PL = {"width": "stretch"} if _VST >= (1, 50) else {"use_container_width": True}

ETAPES = ["Modèle et données", "Scénarios", "Paramètres", "Lancement", "Conclusions"]

CSS = """
<style>
.gd-etapes{display:flex;gap:0;margin:6px 0 14px 0}
.gd-e{flex:1;text-align:center;font-size:.82rem;color:#8a8886;position:relative;padding-top:30px}
.gd-e:before{content:attr(data-n);position:absolute;top:0;left:50%;transform:translateX(-50%);width:26px;height:26px;
 border-radius:50%;background:#edebe9;color:#605e5c;font-weight:700;line-height:26px;z-index:2}
.gd-e:after{content:"";position:absolute;top:12px;left:-50%;width:100%;height:2px;background:#edebe9;z-index:1}
.gd-e:first-child:after{display:none}
.gd-e.fait:before{background:#107c41;color:#fff;content:"✓"}
.gd-e.fait:after,.gd-e.cour:after{background:#257de0}
.gd-e.cour{color:#252423;font-weight:600}.gd-e.cour:before{background:#257de0;color:#fff}
.gd-boite{border-left:4px solid #257de0;background:#f3f8fe;border-radius:4px;padding:10px 14px;margin:4px 0 12px 0;
 font-size:.92rem}
</style>
"""


def _bandeau(k):
    h = "".join(f'<div class="gd-e {"fait" if i < k else ("cour" if i == k else "")}" data-n="{i + 1}">'
                f'{tr(e)}</div>' for i, e in enumerate(ETAPES))
    st.markdown(f'<div class="gd-etapes">{h}</div>', unsafe_allow_html=True)


def _aller_etape(k):
    st.session_state["gd_etape"] = k


def _nav(k, suivant_ok=True, texte_suivant="Suivant"):
    c1, _, c3 = st.columns([1, 4, 1])
    if k > 0:
        c1.button("← " + tr("Précédent"), on_click=_aller_etape, args=(k - 1,), key=f"gd_prec_{k}",
                  **PL)
    if k < len(ETAPES) - 1:
        c3.button(tr(texte_suivant) + " →", on_click=_aller_etape, args=(k + 1,), key=f"gd_suiv_{k}",
                  type="primary", disabled=not suivant_ok, **PL)


def _resume_instance(f):
    g = lambda s: f[s] if s in f else pd.DataFrame()
    n_sites = g("site_parameters").shape[0]
    rm, ap = g("req_modules"), g("assembly_params")
    n_act = ap[["site", "activity"]].drop_duplicates().shape[0] if {"site", "activity"} <= set(ap.columns) else 0
    n_mod = int(rm["quantity"].sum()) if "quantity" in rm else 0
    flotte = g("vehicle_availability").shape[0]
    mat = sorted(set(g("initial_nonrenewable").get("resource", pd.Series(dtype=str)).astype(str)))
    return n_sites, n_act, n_mod, flotte, mat


def page_guide(ctx):
    st.markdown(CSS, unsafe_allow_html=True)
    st.header("🧭 " + tr("Parcours guidé"))
    st.caption(tr("Cinq étapes, des valeurs par défaut raisonnables et une aide ⓘ sur chaque paramètre. "
                  "Les pages BUILD / EXPLORE / ANALYZE restent disponibles pour aller plus loin."))
    k = st.session_state.setdefault("gd_etape", 0)
    _bandeau(k)
    MODELES, D_SCEN = ctx["MODELES"], ctx["D_SCEN"]

    # 1. Modèle et données ---------------------------------------------------------
    if k == 0:
        nom, f = ctx["instance_courante"]()
        st.markdown('<div class="gd-boite">' + tr("Choisissez les données du projet (dans la barre latérale, "
                    "« Modèle ouvert ») et l'objectif à optimiser.") + "</div>", unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            st.selectbox(tr("Instance (données)"), [nom] if nom else [], disabled=True, help=aide("instance"))
            if nom:
                n_sites, n_act, n_mod, flotte, mat = _resume_instance(f)
                a, b, c, d = st.columns(4)
                a.metric(tr("Sites"), n_sites)
                b.metric(tr("Activités"), n_act)
                c.metric(tr("Modules"), n_mod)
                d.metric(tr("Véhicules"), flotte)
                if mat:
                    st.caption(tr("Matières : ") + ", ".join(mat))
            else:
                st.error(tr("Aucune instance dans donnees/ : ajoutez un fichier Excel dans la Bibliothèque de modèles."))
        with c2:
            mods = [m for m in MODELES if os.path.exists(os.path.join(ctx["D_MOD"], m))]
            m = choix_memo(st.selectbox, tr("Objectif (modèle de Y. Hamouda)"), mods, "lp_modele",
                           format_func=lambda m_: tr(MODELES[m_]["nom"]), help=aide("modele"))
            st.caption(tr(ctx["PRESETS_DESC"].get(m, "")))
            if MODELES[m]["epsilon"]:
                lab, dv = MODELES[m]["epsilon"]
                st.number_input(tr(lab), value=float(st.session_state.get("gd_eps", dv)), key="gd_eps",
                                help=aide("epsilon"))
        _nav(k, suivant_ok=bool(nom))

    # 2. Scénarios ----------------------------------------------------------------
    elif k == 1:
        st.markdown('<div class="gd-boite">' + tr("Choisissez les perturbations à tester. Le plan de base est "
                    "toujours calculé ; chaque scénario est ensuite comparé à ce plan.") + "</div>",
                    unsafe_allow_html=True)
        sources = ["Fichier de scénarios"]
        if ctx.get("bibliotheque_perturbations"):
            sources.append("Bibliothèque de perturbations (Monte-Carlo)")
        src = choix_memo(st.radio, tr("Source"), sources, "gd_src", format_func=tr, horizontal=True,
                         help=aide("scenarios"))
        if src == "Fichier de scénarios":
            fic = ctx["fichiers"](D_SCEN)
            if not fic:
                st.warning(tr("Aucun fichier dans scenarios/ : composez des scénarios dans BUILD › « Scénarios »."))
                sc = pd.DataFrame(columns=ctx["COL_SCEN"])
            else:
                fsc = choix_memo(st.selectbox, tr("Fichier"), fic, "gd_fic",
                                 index=fic.index("scen_B.xlsx") if "scen_B.xlsx" in fic else 0)
                sc = ctx["normaliser_scen"](pd.read_excel(os.path.join(D_SCEN, fsc)))
        else:
            sc = ctx["bibliotheque_perturbations"](cle="gd")
        sc = sc.dropna(subset=["scenario", "perturbation"]) if not sc.empty else sc
        m = st.session_state.get("lp_modele")
        if m and not MODELES.get(m, {}).get("livraisons", True) and not sc.empty:
            ex = sorted(sc[sc["perturbation"].isin(ctx["LIVRAISON"])]["scenario"].unique())
            if ex:
                st.info(tr("Ce modèle n'a pas de calendrier de livraisons : scénarios exclus : ") + ", ".join(ex))
                sc = sc[~sc["scenario"].isin(ex)]
        noms = list(dict.fromkeys(sc["scenario"])) if not sc.empty else []
        anc = [n for n in st.session_state.get("gd_sel", []) if n in noms]
        sel = st.multiselect(tr("Scénarios à lancer"), noms, default=anc or noms[:3], key=f"gd_sel_w_{src}_{len(noms)}",
                             help=aide("scenarios"))
        st.session_state["gd_sel"] = sel
        st.session_state["gd_sc"] = sc[sc["scenario"].isin(sel)].to_dict("records") if noms else []
        if sel:
            v = sc[sc["scenario"].isin(sel)].copy()
            v.insert(2, tr("Perturbation"), v["perturbation"].map(lambda p: tr(ctx["PERTURBATIONS"].get(p, (p,))[0])))
            st.dataframe(v, hide_index=True, **PL, height=min(400, 36 * (len(v) + 1) + 4))
        _nav(k)

    # 3. Paramètres ---------------------------------------------------------------
    elif k == 2:
        st.markdown('<div class="gd-boite">' + tr("Les valeurs par défaut conviennent pour une première analyse. "
                    "Passez la souris sur ⓘ pour le rôle de chaque paramètre.") + "</div>", unsafe_allow_html=True)
        m = st.session_state.get("lp_modele") or next(iter(MODELES))
        c1, c2 = st.columns(2)
        with c1:
            pre = choix_memo(st.radio, tr("Préréglage du calcul"), list(PRESETS), "gd_pre", format_func=tr,
                             index=list(PRESETS).index(PRESET_DEFAUT), help=aide("preset"))
            p0 = PRESETS[pre] or (st.session_state.get("gd_pop", 30), st.session_state.get("gd_gen", 40),
                                  st.session_state.get("gd_graines", "1 2 3"), None)
            perso = pre == "Personnalisé"
            pop = st.number_input(tr("Taille de la population"), 4, 500, int(p0[0]), help=aide("population"), disabled=not perso,
                                  key=f"gd_pop_w_{pre}")
            gen = st.number_input(tr("Nombre de générations"), 1, 2000, int(p0[1]), help=aide("generations"), disabled=not perso,
                                  key=f"gd_gen_w_{pre}")
            graines = st.text_input(tr("Graines (réplications)"), p0[2], help=aide("graines"), key=f"gd_gr_w_{pre}")
            st.session_state.update(gd_pop=pop, gd_gen=gen, gd_graines=graines, gd_elite=p0[3])
        with c2:
            f = ctx["instance_courante"]()[1]
            hz_def = 900
            if "global_parameters" in f:
                hz_def = int(f["global_parameters"].set_index("parameter")["value"].get("max_completion_estimate", 900))
            st.session_state["gd_hz"] = st.number_input(tr("Horizon de planification H (dernière période)"), 10, 5000,
                                                        int(st.session_state.get("gd_hz", hz_def)), help=aide("horizon"))
            st.session_state["gd_replan"] = st.checkbox(
                tr("Réordonnancer après chaque perturbation (comparer absorption et adaptation)"),
                st.session_state.get("gd_replan", True), help=aide("replan"))
            t_r = st.number_input(tr("Date de détection t de la perturbation (réordonnancement en cours de projet)"),
                                  0, 5000, int(st.session_state.get("gd_t", 0)), help=aide("t_replan"),
                                  disabled=not st.session_state["gd_replan"])
            st.session_state["gd_t"] = t_r
            st.caption(tr("0 = replanification dès la période 1 (information parfaite, comme le mémoire)."))
            st.session_state["gd_modes"] = st.checkbox(
                tr("Modes d'exécution libres (multimode : le choix du mode devient un levier)"),
                st.session_state.get("gd_modes", True), help=aide("modes"))
        try:
            lg = [int(x) for x in str(graines).replace(",", " ").split()]
        except ValueError:
            lg = []
        if not lg:
            st.error(tr("Graines : entiers séparés par des espaces (ex. 1 2 3)."))
        elif len(lg) < 3:
            st.caption("ℹ️ " + tr("Avec moins de 3 graines, aucun intervalle de confiance ne peut être calculé."))
        _nav(k, suivant_ok=bool(lg))

    # 4. Lancement ----------------------------------------------------------------
    elif k == 3:
        nom, _ = ctx["instance_courante"]()
        m = st.session_state.get("lp_modele") or next(iter(MODELES))
        sc = st.session_state.get("gd_sc", [])
        lg = [int(x) for x in str(st.session_state.get("gd_graines", "1")).replace(",", " ").split() if x.strip().isdigit()]
        pop, gen = int(st.session_state.get("gd_pop", 30)), int(st.session_state.get("gd_gen", 40))
        replan = st.session_state.get("gd_replan", True)
        n_sc = len(dict.fromkeys(r["scenario"] for r in sc))
        n_opt = len(lg) * (1 + (n_sc if replan else 0))
        t_opt = duree_optimisation(pop, gen, MODELES[m]["livraisons"])
        c1, c2 = st.columns([1.4, 1])
        with c1:
            st.markdown(
                f"- {tr('Instance')} : `{nom}`\n- {tr('Objectif')} : **{tr(MODELES[m]['nom'])}**\n"
                f"- {tr('Scénarios')} : {n_sc} · {tr('graines')} : {' '.join(map(str, lg))}\n"
                f"- GA : pop {pop} × {gen} {tr('générations')}"
                + (f" · {tr('élite')} {st.session_state.get('gd_elite')}" if st.session_state.get("gd_elite") else "")
                + f"\n- {tr('Horizon')} : 1 → {int(st.session_state.get('gd_hz', 900))}"
                + (f"\n- {tr('Replanification à partir de t =')} {st.session_state.get('gd_t')}"
                   if replan and st.session_state.get("gd_t") else ""))
        with c2:
            st.metric(tr("Optimisations à lancer"), n_opt)
            st.caption(tr("Durée estimée : ≈ {m:.0f} min (≈ {s:.0f} s par optimisation, plus le décodage des "
                          "scénarios).", m=n_opt * t_opt / 60, s=t_opt))
        etiquette = st.text_input(tr("Nom de l'exécution"), f"guide_{m.split('_')[3]}_{n_sc}scen")
        if st.button("🚀 " + tr("Lancer"), type="primary", disabled=not lg or not nom, key="gd_go"):
            cfg = {"modele": os.path.join(ctx["D_MOD"], m), "instance": os.path.join(ctx["D_DONNEES"], nom),
                   "horizon": int(st.session_state.get("gd_hz", 900)), "population": pop, "generations": gen,
                   "elite": st.session_state.get("gd_elite"), "arret_stagnation": 25, "graines": lg,
                   "modes_libres": st.session_state.get("gd_modes", True), "replanification": replan,
                   "t_replanif": int(st.session_state.get("gd_t") or 0) or None,
                   "epsilon": st.session_state.get("gd_eps") if MODELES[m]["epsilon"] else None,
                   "plan_base": None, "scenarios": json.loads(pd.DataFrame(sc).to_json(orient="records")) if sc else []}
            st.session_state["execution"] = creer_execution(ctx["ICI"], ctx["D_RES"], cfg, etiquette)
            st.session_state["gd_execution"] = st.session_state["execution"]
            st.success(tr("Calcul lancé. Il continue même si vous fermez la page. Passez à l'étape « Conclusions » "
                          "quand il est terminé."))
        ctx["suivi_execution"]()
        _nav(k, texte_suivant="Conclusions")

    # 5. Conclusions --------------------------------------------------------------
    else:
        ex = st.session_state.get("gd_execution") or st.session_state.get("execution")
        runs = sorted([d for d in os.listdir(ctx["D_RES"]) if os.path.exists(os.path.join(ctx["D_RES"], d, "resultats.xlsx"))],
                      reverse=True)
        if not runs:
            st.info(tr("Aucun résultat pour l'instant : lancez un calcul à l'étape 4."))
            _nav(k)
            return
        run = st.selectbox(tr("Exécution"), runs, index=runs.index(ex) if ex in runs else 0, key="gd_run")
        res = pd.read_excel(os.path.join(ctx["D_RES"], run, "resultats.xlsx"), sheet_name="Resultats")
        conclusions_rapides(res)
        st.markdown("**" + tr("Pour aller plus loin") + "**")
        b1, b2, b3, b4 = st.columns(4)
        b1.button("🛡️ " + tr("Comparaison et résilience"), on_click=ctx["aller"], args=("analyze_resil",),
                  **PL)
        b2.button("📈 " + tr("Tableau de bord"), on_click=ctx["aller"], args=("analyze_dash",), **PL)
        b3.button("📊 " + tr("Tables de résultats"), on_click=ctx["aller"], args=("analyze_res",), **PL)
        if ctx.get("rapport"):
            with b4:
                ctx["rapport"](run)
        _nav(k)


def conclusions_rapides(res):
    """Écarts moyens au plan de base par scénario, avec intervalle de confiance à 95 % entre graines."""
    base = res[res["Plan"] == "base"].set_index("Graine")
    if base.empty:
        st.warning(tr("Pas de plan de base dans cette exécution."))
        return
    d = res[res["Plan"] != "base"].copy()
    if d.empty:
        st.info(tr("Cette exécution ne contient que le plan de base : T = {t:.0f}, C = {c:,.0f} $.",
                   t=base["T_global_max"].mean(), c=base["C_total"].mean()).replace(",", " "))
        return
    d["dT_%"] = 100 * (d["T_global_max"] / d["Graine"].map(base["T_global_max"]) - 1)
    d["dC_%"] = 100 * (d["C_total"] / d["Graine"].map(base["C_total"]) - 1)
    lignes = []
    for (sc, pl), g in d.groupby(["Scenario", "Plan"], sort=False):
        lignes.append({"sc": sc, "pl": pl, "n": len(g), "dT": g["dT_%"].mean(), "icT": ic95(g["dT_%"]),
                       "dC": g["dC_%"].mean(), "icC": ic95(g["dC_%"])})
    t = pd.DataFrame(lignes)

    def f(m, ic):
        txt = f"{m:+.1f} %" + ("" if pd.isna(ic) else f" ± {ic:.1f}")
        return txt if langue() == "en" else txt.replace(".", ",")

    aff = pd.DataFrame({tr("Scénario"): t["sc"],
                        "Plan": t["pl"].map({"sans_replanif": tr("sans replanification"),
                                             "avec_replanif": tr("avec replanification")}),
                        tr("Graines"): t["n"], "ΔT": [f(a, b) for a, b in zip(t["dT"], t["icT"])],
                        "ΔC": [f(a, b) for a, b in zip(t["dC"], t["icC"])]})
    st.dataframe(aff, hide_index=True, **PL)
    st.caption(tr("Écarts moyens au plan de base (même graine) ; ± = demi-largeur de l'intervalle de confiance à "
                  "95 % entre graines (loi de Student), affichée à partir de 2 graines."))
    sans = t[t["pl"] == "sans_replanif"].sort_values("dT", ascending=False)
    if not sans.empty:
        pire = sans.iloc[0]
        txt = [tr("- Perturbation la plus pénalisante sans replanification : **{s}** ({d:+.1f} % de durée).",
                  s=pire["sc"], d=pire["dT"])]
        avec = t[t["pl"] == "avec_replanif"].set_index("sc")
        if pire["sc"] in avec.index:
            a = avec.loc[pire["sc"]]
            txt.append(tr("- Avec replanification, l'écart passe à {d:+.1f} % : la réoptimisation récupère "
                          "{r:.0f} % de la perte.", d=a["dT"],
                          r=min(100.0, 100 * (pire["dT"] - a["dT"]) / pire["dT"]) if pire["dT"] > 0 else 0))
        absorb = sans[sans["dT"].abs() < 1]["sc"].tolist()
        if absorb:
            txt.append(tr("- Absorbées par le plan (|ΔT| < 1 %) : {l}.", l=", ".join(absorb)))
        st.markdown("\n".join(txt))
