# -*- coding: utf-8 -*-
"""Mode sombre : thème Streamlit, graphiques plotly et éléments HTML de l'outil.

Le thème de base de Streamlit est une option du serveur, partagée par toutes les sessions : le mode sombre
est donc appliqué par une feuille de style propre à la session (aucun effet sur les autres utilisateurs). Les graphiques plotly sont adaptés au moment de
l'affichage (fond transparent, texte clair) ; les cartes HTML de l'outil reçoivent des couleurs sombres.
"""
import streamlit as st

CSS_SOMBRE = """
<style>
:root{--ad-bg:#0e1117;--ad-bg2:#1a1d24;--ad-carte:#1e2129;--ad-bord:#353a45;--ad-txt:#e6e4e1;--ad-txt2:#b3b0ad}
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],.main{background:var(--ad-bg) !important;color:var(--ad-txt) !important}
[data-testid="stHeader"]{background:var(--ad-bg) !important}
[data-testid="stSidebar"],[data-testid="stSidebar"] > div{background:var(--ad-bg2) !important}
.stApp p,.stApp li,.stApp label,.stApp span,.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp h6,
.stApp [data-testid="stMarkdownContainer"],.stApp [data-testid="stCaptionContainer"],.stApp [data-testid="stMetricValue"],
.stApp [data-testid="stMetricLabel"],.stApp [data-testid="stWidgetLabel"]{color:var(--ad-txt) !important}
.stApp [data-testid="stCaptionContainer"] p{color:var(--ad-txt2) !important}
.stApp input,.stApp textarea,.stApp [data-baseweb="select"] > div,.stApp [data-baseweb="input"],.stApp [data-baseweb="base-input"],
.stApp [data-testid="stNumberInputContainer"],.stApp [data-testid="stFileUploaderDropzone"]{background:var(--ad-carte) !important;color:var(--ad-txt) !important;border-color:var(--ad-bord) !important}
[data-baseweb="popover"] ul,[data-baseweb="popover"] li,[data-baseweb="menu"],[data-testid="stPopoverBody"]{background:var(--ad-carte) !important;color:var(--ad-txt) !important}
.stApp button[kind="secondary"],.stApp [data-testid="stBaseButton-secondary"],.stApp [data-testid="baseButton-secondary"],
.stApp [data-testid="stPopover"] button,.stApp [data-testid="stDownloadButton"] button{background:var(--ad-carte) !important;color:var(--ad-txt) !important;border-color:var(--ad-bord) !important}
.stApp [data-testid="stExpander"] details,.stApp [data-testid="stExpander"] summary{background:var(--ad-bg2) !important;border-color:var(--ad-bord) !important}
.stApp div[data-testid="stVerticalBlockBorderWrapper"]{background:transparent !important;border-color:var(--ad-bord) !important;box-shadow:none !important}
.stApp [data-baseweb="tab-list"]{background:transparent !important}
.stApp code{background:#262a33 !important;color:#f3f2f1 !important}
.stApp [data-testid="stTable"] table,.stApp [data-testid="stTable"] th,.stApp [data-testid="stTable"] td{color:var(--ad-txt) !important;border-color:var(--ad-bord) !important}
.tb-kpi,.ad-lp-box,.ad-card{background:var(--ad-carte) !important;border-color:var(--ad-bord) !important}
.tb-kpi .val,.tb-kpi .lab,.ad-card-t,.ad-lp-box b,.gd-e.cour{color:#f3f2f1 !important}
.tb-kpi .dl,.tb-filtre,.tb-sect,.ad-section,.ad-foot,.gd-e{color:var(--ad-txt2) !important}
.tb-filtre b{color:#f3f2f1 !important}
.ad-lp-sub{background:#262a33 !important;color:#f3f2f1}
.ad-badge{background:#353a45 !important;color:#e6e4e1 !important}
.ad-vide{background:#1a1d24 !important;color:#b3b0ad !important}
.stApp div[class*="st-key-tbg_"] button[kind] p{color:#e6e4e1 !important}
.stApp div[class*="st-key-tbl_"] button[kind] p{color:#6cb4f0 !important}
.stApp div[class*="st-key-tbl_"][class*="__ouvert"] button[kind]{background:#1b2b40 !important}
.gd-boite{background:#1b2b40 !important;color:#e1dfdd}
.gd-e:before,.gd-e:after{background:var(--ad-bord)}
</style>
"""


_SOMBRES = {"#252423", "#201f1e", "#323130", "#000", "#000000", "black", "#3b3a39", "#111", "#222"}


def _adapter(fig):
    try:
        fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font_color="#e1dfdd", title_font_color="#f3f2f1", legend_font_color="#e1dfdd",
                          hoverlabel=dict(bgcolor="#252423", font_color="#f3f2f1"))
        fig.update_xaxes(gridcolor="#353a45", linecolor="#4a4f5a", zerolinecolor="#4a4f5a")
        fig.update_yaxes(gridcolor="#353a45", linecolor="#4a4f5a", zerolinecolor="#4a4f5a")
        for tr_ in fig.data:  # traits et marqueurs presque noirs (échéances, repères) -> gris clair
            for att in ("marker", "line"):
                o = getattr(tr_, att, None)
                c = getattr(o, "color", None) if o is not None else None
                if isinstance(c, str) and c.lower() in _SOMBRES:
                    o.color = "#d0cecb"
    except Exception:  # noqa: BLE001
        pass
    return fig


def _installer_plotly():
    from streamlit.delta_generator import DeltaGenerator
    if getattr(DeltaGenerator.plotly_chart, "_ad_theme", False):
        return
    orig = DeltaGenerator.plotly_chart

    def plotly_chart(self, figure_or_data, *a, **k):
        if st.session_state.get("sombre") and hasattr(figure_or_data, "update_layout"):
            import copy
            figure_or_data = _adapter(copy.deepcopy(figure_or_data))
        return orig(self, figure_or_data, *a, **k)

    plotly_chart._ad_theme = True
    DeltaGenerator.plotly_chart = plotly_chart
    st.plotly_chart = lambda *a, **k: plotly_chart(st._main, *a, **k)


def appliquer(sombre):
    _installer_plotly()
    if sombre:
        st.markdown(CSS_SOMBRE, unsafe_allow_html=True)
