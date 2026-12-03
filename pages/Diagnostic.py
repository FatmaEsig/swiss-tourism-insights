"""Exploration interactive des profils et de la fréquentation touristique suisse."""

from __future__ import annotations

from pathlib import Path
import re
import unicodedata

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.activities import render_activities_section
from src.business_reporting import (
    build_regional_business_report,
    render_capacity_demand,
    render_clientele_seasonality,
    render_executive_summary,
)
from src.dashboard_utils import (
    render_accessibility_control,
    render_journey_banner,
    render_page_transition,
    style_plotly_figure,
    sync_selected_region,
    sync_shared_year_range,
    update_shared_year_range,
)


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "master_data.csv"
MONTH_NAMES = [
    "Janvier",
    "Février",
    "Mars",
    "Avril",
    "Mai",
    "Juin",
    "Juillet",
    "Août",
    "Septembre",
    "Octobre",
    "Novembre",
    "Décembre",
]

# Centres indicatifs des régions : utilisés uniquement si le CSV ne fournit pas
# de coordonnées, jamais comme frontières administratives.
REGION_COORDINATES = {
    "suisse": (46.80, 8.23),
    "grisons": (46.70, 9.60),
    "suisse orientale": (47.35, 9.25),
    "region zurichoise": (47.38, 8.54),
    "lucerne lac des quatre cantons": (46.98, 8.25),
    "region baloise": (47.56, 7.59),
    "region beloise": (47.56, 7.59),
    "region berne": (46.95, 7.45),
    "jura trois lacs": (47.10, 7.05),
    "vaud": (46.62, 6.63),
    "geneve": (46.20, 6.14),
    "valais": (46.25, 7.55),
    "tessin": (46.15, 8.95),
    "fribourg": (46.80, 7.15),
    "region argovie et soleure": (47.40, 8.05),
}

REGION_LABELS = {
    "suisse": "Suisse",
    "grisons": "Grisons",
    "suisse orientale": "Suisse orientale",
    "region zurichoise": "Région zurichoise",
    "lucerne lac des quatre cantons": "Lucerne / Lac des Quatre Cantons",
    "region baloise": "Région bâloise",
    "region beloise": "Région bâloise",
    "region berne": "Région Berne",
    "jura trois lacs": "Jura & Trois-Lacs",
    "vaud": "Vaud",
    "geneve": "Genève",
    "valais": "Valais",
    "tessin": "Tessin",
    "fribourg": "Fribourg",
    "region argovie et soleure": "Région Argovie et Soleure",
}


def _normalise_text(value: object) -> str:
    """Uniformise accents, espaces et caractères de remplacement pour les clés."""
    if pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKD", str(value).casefold().replace("\ufffd", "e"))
    text = "".join(character for character in text if not unicodedata.combining(character))
    return re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).strip()


def _region_label(value: object) -> str:
    """Corrige les libellés connus uniquement pour leur affichage."""
    raw_label = "" if pd.isna(value) else str(value).strip()
    return REGION_LABELS.get(_normalise_text(raw_label), raw_label.replace("\ufffd", "e"))


def _find_column(columns: pd.Index, expected_name: str) -> str | None:
    """Retrouve une colonne même si ses accents ont été remplacés dans le CSV."""
    expected_key = _normalise_text(expected_name)
    return next(
        (str(column) for column in columns if _normalise_text(column) == expected_key),
        None,
    )


