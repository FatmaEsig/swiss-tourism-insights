"""Exploration interactive des profils et de la fréquentation touristique suisse."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unicodedata

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.colors import sample_colorscale
import streamlit as st

from src.activities import render_activities_section
from src.business_reporting import (
    build_regional_business_report,
    render_capacity_demand,
    render_clientele_seasonality,
    render_executive_summary,
)
from src.dashboard_utils import (
    COLOR_FOREIGN,
    COLOR_REGION,
    COLOR_SWISS,
    TOOLBAR_MARGIN,
    add_season_bands,
    render_accessibility_control,
    render_chart_title,
    render_journey_banner,
    render_page_transition,
    style_plotly_figure,
    sync_selected_region,
    sync_shared_year_range,
    update_shared_year_range,
)


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "master_data.csv"
MAP_SIZE_MAX = 46
COLOR_OTHERS = "#A3A9B2"
COUNTRIES_SHOWN = 8
# Noms de colonnes du CSV qui ne donnent pas directement un nom de pays correct.
COUNTRY_LABELS = {
    "Royaume_Uni": "Royaume-Uni",
    "Pays_Bas": "Pays-Bas",
    "États_Unis": "États-Unis",
    "Corée__Sud": "Corée du Sud",
    "Autres_Asie_de_l_Est": "Autres pays d'Asie de l'Est",
    "Autres_Afrique_du_Nord": "Autres pays d'Afrique du Nord",
}
# Polices fournies par le fond de carte Carto : une autre ne s'afficherait pas.
MAP_LABEL_FONT = (
    "Montserrat SemiBold, Open Sans Bold, Noto Sans Regular, Noto Sans CJK JP Regular"
)
BORDER_PATH = Path(__file__).resolve().parents[1] / "data" / "geo" / "suisse.geojson"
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
        return "n. d."
    return f"{float(value):,.0f}".replace(",", " ")


def render_sidebar(data: pd.DataFrame) -> tuple[tuple[int, int], list[str]]:
    """Affiche les filtres globaux et la provenance des données."""
    with st.sidebar:
        st.subheader("Filtres")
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


@st.cache_data(show_spinner=False)
def _map_layers() -> list[dict[str, object]]:
    """Voile gris sur les pays voisins et contour qui fait ressortir la Suisse."""
    if not BORDER_PATH.exists():
        return []
    border = json.loads(BORDER_PATH.read_text(encoding="utf-8"))
    swiss_ring = border["geometry"]["coordinates"][0]
    around = [[-25, 30], [45, 30], [45, 65], [-25, 65], [-25, 30]]
    neighbours = {
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "Polygon", "coordinates": [around, swiss_ring]},
    }
    return [
        {
            "sourcetype": "geojson",
            "source": neighbours,
            "type": "fill",
            "color": "#E3E5E8",
            "opacity": 0.8,
            "below": "traces",
        },
        {
            "sourcetype": "geojson",
            "source": border,
            "type": "line",
            "color": "#5F6670",
            "line": {"width": 1.5},
            "below": "traces",
        },
    ]


def _short_number(value: float) -> str:
    """Abrège un nombre pour une étiquette : 57M, 5.5M ou 620k."""
    if value >= 9_950_000:
        return f"{value / 1_000_000:.0f}M"
    if value >= 999_500:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.0f}k"
    return f"{value:.0f}"


def _label_color(occupancy: float, lowest: float, highest: float) -> str:
    """Choisit un texte noir ou blanc selon la couleur Cividis du rond."""
    if pd.isna(occupancy):
        return "#FFFFFF"
    position = (occupancy - lowest) / (highest - lowest) if highest > lowest else 0.5
    rgb = sample_colorscale("Cividis", [position], colortype="tuple")[0]
    linear = [
        channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in rgb
    ]
    luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    return "#111111" if luminance > 0.179 else "#FFFFFF"


def _add_map_labels(figure: go.Figure, map_data: pd.DataFrame) -> None:
    """Écrit les nuitées dans les ronds, ou dessous si le rond est trop petit.

    Les étiquettes sont des traces à part : le clic et le survol des ronds
    restent inchangés.
    """
    largest = map_data["Nuitees"].max()
    if pd.isna(largest) or largest <= 0:
        return
    # Plotly Express donne au plus grand rond un diamètre de size_max x racine(2).
    diameter = MAP_SIZE_MAX * 2**0.5 * (map_data["Nuitees"] / largest) ** 0.5
    occupancy = map_data["Taux_occupation_chambres_pct"]
    labels = map_data.assign(
        Etiquette=map_data["Nuitees"].map(_short_number),
        Interieur=diameter.ge(32),
        Couleur=[
            _label_color(value, occupancy.min(), occupancy.max()) for value in occupancy
        ],
    )
    # Le fond de carte est toujours clair : sous un rond, le texte est foncé.
    labels.loc[~labels["Interieur"], "Couleur"] = "#111111"
    for (inside, color), group in labels.groupby(["Interieur", "Couleur"]):
        figure.add_trace(
            go.Scattermap(
                lat=group["Latitude"],
                lon=group["Longitude"],
                # Point invisible : sa taille décale le texte sous les petits ronds.
                mode="markers+text",
                marker={"size": 1 if inside else 70, "opacity": 0},
                text=group["Etiquette"],
                textposition="middle center" if inside else "bottom center",
                textfont={"size": 13, "color": color, "family": MAP_LABEL_FONT},
                hoverinfo="skip",
                showlegend=False,
            )
        )


def _render_map(map_data: pd.DataFrame) -> tuple[object, bool]:
    """Dessine la carte et renvoie la région éventuellement sélectionnée."""
    if map_data.empty:
        st.info("Aucune région ne peut être positionnée sur la carte.")
        return None, False

    render_chart_title(
        "Nuitées et occupation par région",
        "Permet de situer les régions les plus fréquentées et les mieux "
        "occupées. Chaque point est placé au centre approximatif de la région.",
    )
    st.caption(
        "Taille et chiffre : nuitées (M = millions, k = milliers). "
        "Couleur : occupation des chambres. "
        "Cliquez sur une région pour voir son détail."
    )
    has_occupancy = map_data["Taux_occupation_chambres_pct"].notna().any()
    figure = px.scatter_map(
        map_data,
        lat="Latitude",
        lon="Longitude",
        size="Nuitees",
        color="Taux_occupation_chambres_pct" if has_occupancy else None,
        color_continuous_scale="Cividis",
        size_max=MAP_SIZE_MAX,
        opacity=1,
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
        map_layers=_map_layers(),
        margin={"r": 0, "t": 0, "l": 0, "b": 0},
        legend_title_text="",
    )
    figure.update_traces(unselected_marker_opacity=0.65)
    _add_map_labels(figure, map_data)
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


def _render_ranking(
    period_data: pd.DataFrame,
    displayed_regions: list[str],
    selected_region: str,
) -> None:
    """Classe les régions par nuitées et surligne la région étudiée.

    Le rang et la part sont calculés sur toutes les régions suisses, même si
    le filtre de typologie n'en affiche que quelques-unes.
    """
    totals = (
        _without_national_total(period_data)
        .groupby("Region_Nom")["Nuitees"]
        .sum(min_count=1)
        .dropna()
        .sort_values(ascending=False)
    )
    if totals.empty or totals.sum() <= 0:
        return
    ranking = pd.DataFrame(
        {
            "Nuitees": totals,
            "Part": totals / totals.sum() * 100,
            "Rang": range(1, len(totals) + 1),
        }
    )
    ranking = ranking[ranking.index.isin(displayed_regions)]
    if ranking.empty:
        return
    names = [
        f"{rank}. {_region_label(region)}"
        for region, rank in zip(ranking.index, ranking["Rang"])
    ]

    with st.expander("Classement des régions par nuitées", expanded=False):
        figure = go.Figure(
            go.Bar(
                x=ranking["Nuitees"],
                y=names,
                orientation="h",
                marker_color=[
                    COLOR_REGION if region == selected_region else COLOR_OTHERS
                    for region in ranking.index
                ],
                text=[
                    f"{_short_number(nights)} ({share:.1f} %)"
                    for nights, share in zip(ranking["Nuitees"], ranking["Part"])
                ],
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{y}<br>%{x:,.0f} nuitées<extra></extra>",
            )
        )
        figure.update_layout(
            height=60 + 30 * len(ranking),
            bargap=0.25,
            margin={"t": 30, "b": 10, "l": 10, "r": 10},
            xaxis={
                "showticklabels": False,
                "showgrid": False,
                "zeroline": False,
                "range": [0, ranking["Nuitees"].max() * 1.6],
            },
            yaxis={"autorange": "reversed", "title": ""},
        )
        st.plotly_chart(
            style_plotly_figure(figure), width="stretch", key="region_ranking"
        )
        st.caption(
            "En violet : la région étudiée. Entre parenthèses : la part des "
            "nuitées en Suisse."
        )


def _render_provenance(region_data: pd.DataFrame) -> None:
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
                f"{percentage:.1f} %<br>{format_number(value)}"
                for value, percentage in zip(values, percentages)
            ],
        }
    )
    render_chart_title(
        "Nuitées par origine",
        "Permet de voir si la région dépend surtout des résidents suisses ou "
        "des visiteurs étrangers.",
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
            "Résidents suisses": COLOR_SWISS,
            "Visiteurs étrangers": COLOR_FOREIGN,
        },
        labels={"Nuitees": "Nuitées", "Origine": "", "Part_pct": "Part (%)"},
    )
    figure.update_traces(
        textposition="outside",
        textangle=0,
        cliponaxis=False,
        hovertemplate=(
            "%{y}<br>Nuitées : %{x:,.0f}<br>Part : %{customdata[0]:.1f} %"
            "<extra></extra>"
        ),
    )
    figure.update_layout(
        height=380,
        showlegend=False,
        xaxis={
            "title": "Nuitées",
            "showticklabels": False,
            "showgrid": False,
            "range": [0, max(values) * 1.75 or 1],
        },
        yaxis={
            "categoryorder": "array",
            "categoryarray": labels[::-1],
            "tickvals": labels,
            "ticktext": [label.replace(" ", "<br>") for label in labels],
        },
        bargap=0.18,
        margin={"t": 25, "b": 30, "r": 20},
    )
    st.plotly_chart(style_plotly_figure(figure), width="stretch")


def _country_columns(data: pd.DataFrame) -> dict[str, str]:
    """Associe chaque pays étranger du fichier OFS à sa colonne de nuitées."""
    countries = {}
    for column in data.columns:
        if not column.endswith("_Nuitées"):
            continue
        stem = column.removesuffix("_Nuitées")
        if stem == "Suisse" or stem.startswith("Pays_de_provenance"):
            continue
        countries[COUNTRY_LABELS.get(stem, stem.replace("_", " "))] = column
    return countries


def _render_foreign_countries(region_data: pd.DataFrame, region_label: str) -> None:
    """Montre les premiers pays étrangers, puis les mois d'un pays au choix."""
    columns = _country_columns(region_data)
    foreign_nights = region_data["Etranger_Nuitees"].sum(min_count=1)
    if not columns or pd.isna(foreign_nights) or foreign_nights <= 0:
        return
    totals = pd.Series(
        {
            country: region_data[column].sum(min_count=1)
            for country, column in columns.items()
        }
    )
    totals = totals[totals > 0].sort_values(ascending=False)
    if totals.empty:
        return

    with st.expander("D'où viennent les visiteurs étrangers ?", expanded=False):
        left_column, right_column = st.columns(2)
        # Le choix est lu en premier : le pays choisi ressort dans le classement.
        with right_column:
            country = st.selectbox(
                "Voir les mois d'un pays",
                options=totals.index.tolist(),
                key="foreign_country",
            )
        leading = totals.head(COUNTRIES_SHOWN)
        with left_column:
            render_chart_title(
                f"Les {len(leading)} premiers pays ({region_label})",
                "Part de chaque pays dans les nuitées étrangères de la région. Les "
                "autres pays sont dans la liste à droite.",
            )
            ranking = go.Figure(
                go.Bar(
                    x=leading,
                    y=leading.index,
                    orientation="h",
                    marker={
                        "color": COLOR_FOREIGN,
                        "opacity": [1 if c == country else 0.45 for c in leading.index],
                    },
                    text=[
                        f"{_short_number(nights)} ({nights / foreign_nights * 100:.1f} %)"
                        for nights in leading
                    ],
                    textposition="outside",
                    cliponaxis=False,
                    hovertemplate="%{y}<br>%{x:,.0f} nuitées<extra></extra>",
                )
            )
            ranking.update_layout(
                height=360,
                bargap=0.25,
                margin={"t": TOOLBAR_MARGIN, "b": 10, "l": 10, "r": 10},
                xaxis={
                    "showticklabels": False,
                    "showgrid": False,
                    "zeroline": False,
                    "range": [0, leading.max() * 2.1],
                },
                yaxis={"autorange": "reversed", "title": ""},
            )
            st.plotly_chart(
                style_plotly_figure(ranking), width="stretch", key="country_ranking"
            )

        with right_column:
            monthly = (
                region_data[region_data["Mois_No"].between(1, 12)]
                .groupby("Mois_No")[columns[country]]
                .mean()
                .reindex(range(1, 13))
            )
            if monthly.notna().any():
                months = go.Figure(
                    go.Bar(
                        x=MONTH_NAMES,
                        y=monthly.tolist(),
                        marker_color=COLOR_FOREIGN,
                        hovertemplate="%{x}<br>%{y:,.0f} nuitées<extra></extra>",
                    )
                )
                months.update_layout(
                    height=340,
                    margin={"t": TOOLBAR_MARGIN + 15, "b": 30, "l": 10, "r": 10},
                    xaxis={
                        "categoryorder": "array",
                        "categoryarray": MONTH_NAMES,
                    },
                    yaxis={"tickformat": ",.0f", "title": "Nuitées moyennes"},
                )
                add_season_bands(months)
                st.plotly_chart(
                    style_plotly_figure(months), width="stretch", key="country_months"
                )


