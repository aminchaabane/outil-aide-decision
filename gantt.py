# -*- coding: utf-8 -*-
"""Diagrammes de Gantt interactifs (composant vis-timeline, composants/gantt) pour un plan calculé.

Un onglet par niveau de la chaîne, plus une vue d'ensemble :
  Vue d'ensemble : une ligne par niveau (usine, transport, montage) avec sa durée, dépliable en modules,
                   destinations et sites ; échéances des sites et fin du projet.
  Usine          : lots de production par module.
  Transport      : voyages par véhicule (regroupés par type), retour à vide hachuré, filtre par destination.
  Montage        : activités par site (tous les sites, dépliables) ou d'un site (une ligne par activité),
                   échéance, retard par rapport au plan de base.
Zoom (boutons ou Ctrl + molette), déplacement (glisser), info-bulles, sélection d'une barre pour sa fiche,
plan de base en fantôme pour comparer un plan perturbé.
"""
import hashlib
import json
import os

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from i18n import tr, langue, choix_memo

ICI = os.path.dirname(os.path.abspath(__file__))
_gantt = components.declare_component("gantt", path=os.path.join(ICI, "composants", "gantt"))

CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
C_MODE = {"MO1": "#1757ac", "MO2": "#3d86d8", "MO3": "#8cb9ec"}
C_NIV = {"usine": "#00a37a", "transport": "#f2a600", "montage": "#1757ac"}


def _tri(x):
    return sorted(x, key=lambda s: (len(str(s)), str(s)))


def _f(v):
    return ("%g" % v) if isinstance(v, (int, float)) else str(v)


def _textes():
    return {"tout": tr("Tout afficher"), "ouvrir": tr("Tout déplier"), "fermer": tr("Tout replier"),
            "aide": tr("Glisser pour se déplacer · Ctrl + molette pour zoomer · cliquer une barre pour sa fiche · "
                       "▸ devant une ligne pour la déplier.")}


def gantt(args, key):
    args = dict(args)
    args.setdefault("textes", _textes())
    args["cle"] = hashlib.md5(json.dumps(args, sort_keys=True, default=str).encode()).hexdigest()
    return _gantt(**args, key=key, default=None)


def _df(plan, k):
    return pd.DataFrame((plan or {}).get(k) or [])


def couleurs_modules(*plans):
    mods = set()
    for p in plans:
        for k in ("production", "transport"):
            d = _df(p, k)
            if "Module" in d:
                mods |= set(d["Module"].astype(str))
    return {m: CAT[i % len(CAT)] for i, m in enumerate(sorted(mods))}


# ----------------------------------------------------------------------------
# Construction des éléments
# ----------------------------------------------------------------------------
def _prod_items(P, grp, mcol, cls=""):
    """Lots de production ; les lots identiques (même module, début et fin) sont regroupés en une barre."""
    out = []
    if not P.empty:
        P = (P.groupby(["Module", "Start", "Finish"], as_index=False)
             .agg(Qty=("Qty", "sum"), n=("Qty", "size")))
    for i, r in P.reset_index(drop=True).iterrows():
        out.append({"id": "%sp%d" % (cls, i), "group": grp(r), "start": float(r.Start), "end": float(r.Finish),
                    "content": "" if cls else _f(r.Qty), "couleur": None if cls else mcol.get(str(r.Module)),
                    "classe": cls,
                    "title": ("<b>%s</b><br>%s : %s → %s<br>%s : %s (%s %s)" % (
                        r.Module, tr("Production"), _f(r.Start), _f(r.Finish), tr("quantité"), _f(r.Qty),
                        int(r.n), tr("lot(s)")))
                    + ("<br><i>%s</i>" % tr("plan de base") if cls else "")})
    return out