@st.cache_data(show_spinner=False)
def load_data() -> pd.DataFrame:
    """Charge le CSV, harmonise les types et conserve les données sources."""
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Fichier introuvable : {DATA_PATH}. "
            "Exécutez d'abord src/data_preparation.py."
        )

    data = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
    swiss_nights_column = _find_column(data.columns, "Suisse_Nuitées")
    if swiss_nights_column is None:
        raise ValueError("La colonne de nuitées suisses est absente du fichier maître.")
    data["Suisse_Nuitees"] = pd.to_numeric(
        data[swiss_nights_column], errors="coerce"
    )

    required_columns = {
        "Annee",
        "Mois_No",
        "Mois_Nom",
        "Region_Nom",
        "Typologie",
        "Atouts_Cles",
        "Arrivees",
        "Nuitees",
        "Taux_occupation_chambres_pct",
        "Latitude",
        "Longitude",
    }
    missing_columns = required_columns.difference(data.columns)
    if missing_columns:
        raise ValueError(
            "Colonnes obligatoires absentes du fichier maître : "
            + ", ".join(sorted(missing_columns))
        )

    numeric_columns = [
        "Annee",
        "Mois_No",
        "Arrivees",
        "Nuitees",
        "Suisse_Nuitees",
        "Taux_occupation_chambres_pct",
        "Latitude",
        "Longitude",
    ]
    for column in numeric_columns:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    for column in ("Region_Nom", "Mois_Nom", "Typologie", "Atouts_Cles"):
        data[column] = data[column].astype("string").str.strip()

    data["Etranger_Nuitees"] = (
        data["Nuitees"] - data["Suisse_Nuitees"]
    ).clip(lower=0)
    return data.dropna(subset=["Annee", "Mois_No", "Region_Nom"]).copy()


def select_period_rows(data: pd.DataFrame) -> pd.DataFrame:
    """Choisit les mois par année/région, avec repli annuel si aucun mois n'existe."""
    monthly = data[data["Mois_No"].between(1, 12)].copy()
    annual = data[data["Mois_No"].eq(0)].copy()
    if monthly.empty:
        return annual
    if annual.empty:
        return monthly

    monthly_keys = pd.MultiIndex.from_frame(
        monthly[["Annee", "Region_Nom"]].drop_duplicates()
    )
    annual_keys = pd.MultiIndex.from_frame(annual[["Annee", "Region_Nom"]])
    annual_fallback = annual.loc[~annual_keys.isin(monthly_keys)]
    return pd.concat([monthly, annual_fallback], ignore_index=True)


def _sum(values: pd.Series) -> float:
    """Somme sans transformer une série entièrement manquante en zéro."""
    return values.sum(min_count=1)


def _without_national_total(data: pd.DataFrame) -> pd.DataFrame:
    """Évite d'additionner le total Suisse avec ses régions détaillées."""
    is_national = data["Region_Nom"].map(_normalise_text).eq("suisse")
    if (~is_national).any():
        return data.loc[~is_national].copy()
    return data.copy()


def _aggregate_regions(data: pd.DataFrame) -> pd.DataFrame:
    """Agrège les indicateurs par région après sélection des lignes non redondantes."""
    regional_data = _without_national_total(data)
    if regional_data.empty:
        regional_data = data.copy()
    if regional_data.empty:
        return pd.DataFrame()

    aggregated = (
        regional_data.groupby("Region_Nom", as_index=False, dropna=False)
        .agg(
            Nuitees=("Nuitees", _sum),
            Arrivees=("Arrivees", _sum),
            Suisse_Nuitees=("Suisse_Nuitees", _sum),
            Etranger_Nuitees=("Etranger_Nuitees", _sum),
            Taux_occupation_chambres_pct=("Taux_occupation_chambres_pct", "mean"),
            Typologie=("Typologie", "first"),
            Atouts_Cles=("Atouts_Cles", "first"),
            Latitude=("Latitude", "first"),
            Longitude=("Longitude", "first"),
        )
    )

    fallback = aggregated["Region_Nom"].map(_normalise_text).map(REGION_COORDINATES)
    for index, coordinates in fallback.items():
        if pd.isna(aggregated.at[index, "Latitude"]) or pd.isna(
            aggregated.at[index, "Longitude"]
        ):
            if coordinates is not None:
                aggregated.at[index, "Latitude"] = coordinates[0]
                aggregated.at[index, "Longitude"] = coordinates[1]

    aggregated["Region_Affichee"] = aggregated["Region_Nom"].map(_region_label)
    return aggregated.dropna(subset=["Latitude", "Longitude", "Nuitees"])


def format_number(value: object) -> str:
    """Formate un nombre avec des espaces, selon les conventions françaises."""
    if pd.isna(value):
        return "—"
    return f"{float(value):,.0f}".replace(",", " ")


