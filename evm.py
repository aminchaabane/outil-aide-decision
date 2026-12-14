# -*- coding: utf-8 -*-
"""Valeur acquise (EVM, Earned Value Management) d'un scénario par rapport au plan de base.

Référence (budget) = plan de base ; « réalisé » = plan du scénario (perturbé, avec ou sans replanification).

Lots de travail chiffrés par le modèle de Yassine :
  * activités de montage : AssemblyCost, réparti linéairement entre Start et Finish ;
  * voyages de transport : TransportCost, réparti entre Depart et Arrive ; le budget d'un couple
    (site, module) est valorisé au coût unitaire du plan de base × quantité livrée.
Coûts de stockage (facultatif) : le modèle ne donne que des totaux (SiteStockCost, FactoryStockCost) ;
ils sont répartis dans le temps au prorata d'un profil de stock reconstitué (HYPOTHÈSE, voir
« Méthode et limites »). La production en usine n'a pas de coût par lot et la pénalité de retard
(DelayCost) n'est pas du travail : ni l'une ni l'autre n'entre dans VP/VA/CR.
"""
import numpy as np
import pandas as pd
import streamlit as st

from i18n import tr, choix_memo, langue

PLEIN = {"use_container_width": True}
C_VP, C_VA, C_CR = "#8c8c8c", "#1757ac", "#e07b00"


def _df(plan, k):
    return pd.DataFrame((plan or {}).get(k) or [])


def _tri(x):
    return sorted(x, key=lambda s: (len(str(s)), str(s)))


def _prog(t, s, f):
    """Avancement (0→1) de lots [s, f] sur la grille t ; matrice len(lots) × len(t)."""
    s = np.asarray(s, float)[:, None]
    f = np.asarray(f, float)[:, None]
    d = np.maximum(f - s, 1e-9)
    p = np.clip((t[None, :] - s) / d, 0.0, 1.0)
    return np.where((f - s)[:, :] <= 1e-9, (t[None, :] >= f).astype(float), p)


def _es(vp, va, t, tq):
    """Délai acquis (earned schedule) : date à laquelle la courbe vp du plan de base atteint va.

    Sur un palier de vp (aucun travail prévu), on retient la date d'analyse tq si elle est dans le palier,
    sinon l'extrémité la plus proche : le plan de base comparé à lui-même donne alors ES = t."""
    vp = np.maximum.accumulate(np.asarray(vp, float))
    n = len(vp)
    tol = 1e-9 * max(1.0, float(vp[-1]))
    va = np.minimum(np.atleast_1d(np.asarray(va, float)), vp[-1])
    j = np.clip(np.searchsorted(vp, va - tol, side="left"), 1, n - 1)
    a, b = vp[j - 1], vp[j]
    d = np.where(b > a, b - a, 1.0)
    prem = np.where(va <= vp[0] + tol, t[0], t[j - 1] + np.where(b > a, np.clip((va - a) / d, 0, 1), 1.0))
    k = np.clip(np.searchsorted(vp, va + tol, side="right") - 1, 0, n - 1)
    fin_b = t[int(np.searchsorted(vp, vp[-1] - tol, side="left"))]   # fin prévue (durée du plan de base)
    dern = np.minimum(t[k], fin_b)
    return np.clip(np.asarray(tq, float), prem, np.maximum(prem, dern))


def _fin(plan):
    vals = [float(plan.get("raw_time") or 0)]
    for k, c in (("assembly", "Finish"), ("transport", "Arrive"), ("production", "Finish")):
        d = _df(plan, k)
        if not d.empty and c in d:
            vals.append(float(d[c].max()))
    return max(vals)


