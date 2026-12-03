"""Fonctions partagées par l'application et ses pages Streamlit."""

from collections.abc import Sequence
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT_DIR / "data" / "processed" / "master_data.csv"

MONTH_NAMES = [
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
]
JOURNEY_STEPS = (
    "Diagnostic régional",
    "Comparaison multi-régions",
    "Simulation & Pistes",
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
    figure.update_layout(
        font={
            "size": round(14 * scale),
            "family": family,
        }
    )
    return figure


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
        font-size: {body_size}px !important;
        line-height: {line_height} !important;
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


def render_accessibility_control() -> None:
    """Affiche le contrôle compact et applique ses préférences."""
    st.session_state.setdefault("a11y_font_scale", "Standard")
    st.session_state.setdefault(
        "a11y_font_family",
        "Sans-serif (moderne)",
    )

    _, control_column = st.columns([5, 1])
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
            `nuitées ÷ arrivées`. La simulation est un scénario indicatif, pas une
            prévision économétrique.
            """
        )


def render_journey_banner(active_step: int) -> None:
    """Affiche l'étape active du parcours analytique en trois pages."""
    if active_step not in range(1, len(JOURNEY_STEPS) + 1):
        raise ValueError(f"Étape de parcours invalide : {active_step}")

    with st.container(border=True):
        columns = st.columns(len(JOURNEY_STEPS))
        for step_number, (column, title) in enumerate(
            zip(columns, JOURNEY_STEPS),
            start=1,
        ):
            label = f"Étape {step_number}/3\n{title}"
            if step_number == active_step:
                column.info(f"**{label}**")
            else:
                column.caption(label)


def render_page_transition(target_page: str, label: str, description: str) -> None:
    """Ajoute un lien direct vers l'étape suivante du parcours."""
    with st.container(border=True):
        st.markdown(f"**Étape suivante :** {description}")
        st.page_link(target_page, label=label)