def _transport_items(T, grp, mcol, retour=True, cls=""):
    out = []
    for i, r in T.reset_index(drop=True).iterrows():
        g = grp(r)
        tip = "<b>%s → %s</b><br>%s × %s<br>%s %s · %s %s · %s %s" % (
            r.Vehicle, r.Site, r.Module, _f(r.Qty), tr("départ"), _f(r.Depart), tr("arrivée"), _f(r.Arrive),
            tr("retour"), _f(r.ReturnAvailable))
        if "TransportCost" in r:
            tip += "<br>%s : %s" % (tr("coût"), _f(round(r.TransportCost, 1)))
        out.append({"id": "%st%d" % (cls, i), "group": g, "start": float(r.Depart), "end": float(r.Arrive),
                    "content": "" if cls else "→ %s" % r.Site, "couleur": None if cls else mcol.get(str(r.Module)),
                    "classe": cls, "title": tip})
        if retour and not cls and r.ReturnAvailable > r.Arrive:
            out.append({"id": "r%d" % i, "group": g, "start": float(r.Arrive), "end": float(r.ReturnAvailable),
                        "classe": "retour", "title": "%s : %s → %s" % (tr("retour à vide"), _f(r.Arrive),
                                                                      _f(r.ReturnAvailable))})
    return out


def _resume(gid, deb, fin, couleur, titre, n=None):
    return {"id": "s_" + gid, "group": gid, "start": float(deb), "end": float(fin), "classe": "resume",
            "couleur": couleur, "title": "<b>%s</b><br>%s → %s (%s %s)%s" % (
                titre, _f(deb), _f(fin), _f(fin - deb), tr("périodes"),
                "" if n is None else "<br>%s : %d" % (tr("éléments"), n))}


def _echeance_item(gid, t, site):
    """Échéance d'un site : trait rouge vertical limité à la ligne du site (élément d'arrière-plan)."""
    return {"id": "e_" + gid, "group": gid, "start": float(t) - 0.6, "end": float(t) + 0.6, "type": "background",
            "classe": "echeance", "couleur": "#e0452b",
            "title": "<b>%s</b> : %s %s" % (site, tr("échéance"), _f(t))}


# ----------------------------------------------------------------------------
# Onglets
# ----------------------------------------------------------------------------
def vue_ensemble(plan, sp, mcol, key):
    P, T, A = _df(plan, "production"), _df(plan, "transport"), _df(plan, "assembly")
    groupes, items = [], []
    niveaux = [("usine", "🏭 " + tr("Usine"), P, "Start", "Finish"),
               ("transport", "🚚 " + tr("Transport"), T, "Depart", "ReturnAvailable"),
               ("montage", "🏗️ " + tr("Montage sur site"), A, "Start", "Finish")]
    o = 0
    for nid, lab, D, a, b in niveaux:
        if D.empty:
            continue
        o += 1
        enf = []
        if nid == "usine":
            for m in sorted(D["Module"].astype(str).unique()):
                g = "u_" + m
                d = D[D["Module"].astype(str) == m]
                groupes.append({"id": g, "content": m, "ordre": o * 1000 + len(enf), "niveau": 2})
                items.append(_resume(g, d[a].min(), d[b].max(), mcol.get(m), m, len(d)))
                enf.append(g)
        elif nid == "transport":
            for s in _tri(D["Site"].astype(str).unique()):
                g = "t_" + s
                d = D[D["Site"].astype(str) == s]
                groupes.append({"id": g, "content": "→ " + s, "ordre": o * 1000 + len(enf), "niveau": 2})
                items.append(_resume(g, d["Depart"].min(), d["Arrive"].max(), C_NIV["transport"],
                                     tr("Livraisons vers {s}", s=s), len(d)))
                enf.append(g)
        else:
            for s in _tri(D["Site"].astype(str).unique()):
                g = "m_" + s
                d = D[D["Site"].astype(str) == s]
                fin = (plan.get("site_completion") or {}).get(s, d[b].max())
                groupes.append({"id": g, "content": s, "ordre": o * 1000 + len(enf), "niveau": 2})
                it = _resume(g, d[a].min(), fin, C_NIV["montage"], tr("Montage {s}", s=s), len(d))
                if s in sp.index and fin > sp.loc[s, "deadline"]:
                    it["classe"] += " retard"
                    it["title"] += "<br><span style='color:#ff9b8a'>%s</span>" % tr(
                        "retard de {r} pér. sur l'échéance", r=_f(fin - sp.loc[s, "deadline"]))
                items.append(it)
                if s in sp.index:
                    items.append(_echeance_item(g, sp.loc[s, "deadline"], s))
                enf.append(g)
        groupes.append({"id": nid, "content": lab, "classe": "niveau", "ordre": o * 1000 - 1, "enfants": enf,
                        "ouvert": nid == "montage"})
        items.append(_resume(nid, D[a].min(), D[b].max(), C_NIV[nid], lab, len(D)))
    T_ = float(plan.get("raw_time") or 0)
    gantt({"titre": tr("Vue d'ensemble du plan"), "groupes": groupes, "items": items, "tmax": T_ or 10,
           "empiler": False, "hauteur": 560,
           "reperes": [{"t": T_, "label": tr("fin T = {t}", t=_f(T_)), "couleur": "#5f6368"}],
           "legende": [{"couleur": C_NIV["usine"], "texte": tr("Usine")},
                       {"couleur": C_NIV["transport"], "texte": tr("Transport")},
                       {"couleur": C_NIV["montage"], "texte": tr("Montage sur site")},
                       {"couleur": "#e0452b", "texte": tr("échéance d'un site (trait rouge) ; barre soulignée de rouge = site en retard")}]},
          key=key)