def _profil_stock(plan, t, total, sites):
    """Coût de stockage cumulé par site (+ « usine ») sur la grille t, mis à l'échelle des totaux du modèle."""
    out = {}
    A, T, P = _df(plan, "assembly"), _df(plan, "transport"), _df(plan, "production")
    st_site = float(total.get("SiteStockCost") or 0)
    if st_site and not T.empty:
        inv = {}
        for s in sites:
            ts = T[T["Site"] == s]
            if ts.empty:
                continue
            arr = (ts["Qty"].to_numpy(float)[:, None] * (t[None, :] >= ts["Arrive"].to_numpy(float)[:, None])).sum(0)
            a = A[A["Site"] == s] if not A.empty else A
            if a.empty:
                cons = np.zeros_like(t)
            else:
                w = a["AssemblyCost"].to_numpy(float)
                w = w if w.sum() > 0 else np.ones_like(w)
                cons = (w[:, None] * _prog(t, a["Start"], a["Finish"])).sum(0) / w.sum() * ts["Qty"].sum()
            inv[s] = np.clip(arr - cons, 0, None)
        tot = sum(v.sum() for v in inv.values())
        for s, v in inv.items():
            out[s] = np.cumsum(v) / tot * st_site if tot > 0 else np.zeros_like(t)
    st_usi = float(total.get("FactoryStockCost") or 0)
    if st_usi and not P.empty:
        prod = (P["Qty"].to_numpy(float)[:, None] * _prog(t, P["Start"], P["Finish"])).sum(0)
        exp = (T["Qty"].to_numpy(float)[:, None] * (t[None, :] >= T["Depart"].to_numpy(float)[:, None])).sum(0) \
            if not T.empty else np.zeros_like(t)
        inv = np.clip(prod - exp, 0, None)
        out["usine"] = np.cumsum(inv) / inv.sum() * st_usi if inv.sum() > 0 else np.zeros_like(t)
    return out