def render_sidebar(data: pd.DataFrame) -> tuple[tuple[int, int], list[str]]:
    """Affiche les filtres globaux et la provenance des données."""
    with st.sidebar:
        st.title("Filtres & Paramètres")
        years = sorted(data["Annee"].dropna().astype(int).unique().tolist())
        if not years:
            st.info("Aucune année disponible dans les données.")
            st.caption(
                "Source : Office fédéral de la statistique (OFS) – Statistique de "
                "l'hébergement touristique (HESTA). Données préparées et fusionnées "
                "par l'équipe projet."
            )
            st.stop()

        year_range = sync_shared_year_range(years)
        if year_range is None:
            st.stop()
        st.session_state["diagnostic_year_range"] = year_range
        year_range = st.slider(
            "Période",
            min_value=years[0],
            max_value=years[-1],
            step=1,
            key="diagnostic_year_range",
            on_change=update_shared_year_range,
            args=("diagnostic_year_range", years),
        )
        typologies = sorted(
            typology
            for typology in data["Typologie"].dropna().unique().tolist()
            if _normalise_text(typology) != "national reference"
        )
        selected_typologies = st.multiselect(
            "Typologie",
            options=typologies,
            default=typologies,
        )
        st.divider()
        st.caption(
            "Source : Office fédéral de la statistique (OFS) – Statistique de "
            "l'hébergement touristique (HESTA). Données préparées et fusionnées "
            "par l'équipe projet."
        )
    return year_range, selected_typologies


def _render_map(map_data: pd.DataFrame) -> tuple[object, bool]:
    """Dessine la carte et renvoie la région éventuellement sélectionnée."""
    if map_data.empty:
        st.info("Aucune région ne peut être positionnée sur la carte.")
        return None, False

    st.markdown("**Carte des nuitées et de l'occupation**")
    st.caption(
        "Objectif visé : situer les régions les plus fréquentées et repérer "
        "celles où l'occupation justifie un diagnostic plus approfondi."
    )
    st.markdown(
        "La taille des points représente le volume de nuitées ; leur couleur "
        "indique le taux moyen d'occupation des chambres."
    )
    has_occupancy = map_data["Taux_occupation_chambres_pct"].notna().any()
    figure = px.scatter_map(
        map_data,
        lat="Latitude",
        lon="Longitude",
        size="Nuitees",
        color="Taux_occupation_chambres_pct" if has_occupancy else None,
        color_continuous_scale="Cividis",
        size_max=38,
        zoom=6.4,
        center={"lat": 46.8, "lon": 8.2},
        map_style="carto-positron",
        hover_name="Region_Affichee",
        hover_data={
            "Nuitees": ":,.0f",
            "Arrivees": ":,.0f",
            "Suisse_Nuitees": ":,.0f",
            "Etranger_Nuitees": ":,.0f",
            "Taux_occupation_chambres_pct": ":.1f",
            "Typologie": True,
            "Latitude": False,
            "Longitude": False,
        },
        custom_data=["Region_Nom"],
        labels={
            "Nuitees": "Nuitées",
            "Arrivees": "Arrivées",
            "Suisse_Nuitees": "Nuitées – résidents suisses",
            "Etranger_Nuitees": "Nuitées – visiteurs étrangers",
            "Taux_occupation_chambres_pct": "Occupation des chambres (%)",
            "Typologie": "Typologie",
        },
    )
    figure.update_layout(
        height=500,
        margin={"r": 0, "t": 0, "l": 0, "b": 0},
        legend_title_text="",
    )
    if has_occupancy:
        figure.update_layout(coloraxis_colorbar_title="Occupation (%)")
    selection = st.plotly_chart(
        style_plotly_figure(figure),
        width="stretch",
        on_select="rerun",
        selection_mode="points",
        key="swiss_map",
    )

    selected_region = None
    points = getattr(getattr(selection, "selection", None), "points", [])
    if points:
        point = points[-1]
        custom_data = point.get("customdata")
        if isinstance(custom_data, (list, tuple)) and custom_data:
            selected_region = str(custom_data[0])
        elif point.get("point_index") is not None:
            point_index = int(point["point_index"])
            if 0 <= point_index < len(map_data):
                selected_region = str(map_data.iloc[point_index]["Region_Nom"])

    return selected_region, True