def _render_seasonality(
    monthly_data: pd.DataFrame,
    selected_region: str,
) -> None:
    """Compare la région à la moyenne mensuelle par région des autres régions filtrées."""
    regional_months = monthly_data[
        monthly_data["Region_Nom"].eq(selected_region)
    ]
    all_regions = _without_national_total(monthly_data)
    if regional_months.empty or all_regions.empty:
        st.info("Aucune donnée mensuelle suffisante pour comparer la saisonnalité.")
        return

    render_chart_title(
        "Nuitées moyennes par mois",
        "Permet de repérer les mois forts et les mois creux. Barres : région "
        "choisie. Ligne pointillée : moyenne des autres régions affichées.",
    )
    regional_average = regional_months.groupby("Mois_No")["Nuitees"].mean()
    reference_regions = all_regions[
        all_regions["Region_Nom"].ne(selected_region)
    ]
    if reference_regions.empty:
        reference_regions = all_regions
        reference_label = "Moyenne de la région"
    else:
        reference_label = "Moyenne des autres régions"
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
            marker_color=COLOR_REGION,
            hovertemplate="%{x}<br>Nuitées moyennes : %{y:,.0f}<extra></extra>",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=MONTH_NAMES,
            y=reference_values.tolist(),
            name=reference_label,
            mode="lines+markers",
            line={
                # Doit rester visible sur les barres comme sur le fond.
                "color": "#F2F3F5" if st.context.theme.type == "dark" else "#1F2328",
                "dash": "dot",
                "width": 2.5,
            },
            hovertemplate=(
                "%{x}<br>Nuitées moyennes par région : %{y:,.0f}<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        height=380,
        hovermode="x unified",
        yaxis={
            "tickformat": ",.0f",
            "title": "Nuitées",
        },
        xaxis={"categoryorder": "array", "categoryarray": MONTH_NAMES},
        legend_title_text="",
        legend={"orientation": "h", "y": 1.12, "yanchor": "bottom", "x": 0},
        margin={"t": TOOLBAR_MARGIN + 55, "b": 30},
    )
    add_season_bands(figure)
    st.plotly_chart(style_plotly_figure(figure), width="stretch")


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
    st.title(f"Diagnostic régional ({period})")
    st.markdown(
        "Qui vient dans votre région, quand, et où reste-t-il de la place ?"
    )
    with st.expander("À propos de cette application"):
        st.markdown(
            "**Public cible :** hôteliers en Suisse.\n\n"
            "**But :** comprendre la fréquentation de sa région et repérer les "
            "mois creux.\n\n"
            "1. **Diagnostiquer** une région : nuitées, occupation, clientèle.\n"
            "2. **Comparer** sa saisonnalité avec celle d'autres régions.\n"
            "3. **S'inspirer** des régions au même profil, mais plus régulières."
        )
    st.subheader("Vue d'ensemble")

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
        "Nuitées",
        format_number(total_nights),
        help=(
            "Somme totale des nuitées hôtelières enregistrées sur la période et "
            "les typologies sélectionnées."
        ),
    )
    kpi_columns[1].metric(
        "Occupation des chambres",
        f"{average_occupancy:.1f} %" if pd.notna(average_occupancy) else "n. d.",
        help=(
            "Moyenne mensuelle du taux d'occupation des chambres (OFS)."
        ),
    )
    kpi_columns[2].metric(
        "Durée moyenne de séjour",
        f"{average_stay:.1f} nuits" if pd.notna(average_stay) else "n. d.",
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

    active_region = st.selectbox(
        "Région à analyser",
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

    _render_ranking(
        select_period_rows(
            data[data["Annee"].between(start_year, end_year) & regional_typologies]
        ),
        available_regions,
        selected_region,
    )
    st.divider()
    st.subheader(_region_label(selected_region))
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
        f"{foreign_share:.1f} %" if pd.notna(foreign_share) else "n. d.",
        help="Nuitées étrangères ÷ nuitées totales × 100.",
    )
    detail_kpis[2].metric(
        "Durée moyenne de séjour",
        f"{region_stay:.1f} nuits" if pd.notna(region_stay) else "n. d.",
        help="Nuitées de la région ÷ arrivées de la région.",
    )
    render_capacity_demand(business_report)

    monthly_data = period_rows[
        period_rows["Mois_No"].between(1, 12)
        & period_rows["Nuitees"].notna()
    ].copy()
    left_column, right_column = st.columns(2)
    with left_column:
        _render_provenance(region_data)
    with right_column:
        _render_seasonality(monthly_data, selected_region)
    render_clientele_seasonality(business_report)
    _render_foreign_countries(region_data, _region_label(selected_region))

    render_executive_summary(
        business_report,
        _region_label(selected_region),
        period,
    )
    render_page_transition(
        "pages/Analyse.py",
        "Comparer cette région avec d'autres",
    )


if __name__ == "__main__":
    main()
