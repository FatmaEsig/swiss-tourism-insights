"""Fonctions partagées par l'application et ses pages Streamlit."""

import base64
from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT_DIR / "data" / "processed" / "master_data.csv"
LOGO_DIR = ROOT_DIR / "assets"

MONTH_NAMES = [
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
]

# Une couleur garde le même sens sur toutes les pages (daltonisme : Okabe-Ito).
COLOR_SWISS = "#0072B2"
COLOR_FOREIGN = "#D55E00"
COLOR_REGION = "#8A63D2"
COLOR_SELECTION = "#D3222A"  # filtres sélectionnés (rouge du logo)

# Espace libre en haut des graphiques pour la barre d'outils Plotly, qui
# apparaît au survol et ne doit pas recouvrir la légende.
TOOLBAR_MARGIN = 45

# Saisons météorologiques : premier et dernier mois (0 = janvier), nom, teinte.
# Ni bleu, ni orange, ni violet : ces couleurs ont déjà un sens dans l'application.
SEASONS = (
    (0, 1, "Hiver", "rgba(128, 136, 144, 0.18)"),
    (2, 4, "Printemps", "rgba(90, 170, 90, 0.13)"),
    (5, 7, "Été", "rgba(235, 200, 40, 0.17)"),
    (8, 10, "Automne", "rgba(150, 100, 60, 0.14)"),
    (11, 11, "Hiver", "rgba(128, 136, 144, 0.18)"),
)

REQUIRED_COLUMNS = {
    "Annee", "Mois_No", "Mois_Nom", "Region_Nom", "Arrivees", "Nuitees",
    "Suisse_Nuitées", "Taux_occupation_chambres_pct", "Latitude", "Longitude",
}

A11Y_FONT_SCALES = {
    "Standard": 1.0,
    "Confort": 1.15,
    "Grande": 1.3,
}
A11Y_FONT_FAMILIES = {
    "Sans-serif (moderne)": (
        "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    ),
    "Lecture aérée / Empattements": "Georgia, 'Times New Roman', serif",
}


@st.cache_data
def load_data() -> pd.DataFrame:
    """Charge le fichier maître et normalise les colonnes numériques."""
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Le fichier de données est introuvable : {DATA_PATH}. "
            "Exécutez d'abord src/data_preparation.py."
        )
    data = pd.read_csv(DATA_PATH)
    missing_columns = REQUIRED_COLUMNS.difference(data.columns)
    if missing_columns:
        raise ValueError(
            "Colonnes obligatoires absentes du fichier maître : "
            + ", ".join(sorted(missing_columns))
        )
    for column in (
        "Annee", "Mois_No", "Arrivees", "Nuitees", "Suisse_Nuitées",
        "Taux_occupation_chambres_pct", "Latitude", "Longitude",
    ):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data["Region_Nom"] = data["Region_Nom"].astype("string").str.strip()
    data["Mois_Nom"] = data["Mois_Nom"].astype("string").str.strip()
    return data.dropna(subset=["Annee", "Mois_No", "Region_Nom"]).copy()


def annual_rows(data: pd.DataFrame) -> pd.DataFrame:
    """Retourne les lignes annuelles sans additionner les lignes mensuelles."""
    annual = data[data["Mois_No"] == 0].copy()
    return annual if not annual.empty else data[data["Mois_No"].between(1, 12)].copy()


def analysis_rows(data: pd.DataFrame) -> pd.DataFrame:
    """Évite de compter l'agrégat Suisse avec les régions détaillées."""
    rows = annual_rows(data)
    regional_rows = rows[rows["Region_Nom"] != "Suisse"].copy()
    return regional_rows if not regional_rows.empty else rows


def filter_context(data: pd.DataFrame) -> str:
    """Construit un résumé des filtres pour les titres."""
    years = sorted(data["Annee"].dropna().astype(int).unique().tolist())
    regions = data["Region_Nom"].dropna().nunique()
    if not years:
        return "aucune donnée"
    period = str(years[0]) if len(years) == 1 else f"{years[0]}–{years[-1]}"
    return f"{period} · {regions} région(s) sélectionnée(s)"


def format_number(value: float) -> str:
    """Formate un nombre avec des espaces, lisibles en français."""
    return f"{value:,.0f}".replace(",", " ")


def sync_selected_region(
    available_regions: Sequence[str],
    candidate: str | None = None,
    fallback: str | None = None,
) -> str | None:
    """Conserve une région partagée valide ou choisit un repli disponible."""
    options = list(dict.fromkeys(available_regions))
    current = st.session_state.get("selected_region")
    selected = next(
        (
            region
            for region in (candidate, current, fallback, *options)
            if region in options
        ),
        None,
    )
    if selected is None:
        st.session_state.pop("selected_region", None)
    else:
        st.session_state["selected_region"] = selected
    return selected