def calculer(plan, base, stock=False):
    """Courbes cumulées VP, VA, CR (globales et par site) sur une grille de périodes entières.

    Retourne dict(t, sites, VP, VA, CR, BAC : dict site → tableau / nombre, clé "TOTAL" pour le projet)."""
    Tmax = int(np.ceil(max(_fin(plan), _fin(base)))) + 1
    t = np.arange(0, Tmax + 1, dtype=float)
    AS, AB = _df(plan, "assembly"), _df(base, "assembly")
    TS, TB = _df(plan, "transport"), _df(base, "transport")
    sites = _tri(set(AS.get("Site", [])) | set(AB.get("Site", [])) | set(TS.get("Site", [])) | set(TB.get("Site", [])))
    z = np.zeros_like(t)
    VP = {s: z.copy() for s in sites}
    VA = {s: z.copy() for s in sites}
    CR = {s: z.copy() for s in sites}
    BAC = {s: 0.0 for s in sites}

    # --- montage : budget = coût de l'activité au plan de base
    if not AB.empty:
        pb = _prog(t, AB["Start"], AB["Finish"]) * AB["AssemblyCost"].to_numpy(float)[:, None]
        for s, idx in AB.groupby("Site").indices.items():
            VP[s] += pb[idx].sum(0)
            BAC[s] += float(AB["AssemblyCost"].iloc[idx].sum())
    if not AS.empty:
        bud = {} if AB.empty else dict(zip(zip(AB["Site"], AB["Activity"]), AB["AssemblyCost"].astype(float)))
        b = np.array([bud.get((s, a), c) for s, a, c in zip(AS["Site"], AS["Activity"], AS["AssemblyCost"])], float)
        ps = _prog(t, AS["Start"], AS["Finish"])
        cr = ps * AS["AssemblyCost"].to_numpy(float)[:, None]
        va = ps * b[:, None]
        for s, idx in AS.groupby("Site").indices.items():
            VA[s] += va[idx].sum(0)
            CR[s] += cr[idx].sum(0)

    # --- transport : budget du couple (site, module) au coût unitaire du plan de base
    cu = {}
    if not TB.empty:
        g = TB.groupby(["Site", "Module"])[["TransportCost", "Qty"]].sum()
        cu = {k: (r["TransportCost"] / r["Qty"] if r["Qty"] else 0.0) for k, r in g.iterrows()}
        ub = np.array([cu.get(k_, 0.0) for k_ in zip(TB["Site"], TB["Module"])], float)
        pb = _prog(t, TB["Depart"], TB["Arrive"]) * (ub * TB["Qty"].to_numpy(float))[:, None]
        for s, idx in TB.groupby("Site").indices.items():
            VP[s] += pb[idx].sum(0)
            BAC[s] += float(TB["TransportCost"].iloc[idx].sum())
    if not TS.empty:
        ps = _prog(t, TS["Depart"], TS["Arrive"])
        u = np.array([cu.get((s, m), (c / q if q else 0.0))
                      for s, m, c, q in zip(TS["Site"], TS["Module"], TS["TransportCost"], TS["Qty"])], float)
        va = ps * (u * TS["Qty"].to_numpy(float))[:, None]
        cr = ps * TS["TransportCost"].to_numpy(float)[:, None]
        for s, idx in TS.groupby("Site").indices.items():
            VA[s] += va[idx].sum(0)
            CR[s] += cr[idx].sum(0)

    # --- stockage (facultatif) : budget = coût de stockage du plan de base ; acquis au prorata de l'avancement
    if stock:
        cb, cs = (base or {}).get("costs") or {}, (plan or {}).get("costs") or {}
        SB, SS = _profil_stock(base, t, cb, sites), _profil_stock(plan, t, cs, sites)
        es_tot = _es(sum(VP[s] for s in sites), sum(VA[s] for s in sites), t, t)
        # stock acquis = coût de stockage que le plan de base prévoyait au délai acquis du travail
        # (plan de base comparé à lui-même : VA = VP)
        for s in sites:
            es = _es(VP[s], VA[s], t, t) if BAC[s] > 0 else t
            if s in SB:
                VP[s] = VP[s] + SB[s]
                VA[s] = VA[s] + np.interp(es, t, SB[s])
                BAC[s] += float(SB[s][-1])
            if s in SS:
                CR[s] = CR[s] + SS[s]
        if "usine" in SB or "usine" in SS:
            es = es_tot
            sb = SB.get("usine", z)
            VP["usine"], CR["usine"], BAC["usine"] = sb, SS.get("usine", z), float(sb[-1])
            VA["usine"] = np.interp(es, t, sb)
            sites = sites + ["usine"]

    for d in (VP, VA, CR):
        d["TOTAL"] = sum(d[s] for s in sites)
    BAC["TOTAL"] = float(sum(BAC[s] for s in sites))
    return {"t": t, "sites": sites, "VP": VP, "VA": VA, "CR": CR, "BAC": BAC}


def indicateurs(R, k, ti):
    """VP, VA, CR, écarts et indices à la date d'analyse ti pour la clé k (site ou TOTAL)."""
    i = int(np.clip(round(ti), 0, len(R["t"]) - 1))
    vp, va, cr, bac = float(R["VP"][k][i]), float(R["VA"][k][i]), float(R["CR"][k][i]), float(R["BAC"][k])
    ipc = va / cr if cr > 1e-9 else None
    ipd = va / vp if vp > 1e-9 else None
    # délai acquis (earned schedule) : date à laquelle le plan de base prévoyait d'avoir acquis VA
    es = float(_es(R["VP"][k], va, R["t"], i)[0])
    return {"VP": vp, "VA": va, "CR": cr, "BAC": bac, "VC": va - cr, "VD": va - vp,
            "IPC": ipc, "IPD": ipd, "EAC": (bac / ipc) if ipc else None, "ES": es,
            "SPIt": (es / i) if i > 0 else None, "avancement": (va / bac) if bac > 0 else None}


def _fr():
    return langue() != "en"


def _m(v):
    if v is None:
        return "—"
    return "{:,.0f} $".format(v).replace(",", " ") if _fr() else "${:,.0f}".format(v)


def _sm(v):
    if v is None:
        return "—"
    if _fr():
        return "{:+,.0f} $".format(v).replace(",", " ")
    return ("+" if v >= 0 else "−") + "${:,.0f}".format(abs(v))


def _d(txt):
    return txt.replace(".", ",") if _fr() else txt