def _render_provenance(region_data: pd.DataFrame, period: str) -> None:
    """Compare les nuitées des résidents suisses et des visiteurs étrangers."""
    swiss_nights = region_data["Suisse_Nuitees"].sum(min_count=1)
    foreign_nights = region_data["Etranger_Nuitees"].sum(min_count=1)
    if pd.isna(swiss_nights) and pd.isna(foreign_nights):
        st.info("La provenance des nuitées n'est pas disponible pour cette région.")
        return

    values = [
        0.0 if pd.isna(swiss_nights) else float(swiss_nights),
        0.0 if pd.isna(foreign_nights) else float(foreign_nights),
    ]
    labels = ["Résidents suisses", "Visiteurs étrangers"]
    total = sum(values)
    percentages = [value / total * 100 if total else 0 for value in values]
    chart_data = pd.DataFrame(
        {
            "Origine": labels,
            "Nuitees": values,
            "Part_pct": percentages,
            "Texte": [
                f"{format_number(value)} ({percentage:.1f} %)"
                for value, percentage in zip(values, percentages)
            ],
        }
    )
    st.markdown(f"**Répartition des nuitées par origine — {period}**")
    st.caption(
        "Objectif visé : comprendre si la fréquentation de la région repose "
        "davantage sur les résidents suisses ou sur les visiteurs étrangers."
    )
    figure = px.bar(
        chart_data,
        x="Nuitees",
        y="Origine",
        color="Origine",
        orientation="h",
        text="Texte",
        custom_data=["Part_pct"],
        color_discrete_map={
            "Résidents suisses": "#0072B2",
            "Visiteurs étrangers": "#D55E00",
        },
        labels={"Nuitees": "Nuitées", "Origine": "", "Part_pct": "Part (%)"},
    )
    figure.update_traces(
        textposition="inside",
        insidetextanchor="middle",
        hovertemplate=(
            "%{y}<br>Nuitées : %{x:,.0f}<br>Part : %{customdata[0]:.1f} %"
            "<extra></extra>"
        ),
    )
    figure.update_layout(
        height=360,
        showlegend=False,
        xaxis={"tickformat": ",.0f", "title": "Nuitées sur la période"},
        yaxis={"categoryorder": "array", "categoryarray": labels[::-1]},
        margin={"t": 70, "b": 30},
    )
    st.plotly_chart(style_plotly_figure(figure), width="stretch")
    st.caption(
        "**Ce que montre ce graphique :** les volumes et la part de chaque "
        "clientèle dans les nuitées de la région sur la période choisie."
    )


def _render_seasonality(
    monthly_data: pd.DataFrame,
    selected_region: str,
    period: str,
) -> tuple[str | None, str | None]:
    """Compare la région à la moyenne mensuelle par région des autres régions filtrées."""
    regional_months = monthly_data[
        monthly_data["Region_Nom"].eq(selected_region)
    ]
    all_regions = _without_national_total(monthly_data)
    if regional_months.empty or all_regions.empty:
        st.info("Aucune donnée mensuelle suffisante pour comparer la saisonnalité.")
        return None, None

    st.markdown(f"**Profil saisonnier moyen — {period}**")
    st.caption(
        "Objectif visé : identifier les mois les plus forts et les plus faibles "
        "pour la région, puis les comparer au profil des autres régions."
    )
    regional_average = regional_months.groupby("Mois_No")["Nuitees"].mean()
    reference_regions = all_regions[
        all_regions["Region_Nom"].ne(selected_region)
    ]
    if reference_regions.empty:
        reference_regions = all_regions
        reference_label = "Moyenne de la région (par mois)"
    else:
        reference_label = "Moyenne des autres régions (par région)"
    region_month_totals = (
        reference_regions.groupby(
            ["Annee", "Mois_No", "Region_Nom"], as_index=False
        )["Nuitees"]
        .sum(min_count=1)
    )
    reference_average = region_month_totals.groupby("Mois_No")["Nuitees"].mean()
    months = list(range(1, 13))
    regional_values = regional_average.reindex(months)
    reference_values = reference_average.reindex(months)

    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=MONTH_NAMES,
            y=regional_values.tolist(),
            name=_region_label(selected_region),
            marker_color="#0072B2",
            hovertemplate="%{x}<br>Nuitées moyennes : %{y:,.0f}<extra></extra>",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=MONTH_NAMES,
            y=reference_values.tolist(),
            name=reference_label,
            mode="lines+markers",
            line={"color": "#D55E00", "dash": "dot", "width": 2},
            hovertemplate=(
                "%{x}<br>Nuitées moyennes par région : %{y:,.0f}<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        height=360,
        hovermode="x unified",
        yaxis={
            "tickformat": ",.0f",
            "title": "Nuitées moyennes par région et par mois",
        },
        xaxis={"categoryorder": "array", "categoryarray": MONTH_NAMES},
        legend_title_text="",
        margin={"t": 70, "b": 30},
    )
    st.plotly_chart(style_plotly_figure(figure), width="stretch")
    st.caption(
        "**Ce que montre ce graphique :** la barre est la moyenne des nuitées "
        "mensuelles de la région sélectionnée sur la période ; la ligne pointillée "
        "est la moyenne par région des nuitées mensuelles des autres régions "
        "filtrées. Les deux séries utilisent la même échelle."
    )

    available_months = regional_values.dropna()
    if available_months.empty:
        return None, None
    strongest_month = MONTH_NAMES[int(available_months.idxmax()) - 1]
    weakest_month = MONTH_NAMES[int(available_months.idxmin()) - 1]
    return strongest_month, weakest_month