def sync_shared_year_range(
    available_years: Sequence[int],
    candidate: object | None = None,
) -> tuple[int, int] | None:
    """Valide et partage une période comprise dans les années disponibles."""
    years = sorted({int(year) for year in available_years})
    if not years:
        st.session_state.pop("shared_year_range", None)
        return None

    raw_range = candidate
    if not isinstance(raw_range, (tuple, list)) or len(raw_range) != 2:
        raw_range = st.session_state.get("shared_year_range")
    if not isinstance(raw_range, (tuple, list)) or len(raw_range) != 2:
        selected_range = (years[0], years[-1])
    else:
        try:
            start_year, end_year = (int(year) for year in raw_range)
        except (TypeError, ValueError):
            selected_range = (years[0], years[-1])
        else:
            start_year, end_year = sorted((start_year, end_year))
            selected_range = (
                max(years[0], min(start_year, years[-1])),
                max(years[0], min(end_year, years[-1])),
            )

    st.session_state["shared_year_range"] = selected_range
    return selected_range


def update_shared_year_range(
    widget_key: str,
    available_years: Sequence[int],
) -> None:
    """Enregistre la période choisie par un curseur de page."""
    sync_shared_year_range(
        available_years,
        candidate=st.session_state.get(widget_key),
    )


def _accessibility_preferences() -> tuple[float, str, float]:
    """Retourne l'échelle, la police et l'interligne choisis."""
    scale = A11Y_FONT_SCALES.get(
        st.session_state.get("a11y_font_scale"),
        A11Y_FONT_SCALES["Standard"],
    )
    family = A11Y_FONT_FAMILIES.get(
        st.session_state.get("a11y_font_family"),
        A11Y_FONT_FAMILIES["Sans-serif (moderne)"],
    )
    line_height = 1.7 if st.session_state.get("a11y_font_family") == (
        "Lecture aérée / Empattements"
    ) else 1.5
    return scale, family, line_height


def style_plotly_figure(figure: go.Figure) -> go.Figure:
    """Adapte la police Plotly aux préférences d'accessibilité."""
    scale, family, _ = _accessibility_preferences()
    font = {
        "size": round(14 * scale),
        "family": family,
        "color": "#D5D8DE" if st.context.theme.type == "dark" else "#40434F",
    }
    figure.update_layout(
        font=font,
        legend_font=font,
        legend_title_font=font,
        coloraxis_colorbar_tickfont=font,
        coloraxis_colorbar_title_font=font,
        separators=". ",
    )
    figure.update_xaxes(tickfont=font, title_font=font)
    figure.update_yaxes(tickfont=font, title_font=font)
    return figure


def add_season_bands(figure: go.Figure) -> None:
    """Colore le fond d'un graphique mensuel selon les saisons.

    Les teintes sont très claires et chaque saison est nommée : l'information ne
    dépend pas de la couleur. Décembre a la même teinte que janvier et février.
    """
    for start, end, name, color in SEASONS:
        figure.add_vrect(
            x0=start - 0.5,
            x1=end + 0.5,
            fillcolor=color,
            layer="below",
            line_width=0,
        )
        if end > start:
            figure.add_annotation(
                x=(start + end) / 2,
                y=1,
                yref="paper",
                yanchor="bottom",
                text=name,
                showarrow=False,
                font_size=12,
            )
    figure.update_xaxes(range=[-0.5, 11.5])


def render_chart_title(title: str, explanation: str) -> None:
    """Affiche un titre court ; l'explication apparaît au survol du « ? »."""
    st.markdown(f"**{title}**", help=explanation)