def _i(v):
    return "—" if v is None else _d("%.3f" % v)


def _etat(x):
    if x is None:
        return "—"
    if x >= 1 - 1e-3:
        return "🟢"
    return "🟡" if x >= 0.9 else "🔴"


def interpreter(I, ti):
    """Phrases d'interprétation en langage courant."""
    out = []
    ipd, ipc = I["IPD"], I["IPC"]
    if ipd is not None:
        if ipd < 1 - 1e-3:
            out.append(tr("À la période {t}, le projet a réalisé {p} % du travail prévu par le plan de base "
                          "(IPD = {i}) : il est **en retard**. Le travail acquis correspond à ce que le plan de base "
                          "prévoyait d'avoir fait à la période {es} (retard ≈ {r} périodes).",
                          t=int(ti), p="%.0f" % (100 * ipd), i=_d("%.2f" % ipd), es="%.0f" % I["ES"],
                          r="%.0f" % max(0, ti - I["ES"])))
        elif ipd > 1 + 1e-3:
            out.append(tr("À la période {t}, le projet est **en avance** sur le plan de base (IPD = {i}).",
                          t=int(ti), i=_d("%.2f" % ipd)))
        else:
            out.append(tr("À la période {t}, l'avancement est conforme au plan de base (IPD = 1).", t=int(ti)))
    if ipc is not None:
        if ipc < 1 - 1e-3:
            out.append(tr("Le travail accompli a coûté plus que son budget (IPC = {i}, VC = {vc}) : **dépassement "
                          "de coûts**. À ce rythme, le coût final estimé (EAC = BAC / IPC) serait {eac} pour un "
                          "budget de {bac}.", i=_d("%.3f" % ipc), vc=_sm(I["VC"]), eac=_m(I["EAC"]), bac=_m(I["BAC"])))
        elif ipc > 1 + 1e-3:
            out.append(tr("Le travail accompli a coûté moins que son budget (IPC = {i}, VC = {vc}).",
                          i=_d("%.3f" % ipc), vc=_sm(I["VC"])))
        else:
            out.append(tr("Le travail accompli a coûté exactement son budget (IPC = 1)."))
    return out