def main() -> None:
    """Construit la page d'accueil orientée exploration et diagnostic régional."""
    render_accessibility_control()
    try:
        data = load_data()
    except (FileNotFoundError, ValueError) as error:
        st.error(str(error))
        st.stop()

    year_range, selected_typologies = render_sidebar(data)
    start_year, end_year = year_range
    period = str(start_year) if start_year == end_year else f"{start_year}–{end_year}"
    regional_typologies = data["Typologie"].map(_normalise_text).ne(
        "national reference"
    )
    filtered_data = data[
        data["Annee"].between(start_year, end_year)
        & data["Typologie"].isin(selected_typologies)
        & regional_typologies
    ].copy()

    render_journey_banner(1)
    st.title(f"Diagnostic régional — Période {period}")
    st.info(
        "**Public cible :** hôteliers, offices du tourisme et décideurs régionaux "
        "en Suisse.\n\n"
        "**Problématique :** comprendre les écarts de fréquentation et la "
        "saisonnalité, identifier les profils de clientèle et simuler des leviers "
        "d'attractivité pour les mois creux.\n\n"
        "**Objectifs du parcours :**\n"
        "- **Objectif 1 — Diagnostiquer une région :** mesurer nuitées, occupation "
        "et durée de séjour, puis examiner clientèle et atouts.\n"
        "- **Objectif 2 — Comparer des régions :** confronter saisonnalité et "
        "structure de clientèle.\n"
        "- **Objectif 3 — Simuler la basse saison :** repérer les quatre mois "
        "creux et estimer l'effet d'une hausse ciblée.\n"
        "- **Objectif 4 — S'inspirer :** croiser les atouts régionaux et documenter "
        "les sources, limites et l'usage de l'IA."
    )
    st.subheader("1. Vue d'ensemble et carte interactive")
    st.markdown(
        "**Objectif :** repérer les régions les plus fréquentées et les niveaux "
        "d'occupation, puis sélectionner une région pour approfondir son diagnostic."
    )

    if filtered_data.empty:
        st.info(
            "Aucune donnée ne correspond aux filtres. Sélectionnez au moins une "
            "typologie dans la barre latérale."
        )
        return

    period_rows = select_period_rows(filtered_data)
    regional_rows = _without_national_total(period_rows)
    national_rows = period_rows[
        period_rows["Region_Nom"].map(_normalise_text).eq("suisse")
    ]
    all_typologies = set(
        data.loc[regional_typologies, "Typologie"].dropna().tolist()
    )
    use_national_total = not national_rows.empty and (
        set(selected_typologies) == all_typologies
    )
    kpi_rows = (
        national_rows
        if use_national_total or regional_rows.empty
        else regional_rows
    )

    total_nights = kpi_rows["Nuitees"].sum(min_count=1)
    total_arrivals = kpi_rows["Arrivees"].sum(min_count=1)
    average_occupancy = kpi_rows["Taux_occupation_chambres_pct"].mean()
    average_stay = (
        total_nights / total_arrivals
        if pd.notna(total_nights) and pd.notna(total_arrivals) and total_arrivals > 0
        else float("nan")
    )
    kpi_columns = st.columns(3)
    kpi_columns[0].metric(
        "Total des nuitées (Période)",
        format_number(total_nights),
        help=(
            "Somme totale des nuitées hôtelières enregistrées sur la période et "
            "les typologies sélectionnées."
        ),
    )
    kpi_columns[1].metric(
        "Taux moyen d'occupation des chambres",
        f"{average_occupancy:.1f} %" if pd.notna(average_occupancy) else "—",
        help=(
            "Moyenne du taux d'occupation net/brut des chambres d'hôtel selon "
            "les données OFS."
        ),
    )
    kpi_columns[2].metric(
        "Durée moyenne de séjour (nuits / arrivée)",
        f"{average_stay:.1f} nuits" if pd.notna(average_stay) else "—",
        help=(
            "Rapport entre le nombre total de nuitées et le nombre total "
            "d'arrivées (estimation de la durée moyenne de séjour)."
        ),
    )

    map_data = _aggregate_regions(period_rows)
    available_regions = sorted(
        regional_rows["Region_Nom"].dropna().unique().tolist(),
        key=_region_label,
    )
    if not available_regions:
        available_regions = sorted(
            national_rows["Region_Nom"].dropna().unique().tolist(),
            key=_region_label,
        )
    region_to_display = {region: _region_label(region) for region in available_regions}
    display_to_region = {
        display: region for region, display in region_to_display.items()
    }

    if not available_regions:
        st.info("Aucune région disponible pour l'exploration détaillée.")
        return

    default_region = available_regions[0]
    selected_shared_region = sync_selected_region(
        available_regions,
        fallback=st.session_state.get("active_region", default_region),
    )
    if selected_shared_region is None:
        st.info("Aucune région disponible pour l'exploration détaillée.")
        return
    st.session_state["active_region"] = selected_shared_region
    if (
        "region_selector" not in st.session_state
        or st.session_state.get("_diagnostic_shared_region")
        != selected_shared_region
    ):
        st.session_state["region_selector"] = region_to_display[
            selected_shared_region
        ]

    previous_selector = st.session_state.get("_last_region_selector")
    selector_value = st.session_state.get("region_selector")
    selector_changed = (
        previous_selector is not None
        and selector_value != previous_selector
        and selector_value in display_to_region
    )
    if selector_changed:
        selected_region = sync_selected_region(
            available_regions,
            candidate=display_to_region[selector_value],
            fallback=default_region,
        )
        st.session_state["active_region"] = selected_region

    clicked_region, map_rendered = _render_map(map_data)
    previous_map_selection = st.session_state.get("_last_map_selection")
    if (
        map_rendered
        and clicked_region in available_regions
        and clicked_region != previous_map_selection
        and not selector_changed
    ):
        st.session_state["active_region"] = clicked_region
        st.session_state["region_selector"] = region_to_display[clicked_region]
        sync_selected_region(available_regions, candidate=clicked_region)
    if clicked_region is not None:
        st.session_state["_last_map_selection"] = clicked_region

    if map_data.empty:
        st.caption("Aucune donnée cartographique exploitable pour cette sélection.")
    else:
        st.caption(
            f"{len(map_data)} région(s) affichée(s). Les positions sont des centres "
            "indicatifs ; pour les régions sans coordonnées dans le CSV, le point "
            "cartographique est estimé et ne représente pas une frontière."
        )

    active_region = st.selectbox(
        "Région sélectionnée pour l'analyse détaillée :",
        options=list(display_to_region),
        key="region_selector",
    )
    selected_region = sync_selected_region(
        available_regions,
        candidate=display_to_region[active_region],
        fallback=default_region,
    )
    if selected_region is None:
        st.info("Aucune région disponible pour l'exploration détaillée.")
        return
    st.session_state["active_region"] = selected_region
    st.session_state["_diagnostic_shared_region"] = selected_region
    st.session_state["_last_region_selector"] = active_region

    st.divider()
    st.subheader(f"2. Diagnostic détaillé — {_region_label(selected_region)}")
    region_data = period_rows[
        period_rows["Region_Nom"].eq(selected_region)
    ].copy()
    if region_data.empty:
        st.info("Aucune donnée détaillée disponible pour cette région.")
        return

    typology_values = region_data["Typologie"].dropna()
    profile_values = region_data["Atouts_Cles"].dropna()
    typology = str(typology_values.iloc[0]) if not typology_values.empty else "Non renseignée"
    strengths = (
        str(profile_values.iloc[0])
        if not profile_values.empty
        else "Aucun atout clé n'est renseigné pour cette région."
    )
    st.markdown(
        f"**Typologie :** {typology}  \n"
        f"**Atouts clés :** {strengths}"
    )
    render_activities_section(selected_region, _region_label(selected_region))
    business_report = build_regional_business_report(region_data, selected_region)

    region_nights = region_data["Nuitees"].sum(min_count=1)
    region_arrivals = region_data["Arrivees"].sum(min_count=1)
    region_foreign_nights = region_data["Etranger_Nuitees"].sum(min_count=1)
    foreign_share = (
        region_foreign_nights / region_nights * 100
        if pd.notna(region_foreign_nights)
        and pd.notna(region_nights)
        and region_nights > 0
        else float("nan")
    )
    region_stay = (
        region_nights / region_arrivals
        if pd.notna(region_nights)
        and pd.notna(region_arrivals)
        and region_arrivals > 0
        else float("nan")
    )
    detail_kpis = st.columns(3)
    detail_kpis[0].metric(
        "Nuitées de la région",
        format_number(region_nights),
        help=f"Somme des nuitées de {_region_label(selected_region)} sur la période.",
    )
    detail_kpis[1].metric(
        "Part des visiteurs étrangers",
        f"{foreign_share:.1f} %" if pd.notna(foreign_share) else "—",
        help="Nuitées étrangères ÷ nuitées totales × 100.",
    )
    detail_kpis[2].metric(
        "Durée moyenne de séjour",
        f"{region_stay:.1f} nuits" if pd.notna(region_stay) else "—",
        help="Nuitées de la région ÷ arrivées de la région.",
    )
    render_capacity_demand(business_report)

    monthly_data = period_rows[
        period_rows["Mois_No"].between(1, 12)
        & period_rows["Nuitees"].notna()
    ].copy()
    left_column, right_column = st.columns(2)
    with left_column:
        _render_provenance(region_data, period)
    with right_column:
        strongest_month, weakest_month = _render_seasonality(
            monthly_data,
            selected_region,
            period,
        )
    render_clientele_seasonality(business_report)

    if pd.notna(foreign_share):
        if foreign_share > 50:
            audience_reading = (
                f"La clientèle étrangère est majoritaire ({foreign_share:.1f} % "
                "des nuitées)"
            )
        elif foreign_share < 50:
            audience_reading = (
                f"La clientèle suisse est majoritaire "
                f"({100 - foreign_share:.1f} % des nuitées)"
            )
        else:
            audience_reading = (
                "Les nuitées sont réparties à parts égales entre les clientèles"
            )
    else:
        audience_reading = (
            "La répartition des clientèles n'est pas calculable avec les données "
            "disponibles"
        )

    seasonality_reading = (
        f"Le mois le plus fréquenté est {strongest_month} et le moins fréquenté "
        f"est {weakest_month}."
        if strongest_month and weakest_month
        else "Les données mensuelles ne permettent pas d'identifier les mois extrêmes."
    )
    if pd.notna(foreign_share) and foreign_share > 50:
        action = (
            "Tester des offres destinées aussi à la clientèle suisse pendant les "
            "mois faibles, en valorisant les atouts locaux."
        )
    else:
        action = (
            "Tester des offres ciblées sur des clientèles étrangères pendant les "
            "mois faibles, en s'appuyant sur les atouts locaux."
        )
    st.info(
        f"**💡 Analyse & Piste d'action**  \n{audience_reading}. "
        f"{seasonality_reading} **Piste :** {action}"
    )
    render_executive_summary(
        business_report,
        _region_label(selected_region),
        period,
    )
    render_page_transition(
        "pages/Analyse.py",
        "2. Comparaison multi-régions",
        "Comparez cette région avec d'autres profils suisses.",
    )


if __name__ == "__main__":
    main()