def vue_usine(plan, base, mcol, key):
    P = _df(plan, "production")
    if P.empty:
        st.info(tr("Aucune production dans ce plan."))
        return
    mods = sorted(P["Module"].astype(str).unique())
    groupes = [{"id": m, "content": m, "ordre": i} for i, m in enumerate(mods)]
    items = _prod_items(P, lambda r: str(r.Module), mcol)
    if base is not None:
        items += _prod_items(_df(base, "production"), lambda r: str(r.Module), mcol, cls="base")
    tm = float(P["Finish"].max())
    leg = [{"couleur": mcol[m], "texte": m} for m in mods]
    if base is not None:
        leg.append({"couleur": "rgba(140,140,140,.25)", "bord": "#8c8c8c", "texte": tr("plan de base (fantôme)")})
    gantt({"titre": tr("Usine : lots de production par module (étiquette = quantité)"), "groupes": groupes,
           "items": items, "tmax": tm, "hauteur": 520, "legende": leg}, key=key)


def vue_transport(plan, base, mcol, key):
    T = _df(plan, "transport")
    if T.empty:
        st.info(tr("Aucun transport dans ce plan."))
        return
    sites = _tri(T["Site"].astype(str).unique())
    c1, c2 = st.columns([3, 1])
    filtre = c1.multiselect(tr("Destinations"), sites, default=[], key=key + "_f",
                            placeholder=tr("Toutes les destinations")) if _ms_placeholder() else \
        c1.multiselect(tr("Destinations (vide = toutes)"), sites, default=[], key=key + "_f")
    retour = c2.checkbox(tr("Retours à vide"), value=True, key=key + "_r")
    if filtre:
        T = T[T["Site"].astype(str).isin(filtre)]
    vehs = sorted(T["Vehicle"].astype(str).unique(), key=lambda v: (v.rstrip("0123456789"), len(v), v))
    types = list(dict.fromkeys(v.rstrip("0123456789").rstrip("_") for v in vehs))
    groupes = []
    for i, ty in enumerate(types):
        enf = [v for v in vehs if v.rstrip("0123456789").rstrip("_") == ty]
        for j, v in enumerate(enf):
            groupes.append({"id": v, "content": v, "ordre": i * 1000 + j + 1, "niveau": 2})
        groupes.append({"id": "ty_" + ty, "content": "%s (%d)" % (ty, len(enf)), "classe": "niveau",
                        "ordre": i * 1000, "enfants": enf, "ouvert": True})
    items = _transport_items(T, lambda r: str(r.Vehicle), mcol, retour=retour)
    for ty in types:
        d = T[T["Vehicle"].astype(str).str.rstrip("0123456789").str.rstrip("_") == ty]
        items.append(_resume("ty_" + ty, d["Depart"].min(), d["ReturnAvailable"].max(), C_NIV["transport"],
                             ty, len(d)))
    mods = sorted(T["Module"].astype(str).unique())
    leg = [{"couleur": mcol[m], "texte": m} for m in mods] + \
          [{"couleur": "#eceff4", "bord": "#cfd6e0", "texte": tr("retour à vide")}]
    gantt({"titre": tr("Transport : voyages par véhicule ({n} voyages)", n=len(T)), "groupes": groupes,
           "items": items, "tmax": float(T["ReturnAvailable"].max()), "hauteur": 560, "legende": leg}, key=key)