def onglet_evm(plan, base, key):
    """Sous-onglet « Valeur acquise » : date d'analyse, tuiles, courbes en S, tableau par site, méthode."""
    import plotly.graph_objects as go
    c0, c1 = st.columns([2, 3])
    with c0:
        perim = choix_memo(st.radio, tr("Coûts pris en compte"), ["travaux", "stock"], key + "_perim",
                           format_func=lambda v: tr("Montage + transport") if v == "travaux"
                           else tr("Montage + transport + stockage (réparti, approx.)"),
                           help=tr("Montage et transport sont chiffrés activité par activité et voyage par voyage "
                                   "par le modèle. Les coûts de stockage ne sont connus qu'en total : ils sont "
                                   "répartis dans le temps au prorata d'un profil de stock reconstitué (hypothèse)."))
    R = calculer(plan, base, stock=(perim == "stock"))
    t = R["t"]
    tb = float(base.get("raw_time") or t[-1])
    # date par défaut : période du plus grand écart de délai (VA − VP)
    vd = R["VA"]["TOTAL"] - R["VP"]["TOTAL"]
    t_def = int(t[int(np.argmin(vd))]) if vd.min() < -1e-6 else int(round(tb / 2))
    with c1:
        ti = st.slider(tr("Date d'analyse (période)"), 0, int(t[-1]), t_def, key=key + "_t",
                       help=tr("Par défaut : la période où le retard en valeur (VA − VP) est le plus grand."))
    I = indicateurs(R, "TOTAL", ti)

    k = st.columns(4)
    k[0].metric(tr("Valeur planifiée (VP)"), _m(I["VP"]),
                help=tr("Budget du travail que le plan de base prévoyait d'avoir réalisé à la date d'analyse."))
    k[1].metric(tr("Valeur acquise (VA)"), _m(I["VA"]),
                help=tr("Budget (au plan de base) du travail réellement accompli dans le scénario à cette date."))
    k[2].metric(tr("Coût réel (CR)"), _m(I["CR"]),
                help=tr("Coût engagé à cette date dans le scénario (coûts calculés par le modèle)."))
    k[3].metric(tr("Budget à l'achèvement (BAC)"), _m(I["BAC"]),
                help=tr("Coût total du plan de base pour le périmètre choisi."))
    k = st.columns(4)
    k[0].metric(tr("Variance de coût (VC = VA − CR)"), _sm(I["VC"]),
                help=tr("Négative : dépassement de budget."))
    k[1].metric(tr("Variance de délai (VD = VA − VP)"), _sm(I["VD"]),
                help=tr("Négative : retard par rapport au plan de base (exprimé en dollars de travail)."))
    k[2].metric(tr("IPC = VA / CR"), "%s %s" % (_etat(I["IPC"]), _i(I["IPC"])),
                help=tr("Indice de performance des coûts (IPC)") + ". " + tr("IPC = VA / CR. Supérieur à 1 : sous le budget ; inférieur à 1 : dépassement."))
    k[3].metric(tr("IPD = VA / VP"), "%s %s" % (_etat(I["IPD"]), _i(I["IPD"])),
                help=tr("Indice de performance des délais (IPD)") + ". " + tr("IPD = VA / VP. Supérieur à 1 : en avance ; inférieur à 1 : en retard. Revient à 1 en fin "
                        "de projet : lire aussi le délai acquis."))
    k = st.columns(4)
    k[0].metric(tr("Avancement (VA / BAC)"), "—" if I["avancement"] is None else _d("%.1f %%" % (100 * I["avancement"])))
    k[1].metric(tr("Délai acquis (ES)"), _d("%.1f" % I["ES"]),
                help=tr("Période à laquelle le plan de base prévoyait d'avoir acquis la VA actuelle. "
                        "Retard en périodes = date d'analyse − ES."))
    k[2].metric(tr("IPD en temps (ES / t)"), _i(I["SPIt"]),
                help=tr("Variante temporelle de l'IPD (earned schedule) : ne revient pas artificiellement à 1 "
                        "en fin de projet."))
    k[3].metric(tr("EAC = BAC / IPC"), _m(I["EAC"]),
                help=tr("Estimation à l'achèvement (EAC = BAC / IPC)") + " : " +
                tr("coût final prévu si l'efficacité des coûts observée se maintient."))

    for p in interpreter(I, ti):
        st.markdown("- " + p.replace("$", "\\$"))

    vue = st.selectbox(tr("Courbes pour"), ["TOTAL"] + R["sites"], key=key + "_vue",
                       format_func=lambda s: tr("Projet (tous les sites)") if s == "TOTAL"
                       else (tr("Stock en usine") if s == "usine" else s))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=t, y=R["VP"][vue], name=tr("VP — plan de base"),
                             line=dict(color=C_VP, width=2, dash="dash"),
                             hovertemplate="t=%{x} · VP %{y:,.0f} $<extra></extra>"))
    fig.add_trace(go.Scatter(x=t, y=R["VA"][vue], name=tr("VA — travail acquis"), line=dict(color=C_VA, width=2),
                             hovertemplate="t=%{x} · VA %{y:,.0f} $<extra></extra>"))
    fig.add_trace(go.Scatter(x=t, y=R["CR"][vue], name=tr("CR — coût réel"), line=dict(color=C_CR, width=2),
                             hovertemplate="t=%{x} · CR %{y:,.0f} $<extra></extra>"))
    fig.add_vline(x=ti, line=dict(color="#252423", width=1, dash="dot"))
    fig.add_annotation(x=ti, y=1, yref="paper", text=tr("date d'analyse") + " t=%d" % ti, showarrow=False,
                       xanchor="left", xshift=4, yanchor="top", font=dict(size=11, color="#605e5c"))
    fig.update_layout(title=tr("Courbes en S de la valeur acquise (cumul, $)"), height=380,
                      plot_bgcolor="white", paper_bgcolor="white", hovermode="x unified",
                      margin=dict(t=50, b=60, l=10, r=20),
                      legend=dict(orientation="h", y=-0.18, yanchor="top", x=0), separators=(", " if _fr() else ".,"))
    fig.update_xaxes(title=tr("période"), gridcolor="#edebe9", zeroline=False)
    fig.update_yaxes(gridcolor="#edebe9", zeroline=False, tickformat=",.0f")
    st.plotly_chart(fig, key=key + "_fig", **PLEIN)

    rows = []
    for s in R["sites"] + ["TOTAL"]:
        J = indicateurs(R, s, ti)
        rows.append({tr("Site"): tr("Projet") if s == "TOTAL" else (tr("Stock en usine") if s == "usine" else s),
                     "BAC": J["BAC"], tr("VP"): J["VP"], tr("VA"): J["VA"], tr("CR"): J["CR"],
                     tr("VC"): J["VC"], tr("VD"): J["VD"],
                     tr("IPC"): J["IPC"], tr("IPD"): J["IPD"], tr("État"): _etat(J["IPD"]) + _etat(J["IPC"])})
    tab = pd.DataFrame(rows)
    st.markdown("**" + tr("Indicateurs par site à la période {t}", t=int(ti)) + "**")
    money = {c: st.column_config.NumberColumn(format="%.0f") for c in ("BAC", tr("VP"), tr("VA"), tr("CR"))}
    money.update({c: st.column_config.NumberColumn(format="%+.0f") for c in (tr("VC"), tr("VD"))})
    money.update({tr("IPC"): st.column_config.NumberColumn(format="%.3f"),
                  tr("IPD"): st.column_config.NumberColumn(format="%.3f"),
                  tr("État"): st.column_config.TextColumn(help=tr("Délai puis coût : 🟢 ≥ 1 ; 🟡 0,90–1 ; 🔴 < 0,90"))})
    st.dataframe(tab, hide_index=True, column_config=money, **PLEIN)
    courbes = pd.DataFrame({"t": t, tr("VP"): R["VP"]["TOTAL"], tr("VA"): R["VA"]["TOTAL"], tr("CR"): R["CR"]["TOTAL"]})
    d1, d2 = st.columns(2)
    d1.download_button(tr("Télécharger le tableau (CSV)"), tab.to_csv(index=False).encode("utf-8-sig"),
                       "evm_sites_t%d.csv" % ti, "text/csv", key=key + "_dl1")
    d2.download_button(tr("Télécharger les courbes (CSV)"), courbes.to_csv(index=False).encode("utf-8-sig"),
                       "evm_courbes.csv", "text/csv", key=key + "_dl2")

    with st.expander(tr("Méthode et limites")):
        st.markdown(tr(
            "- **Référence (budget)** : le plan de base de la même graine ; **réalisé** : le plan du scénario.\n"
            "- **Lots de travail** : chaque activité de montage (coût du mode retenu, réparti linéairement entre "
            "début et fin) et chaque voyage de transport (coût réparti entre départ et arrivée). La VA d'un voyage "
            "est valorisée au coût unitaire du plan de base pour le couple site × module.\n"
            "- **Ce que le modèle ne chiffre pas lot par lot** : la production en usine (aucun coût par lot) et les "
            "coûts de stockage (seulement des totaux par plan). Avec l'option « stockage », ces totaux sont répartis "
            "dans le temps au prorata d'un stock reconstitué (arrivées − consommation estimée par l'avancement du "
            "montage du site ; en usine : production − expéditions) : c'est une **hypothèse**.\n"
            "- **Pénalité de retard** (DelayCost) : exclue, ce n'est pas du travail ; elle apparaît dans le coût C "
            "du scénario.\n"
            "- **Coûts réels** : ce sont les coûts calculés par le modèle pour le plan perturbé, pas une comptabilité "
            "de chantier. Pour un suivi réel, remplacer CR par les coûts engagés et l'avancement par les relevés."))