def apply_accessibility_styles(fig: go.Figure | None = None) -> None:
    """Applique les styles de lecture au contenu et à une figure éventuelle."""
    scale, family, line_height = _accessibility_preferences()
    if fig is not None:
        style_plotly_figure(fig)

    body_size = round(16 * scale)
    caption_size = round(14 * scale)
    metric_size = round(30 * scale)
    css = f"""
    <style>
    [data-testid="stAppViewContainer"] .stMarkdown p,
    [data-testid="stAppViewContainer"] .stMarkdown li,
    [data-testid="stAppViewContainer"] .stMarkdown td,
    [data-testid="stAppViewContainer"] .stMarkdown th,
    [data-testid="stAppViewContainer"] [data-testid="stWidgetLabel"],
    [data-testid="stAppViewContainer"] [data-testid="stSelectbox"] [data-baseweb="select"] *,
    [data-testid="stAppViewContainer"] [data-testid="stMultiSelect"] [data-baseweb="select"] *,
    [data-testid="stAppViewContainer"] [data-testid="stDataFrame"] [role="gridcell"],
    [data-testid="stAppViewContainer"] [data-testid="stDataFrame"] [role="columnheader"] {{
        font-family: {family} !important;
        font-size: {body_size}px !important;
        line-height: {line_height} !important;
    }}
    [data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"] {{
        font-family: {family} !important;
        color: inherit !important;
        opacity: 0.85 !important;
        font-size: {caption_size}px !important;
        line-height: {line_height} !important;
    }}
    [data-testid="stAppViewContainer"] h1 {{
        font-family: {family} !important;
        font-size: {round(32 * scale)}px !important;
        line-height: {line_height} !important;
    }}
    [data-testid="stAppViewContainer"] h2 {{
        font-family: {family} !important;
        font-size: {round(24 * scale)}px !important;
        line-height: {line_height} !important;
    }}
    [data-testid="stAppViewContainer"] h3 {{
        font-family: {family} !important;
        font-size: {round(20 * scale)}px !important;
        line-height: {line_height} !important;
    }}
    [data-testid="stAppViewContainer"] [data-testid="stMetricValue"] {{
        font-family: {family} !important;
        font-size: {metric_size}px !important;
        line-height: {line_height} !important;
    }}
    [data-testid="stAppViewContainer"] [data-testid="stTable"] th,
    [data-testid="stAppViewContainer"] [data-testid="stTable"] td {{
        font-family: {family} !important;
        color: inherit !important;
        font-size: {body_size}px !important;
        line-height: {line_height} !important;
    }}
    /* Filtres : nom complet (sur deux lignes si besoin) et rouge du logo,
       lisible avec du texte blanc en mode clair comme en mode sombre. */
    [data-testid="stMultiSelect"] [role="group"],
    [data-testid="stMultiSelect"] [data-testid="stMultiSelectTagsContainer"] {{
        max-height: none !important;
    }}
    [data-testid="stMultiSelect"] [data-tag] {{
        max-width: 100% !important;
        height: auto !important;
        min-height: 28px !important;
        padding-top: 3px !important;
        padding-bottom: 3px !important;
        line-height: 1.25 !important;
        background-color: {COLOR_SELECTION} !important;
        color: #FFFFFF !important;
    }}
    [data-testid="stMultiSelect"] [data-tag] > span[title] {{
        max-width: none !important;
        overflow: visible !important;
        white-space: normal !important;
    }}
    [data-testid="stTable"] thead th,
    [data-testid="stTable"] thead th * {{
        font-weight: 700 !important;
    }}
    [data-testid="stTable"] thead th {{
        background-color: rgba(128, 136, 144, 0.18) !important;
    }}
    .st-key-inspiration tbody tr:first-child > * {{
        background-color: {COLOR_REGION}2E !important;
    }}
    .st-key-inspiration tbody tr:first-child th *,
    .st-key-inspiration tbody td:nth-of-type(1) * {{
        font-weight: 700 !important;
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def _logo_image(dark_mode: bool) -> str:
    """Prépare le logo pour la page, avec un mât clair en mode sombre."""
    path = LOGO_DIR / ("logo_sombre.png" if dark_mode else "logo.png")
    if not path.exists():
        return ""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return (
        f'<img src="data:image/png;base64,{encoded}" alt="" '
        'style="height:100px;width:auto;flex-shrink:0">'
    )


def _render_app_header() -> None:
    """Affiche le logo et le nom de l'application."""
    scale, family, _ = _accessibility_preferences()
    st.markdown(
        '<div style="display:flex;align-items:center;gap:1.25rem">'
        f"{_logo_image(st.context.theme.type == 'dark')}"
        f'<div style="font-family:{family.replace(chr(34), chr(39))};line-height:1.25">'
        f'<div style="font-size:{round(30 * scale)}px;font-weight:700">'
        "Swiss Tourism Insights</div>"
        f'<div style="font-size:{round(17 * scale)}px">'
        "Comprendre la fréquentation des hôtels en Suisse</div>"
        "</div></div>",
        unsafe_allow_html=True,
    )


def render_accessibility_control() -> None:
    """Affiche le contrôle compact et applique ses préférences."""
    st.session_state.setdefault("a11y_font_scale", "Standard")
    st.session_state.setdefault(
        "a11y_font_family",
        "Sans-serif (moderne)",
    )

    title_column, control_column = st.columns([3, 1], vertical_alignment="center")
    with title_column:
        _render_app_header()
    with control_column:
        with st.popover(":material/accessibility: Accessibilité"):
            st.selectbox(
                "Taille du texte",
                options=tuple(A11Y_FONT_SCALES),
                key="a11y_font_scale",
            )
            st.selectbox(
                "Police de lecture",
                options=tuple(A11Y_FONT_FAMILIES),
                key="a11y_font_family",
            )
    apply_accessibility_styles()


def render_source_note() -> None:
    """Affiche la source et les transformations réalisées."""
    with st.expander("Source des données et méthode", expanded=False):
        st.markdown(
            """
            **Source :** Office fédéral de la statistique (OFS), statistiques de
            l'hôtellerie suisse. Fichiers bruts :
            `data/raw/OFS_offre_demande.xlsx` et `data/raw/OFS_provenance.xlsx`.

            **Préparation :** en-têtes Excel aplatis, cellules fusionnées propagées,
            puis fusion des deux fichiers sur l'année, le mois et la région.
            Résultat : `data/processed/master_data.csv`.

            **Définitions :** une *nuitée* est une nuit passée dans un hébergement ;
            une *arrivée* est le début d'un séjour ; la durée moyenne est
            `nuitées ÷ arrivées`.
            """
        )


def render_page_transition(target_page: str, label: str) -> None:
    """Ajoute un lien direct vers l'étape suivante du parcours."""
    with st.container(border=True):
        st.page_link(target_page, label=label, icon=":material/arrow_forward:")