def _ms_placeholder():
    try:
        import inspect
        return "placeholder" in inspect.signature(st.multiselect).parameters
    except Exception:  # noqa: BLE001
        return False


def vue_montage(plan, base, sp, key):
    A = _df(plan, "assembly")
    if A.empty:
        st.info(tr("Aucune activité de montage dans ce plan."))
        return
    B = _df(base, "assembly") if base is not None else pd.DataFrame()
    fin_b = {(str(r.Site), str(r.Activity)): r for r in B.itertuples()} if not B.empty else {}
    sites = _tri(A["Site"].astype(str).unique())
    TOUS = "__tous__"
    site = choix_memo(st.selectbox, tr("Site"), [TOUS] + sites, key + "_site",
                      format_func=lambda s: tr("Tous les sites") if s == TOUS else s)
    modes = sorted(A["Mode"].astype(str).unique()) if "Mode" in A else []
    cmode = {m: C_MODE.get(m, CAT[i % len(CAT)]) for i, m in enumerate(modes)}

    def item(r, g, i):
        k = (str(r.Site), str(r.Activity))
        tip = "<b>%s · %s</b> (%s)<br>%s → %s (%s %s)" % (r.Site, r.Activity, r.Mode, _f(r.Start), _f(r.Finish),
                                                          _f(r.Finish - r.Start), tr("périodes"))
        if "AssemblyCost" in A:
            tip += "<br>%s : %s" % (tr("coût"), _f(round(r.AssemblyCost, 0)))
        cls = ""
        if k in fin_b:
            gl = r.Finish - fin_b[k].Finish
            tip += "<br>%s : %s → %s · %s %+g" % (tr("plan de base"), _f(fin_b[k].Start), _f(fin_b[k].Finish),
                                                  tr("glissement"), gl)
            if gl > 0:
                cls = "retard"
        return {"id": "a%d" % i, "group": g, "start": float(r.Start), "end": float(r.Finish),
                "content": str(r.Activity), "couleur": cmode.get(str(r.Mode)), "classe": cls, "title": tip}

    groupes, items, reperes, fen = [], [], [], None
    if site == TOUS:
        for j, s in enumerate(sites):
            d = A[A["Site"].astype(str) == s].sort_values("Start")
            acts = list(dict.fromkeys(d["Activity"].astype(str)))
            enf = ["%s|%s" % (s, a) for a in acts]
            for n, a in enumerate(acts):
                groupes.append({"id": enf[n], "content": a, "ordre": j * 1000 + n + 1, "niveau": 2})
            fin = (plan.get("site_completion") or {}).get(s, d["Finish"].max())
            lab = s
            if s in sp.index and fin > sp.loc[s, "deadline"]:
                lab = "⛔ " + s
            groupes.append({"id": s, "content": lab, "classe": "niveau", "ordre": j * 1000, "enfants": enf,
                            "ouvert": False})
            it = _resume(s, d["Start"].min(), fin, C_NIV["montage"], tr("Montage {s}", s=s), len(d))
            if s in sp.index and fin > sp.loc[s, "deadline"]:
                it["classe"] += " retard"
            items.append(it)
            if s in sp.index:
                items.append(_echeance_item(s, sp.loc[s, "deadline"], s))
            for i, r in enumerate(d.itertuples()):
                items.append(item(r, "%s|%s" % (s, r.Activity), j * 1000 + i))
        titre = tr("Montage : activités par site (▸ pour déplier un site)")
    else:
        d = A[A["Site"].astype(str) == site].sort_values("Start")
        acts = list(dict.fromkeys(d["Activity"].astype(str)))
        groupes = [{"id": a, "content": a, "ordre": n} for n, a in enumerate(acts)]
        items = [item(r, str(r.Activity), i) for i, r in enumerate(d.itertuples())]
        if fin_b:
            for i, (k, r) in enumerate(fin_b.items()):
                if k[0] == site and k[1] in acts:
                    items.append({"id": "b%d" % i, "group": k[1], "start": float(r.Start), "end": float(r.Finish),
                                  "classe": "base", "title": "%s : %s → %s" % (tr("plan de base"), _f(r.Start),
                                                                               _f(r.Finish))})
        if site in sp.index:
            reperes.append({"t": float(sp.loc[site, "deadline"]), "label": tr("échéance {t}", t=_f(sp.loc[site, "deadline"])),
                            "couleur": "#e0452b"})
        fin = (plan.get("site_completion") or {}).get(site, d["Finish"].max())
        reperes.append({"t": float(fin), "label": tr("fin {t}", t=_f(fin)), "couleur": "#5f6368"})
        titre = tr("Montage du site {s} : une ligne par activité", s=site)
        fen = [float(d["Start"].min()) - 5, max(float(fin), float(sp.loc[site, "deadline"]) if site in sp.index else 0) + 8]
    tm = max([float(A["Finish"].max())] + [float(sp.loc[s, "deadline"]) for s in sites if s in sp.index])
    leg = [{"couleur": cmode[m], "texte": tr("mode {m}", m=m)} for m in modes]
    if fin_b:
        leg += [{"couleur": "rgba(140,140,140,.25)", "bord": "#8c8c8c", "texte": tr("plan de base (fantôme)")},
                {"couleur": "#1757ac", "bord": "#e0452b", "texte": tr("soulignée en rouge : finit après le plan de base")}]
    leg.append({"couleur": "#e0452b", "texte": tr("échéance")})
    gantt({"titre": titre, "groupes": groupes, "items": items, "tmax": tm, "hauteur": 600, "reperes": reperes,
           "legende": leg, "fenetre": fen}, key=key)


def onglet_gantt(plans, sp, cle_plan, L_PLAN):
    """Sélection du plan puis sous-onglets : vue d'ensemble, usine, transport, montage."""
    sc_, gr, pl = cle_plan
    plan = plans[cle_plan]
    base = plans.get(("BASE", gr, "base")) if (sc_, pl) != ("BASE", "base") else None
    if base is not None:
        comp = st.checkbox(tr("Afficher le plan de base en fantôme (comparaison)"), value=True, key="g_base")
        if not comp:
            base = None
    mcol = couleurs_modules(plan, base)
    sp_ = sp if sp is not None else pd.DataFrame()
    t = st.tabs([tr("Vue d'ensemble"), "🏭 " + tr("Usine"), "🚚 " + tr("Transport"), "🏗️ " + tr("Montage sur site")])
    with t[0]:
        vue_ensemble(plan, sp_, mcol, "g_ens")
    with t[1]:
        vue_usine(plan, base, mcol, "g_usi")
    with t[2]:
        vue_transport(plan, base, mcol, "g_tra")
    with t[3]:
        vue_montage(plan, base, sp_, "g_mon")
