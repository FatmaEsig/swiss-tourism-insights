"""Comparaison interactive des régions et de leurs profils saisonniers."""

from __future__ import annotations

from pathlib import Path
import re
import unicodedata

import pandas as pd
import plotly.express as px
import streamlit as st

from src.dashboard_utils import (
    COLOR_FOREIGN,
    COLOR_REGION,
    COLOR_SWISS,
    TOOLBAR_MARGIN,
    add_season_bands,
    render_chart_title,
    render_accessibility_control,
    render_journey_banner,
    render_page_transition,
    render_source_note,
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
MONTH_LABELS = dict(enumerate(MONTH_NAMES, start=1))
REGION_LABELS = {
    "geneve": "Genève",
    "regionzurichoise": "Région zurichoise",
    "regionberne": "Région Berne",
    "regionbaloise": "Région bâloise",
    "regionargovieetsoleure": "Région Argovie et Soleure",
    "lucernelacdesquatrecantons": "Lucerne / Lac des Quatre Cantons",
    "juratroislacs": "Jura & Trois-Lacs",
}
REGION_KEY_ALIASES = {
    "genve": "geneve",
    "rgionzurichoise": "regionzurichoise",
    "regionbeloise": "regionbaloise",
}
# Le bleu et l'orange sont réservés à la clientèle suisse et étrangère.
REGION_COLORS = [
    COLOR_REGION, "#1B8A5A", "#C2459B", "#8A7A1F", "#1A8C99", "#A0623A", "#7A828C",
]
DEFAULT_REGION_KEYS = (
    "regionzurichoise",
    "grisons",
    "regionberne",
)


def _normalized_key(value: object) -> str:
    """Crée une clé de comparaison indépendante des accents et de leur encodage."""
    if pd.isna(value):
        return ""
    text = str(value).casefold().replace("\ufffd", "e")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(character for character in text if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", "", text)


def _region_key(value: object) -> str:
    """Harmonise quelques variantes connues des libellés de régions."""
    key = _normalized_key(value)
    return REGION_KEY_ALIASES.get(key, key)


def _region_label(value: object) -> str:
    """Fournit un libellé propre pour les sélecteurs et les graphiques."""
    raw_label = "" if pd.isna(value) else str(value).strip()
    key = _region_key(raw_label)
    if key in REGION_LABELS:
        return REGION_LABELS[key]
    if key == "grisons":
        return "Grisons"
    return raw_label.replace("\ufffd", "e")


def _find_column(columns: pd.Index, expected_name: str) -> str | None:
    """Retrouve une colonne même si ses accents sont mal encodés."""
    expected_key = _normalized_key(expected_name)
    return next(
        (str(column) for column in columns if _normalized_key(column) == expected_key),
        None,
    )


@st.cache_data(show_spinner=False)
def load_data() -> pd.DataFrame:
    """Charge le CSV, normalise ses types et écarte le total national."""
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Fichier introuvable : {DATA_PATH}. "
            "Exécutez d'abord src/data_preparation.py."
        )

    data = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
    required_columns = {
        "Annee",
        "Mois_No",
        "Mois_Nom",
        "Region_Nom",
        "Typologie",
        "Atouts_Cles",
        "Arrivees",
        "Nuitees",
    }
    missing_columns = required_columns.difference(data.columns)
    if missing_columns:
        raise ValueError(
            "Colonnes obligatoires absentes du fichier maître : "
            + ", ".join(sorted(missing_columns))
        )

    swiss_nights_column = _find_column(data.columns, "Suisse_Nuitées")
    if swiss_nights_column is None:
        raise ValueError("La colonne de nuitées suisses est absente du fichier maître.")

    numeric_columns = [
        "Annee",
        "Mois_No",
        "Arrivees",
        "Nuitees",
        swiss_nights_column,
    ]
    if "Region_Code" in data.columns:
        numeric_columns.append("Region_Code")
    for column in numeric_columns:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    data["Suisse_Nuitees"] = data[swiss_nights_column]
    for column in ("Region_Nom", "Mois_Nom", "Typologie", "Atouts_Cles"):
        data[column] = data[column].astype("string").str.strip()

    data["Region_Key"] = data["Region_Nom"].map(_region_key)
    data["Region_Affichee"] = data["Region_Nom"].map(_region_label)
    data["Etranger_Nuitees"] = (
        data["Nuitees"] - data["Suisse_Nuitees"]
    ).clip(lower=0)

    is_national = data["Region_Key"].eq("suisse")
    if "Region_Code" in data.columns:
        is_national |= data["Region_Code"].eq(8100)
    data = data.loc[~is_national].copy()
    return data.dropna(subset=["Annee", "Mois_No", "Region_Nom"]).copy()


def _sum(values: pd.Series) -> float:
    """Conserve les valeurs manquantes si toute une série est absente."""
    return values.sum(min_count=1)


def _monthly_data(data: pd.DataFrame) -> pd.DataFrame:
    """Ne garde que les lignes mensuelles afin d'éviter les totaux annuels doublés."""
    return data.loc[
        data["Mois_No"].between(1, 12) & data["Nuitees"].notna()
    ].copy()


def _build_seasonality(monthly: pd.DataFrame) -> pd.DataFrame:
    """Calcule la part de chaque mois dans l'année moyenne d'une région.

    On prend la moyenne par mois et non la somme : la dernière année peut être
    incomplète (2026 s'arrête en août) et sous-estimerait les mois manquants.
    """
    monthly_totals = (
        monthly.groupby(
            ["Region_Key", "Region_Affichee", "Mois_No"],
            as_index=False,
            observed=True,
        )["Nuitees"]
        .mean()
    )
    if monthly_totals.empty:
        return monthly_totals.assign(
            Total_Nuitees_Period=pd.Series(dtype="float64"),
            Part_nuitees_pct=pd.Series(dtype="float64"),
            Mois_Nom=pd.Series(dtype="object"),
        )

    monthly_totals["Total_Nuitees_Period"] = monthly_totals.groupby(
        "Region_Key"
    )["Nuitees"].transform("sum")
    monthly_totals["Part_nuitees_pct"] = (
        monthly_totals["Nuitees"]
        / monthly_totals["Total_Nuitees_Period"].where(
            monthly_totals["Total_Nuitees_Period"] > 0
        )
        * 100
    )
    monthly_totals["Mois_Nom"] = monthly_totals["Mois_No"].map(MONTH_LABELS)
    monthly_totals["Mois_Nom"] = pd.Categorical(
        monthly_totals["Mois_Nom"],
        categories=MONTH_NAMES,
        ordered=True,
    )
    return monthly_totals.dropna(subset=["Part_nuitees_pct"])


def _render_seasonality_line(
    seasonality: pd.DataFrame,
    selected_regions: list[str],
) -> None:
    """Affiche les profils mensuels avec une légende Plotly interactive."""
    render_chart_title(
        "Saisonnalité des régions",
        "Part de chaque mois dans l'année moyenne de la région (total : 100 %). "
        "Permet de comparer des régions de tailles différentes. Un creux signale "
        "une basse saison.",
    )
    chart = px.line(
        seasonality.sort_values("Mois_No"),
        x="Mois_Nom",
        y="Part_nuitees_pct",
        color="Region_Affichee",
        symbol="Region_Affichee",
        markers=True,
        category_orders={
            "Mois_Nom": MONTH_NAMES,
            "Region_Affichee": selected_regions,
        },
        color_discrete_sequence=REGION_COLORS,
        labels={
            "Mois_Nom": "Mois",
            "Part_nuitees_pct": "Part des nuitées",
            "Region_Affichee": "Région",
        },
    )
    chart.update_layout(
        height=440,
        hovermode="x unified",
        legend_title_text="",
        yaxis={"tickformat": ".0f", "ticksuffix": " %", "rangemode": "tozero"},
        xaxis={
            "categoryorder": "array",
            "categoryarray": MONTH_NAMES,
            "title": "",
        },
        margin={"t": TOOLBAR_MARGIN + 15},
    )
    add_season_bands(chart)
    chart.update_traces(
        hovertemplate="%{x}<br>Part des nuitées : %{y:.1f} %<extra>%{fullData.name}</extra>"
    )
    st.plotly_chart(style_plotly_figure(chart), width="stretch")
    st.caption("Cliquez sur une région dans la légende pour la masquer.")


def _render_heatmap(
    seasonality: pd.DataFrame,
    selected_regions: list[str],
) -> None:
    """Affiche la matrice des parts mensuelles pour les régions sélectionnées."""
    region_order = (
        seasonality[["Region_Key", "Region_Affichee"]]
        .drop_duplicates()
        .set_index("Region_Key")
        .reindex([_region_key(region) for region in selected_regions])
        ["Region_Affichee"]
        .dropna()
        .tolist()
    )
    region_key_to_label = (
        seasonality[["Region_Key", "Region_Affichee"]]
        .drop_duplicates()
        .set_index("Region_Key")["Region_Affichee"]
        .to_dict()
    )
    matrix = (
        seasonality.pivot(
            index="Region_Key",
            columns="Mois_No",
            values="Part_nuitees_pct",
        )
        .reindex(
            index=[_region_key(region) for region in selected_regions],
            columns=range(1, 13),
        )
    )
    matrix.index = [region_key_to_label.get(key, key) for key in matrix.index]
    matrix.columns = MONTH_NAMES
    chart = px.imshow(
        matrix,
        x=MONTH_NAMES,
        y=region_order,
        color_continuous_scale="Cividis",
        text_auto=".1f",
        aspect="auto",
        labels={
            "x": "Mois",
            "y": "Région",
            "color": "Part des nuitées (%)",
        },
    )
    chart.update_layout(
        height=max(350, min(720, 42 * len(region_order) + 150)),
        coloraxis_showscale=False,
        xaxis={
            "categoryorder": "array",
            "categoryarray": MONTH_NAMES,
            "title": "",
        },
        yaxis_title="",
        margin={"t": TOOLBAR_MARGIN},
    )
    chart.update_traces(
        hovertemplate=(
            "Région : %{y}<br>Mois : %{x}<br>"
            "Part des nuitées : %{z:.1f} %<extra></extra>"
        )
    )
    st.plotly_chart(style_plotly_figure(chart), width="stretch")
    st.caption("Si l'année était parfaitement régulière, chaque mois vaudrait 8.3 %.")


def _render_clientele(monthly: pd.DataFrame, selected_regions: list[str]) -> None:
    """Compare les parts de nuitées suisses et étrangères par région."""
    regional_clientele = (
        monthly.groupby(
            ["Region_Key", "Region_Affichee"],
            as_index=False,
            observed=True,
        )
        .agg(
            Suisse_Nuitees=("Suisse_Nuitees", _sum),
            Etranger_Nuitees=("Etranger_Nuitees", _sum),
        )
    )
    if regional_clientele.empty:
        st.info("Aucune donnée de provenance mensuelle à comparer.")
        return

    regional_clientele[["Suisse_Nuitees", "Etranger_Nuitees"]] = (
        regional_clientele[["Suisse_Nuitees", "Etranger_Nuitees"]].fillna(0)
    )
    regional_clientele["Total_Provenance"] = regional_clientele[
        ["Suisse_Nuitees", "Etranger_Nuitees"]
    ].sum(axis=1)
    regional_clientele = regional_clientele[
        regional_clientele["Total_Provenance"] > 0
    ].copy()
    if regional_clientele.empty:
        st.info("Les données disponibles ne permettent pas de calculer les parts de clientèle.")
        return

    clientele_longue = regional_clientele.melt(
        id_vars=["Region_Key", "Region_Affichee", "Total_Provenance"],
        value_vars=["Suisse_Nuitees", "Etranger_Nuitees"],
        var_name="Origine",
        value_name="Nuitees",
    )
    clientele_longue["Origine"] = clientele_longue["Origine"].replace(
        {
            "Suisse_Nuitees": "Suisse",
            "Etranger_Nuitees": "Étranger",
        }
    )
    clientele_longue["Part_pct"] = (
        clientele_longue["Nuitees"]
        / clientele_longue["Total_Provenance"]
        * 100
    )
    clientele_longue["Region_Affichee"] = pd.Categorical(
        clientele_longue["Region_Affichee"],
        categories=selected_regions,
        ordered=True,
    )
    render_chart_title(
        "Clientèle suisse et étrangère",
        "Part des nuitées des résidents suisses et des visiteurs étrangers. "
        "Chaque barre totalise 100 %.",
    )
    chart = px.bar(
        clientele_longue,
        x="Part_pct",
        y="Region_Affichee",
        color="Origine",
        orientation="h",
        barmode="stack",
        category_orders={
            "Region_Affichee": selected_regions,
            "Origine": ["Suisse", "Étranger"],
        },
        color_discrete_map={"Suisse": COLOR_SWISS, "Étranger": COLOR_FOREIGN},
        hover_data={
            "Nuitees": ":,.0f",
            "Part_pct": ":.1f",
            "Total_Provenance": False,
            "Region_Key": False,
        },
        labels={
            "Part_pct": "Part des nuitées (%)",
            "Region_Affichee": "Région",
            "Origine": "Clientèle",
            "Nuitees": "Nuitées",
        },
    )
    chart.update_layout(
        height=max(350, min(720, 42 * len(selected_regions) + 150)),
        barmode="stack",
        xaxis={"range": [0, 100], "ticksuffix": " %", "title": "Part des nuitées"},
        yaxis_title="",
        legend_title_text="",
        margin={"t": TOOLBAR_MARGIN},
    )
    chart.update_traces(
        hovertemplate=(
            "Région : %{y}<br>Origine : %{fullData.name}<br>"
            "Part : %{x:.1f} %<br>Nuitées : %{customdata[0]:,.0f}<extra></extra>"
        )
    )
    st.plotly_chart(style_plotly_figure(chart), width="stretch")


def _render_insights(seasonality: pd.DataFrame) -> None:
    """Présente les régions les plus saisonnière et les plus régulière."""
    if seasonality.empty:
        st.info("Aucun profil mensuel ne permet de calculer une synthèse.")
        return

    amplitudes = (
        seasonality.groupby(["Region_Key", "Region_Affichee"], as_index=False)
        .agg(
            Part_max=("Part_nuitees_pct", "max"),
            Part_min=("Part_nuitees_pct", "min"),
        )
    )
    amplitudes["Amplitude_pp"] = amplitudes["Part_max"] - amplitudes["Part_min"]
    most_seasonal = amplitudes.loc[amplitudes["Amplitude_pp"].idxmax()]
    most_regular = amplitudes.loc[amplitudes["Amplitude_pp"].idxmin()]

    seasonal_profile = seasonality[
        seasonality["Region_Key"].eq(most_seasonal["Region_Key"])
    ]
    strongest_month = seasonal_profile.loc[
        seasonal_profile["Part_nuitees_pct"].idxmax(), "Mois_Nom"
    ]
    weakest_month = seasonal_profile.loc[
        seasonal_profile["Part_nuitees_pct"].idxmin(), "Mois_Nom"
    ]

    columns = st.columns(2)
    columns[0].metric(
        "Région la plus saisonnière",
        str(most_seasonal["Region_Affichee"]),
        help="Région ayant le plus grand écart entre sa part mensuelle maximale et minimale.",
    )
    columns[1].metric(
        "Région la plus régulière",
        str(most_regular["Region_Affichee"]),
        help="Région ayant le plus petit écart entre sa part mensuelle maximale et minimale.",
    )
    columns[0].caption(
        f"{most_seasonal['Amplitude_pp']:.1f} points d'écart entre "
        f"{str(strongest_month).lower()} et {str(weakest_month).lower()}."
    )
    columns[1].caption(
        f"{most_regular['Amplitude_pp']:.1f} points d'écart entre le mois le plus "
        "fort et le mois le plus faible."
    )


def _build_inspiration(monthly: pd.DataFrame, region_key: str) -> pd.DataFrame:
    """Liste la région et celles du même profil qui sont plus régulières qu'elle."""
    profiles = (
        _build_seasonality(monthly)
        .groupby(["Region_Key", "Region_Affichee"], as_index=False)["Part_nuitees_pct"]
        .agg(lambda shares: shares.max() - shares.min())
        .rename(columns={"Part_nuitees_pct": "Ecart"})
    )
    metadata = monthly.groupby("Region_Key", as_index=False).agg(
        Typologie=("Typologie", "first"),
        Atouts_Cles=("Atouts_Cles", "first"),
    )
    profiles = profiles.merge(metadata, on="Region_Key", how="left")
    target = profiles[profiles["Region_Key"].eq(region_key)]
    if target.empty:
        return target
    similar = profiles[
        profiles["Typologie"].eq(target["Typologie"].iloc[0])
        & profiles["Ecart"].lt(target["Ecart"].iloc[0])
    ].sort_values("Ecart")
    return pd.concat([target, similar], ignore_index=True)


def _render_inspiration(monthly: pd.DataFrame, region_key: str) -> None:
    """Affiche les régions au même profil dont l'année est plus régulière."""
    regions = _build_inspiration(monthly, region_key)
    if regions.empty:
        return
    label = regions["Region_Affichee"].iloc[0]
    typology = regions["Typologie"].iloc[0]
    st.subheader("S'inspirer d'autres régions")
    if len(regions) == 1:
        st.markdown(
            f"**{label}** est déjà la région la plus régulière du profil "
            f"« {typology} »."
        )
        return
    render_chart_title(
        f"Même profil que {label} ({typology}), mais plus régulières",
        "L'écart compare le mois le plus fort et le mois le plus faible : plus il "
        "est petit, plus l'année est régulière. Les atouts sont décrits par "
        "l'équipe et ne prouvent pas la cause de cette régularité.",
    )
    # La clé sert au style : la première ligne (région étudiée) est surlignée.
    with st.container(key="inspiration"):
        st.table(
            pd.DataFrame(
                {
                    "Région": regions["Region_Affichee"],
                    "Écart entre les mois": regions["Ecart"].map(
                        "{:.1f} points".format
                    ),
                    "Atouts": regions["Atouts_Cles"],
                }
            ).set_index("Région")
        )


def main() -> None:
    """Affiche les filtres, comparaisons saisonnières et enseignements."""
    render_accessibility_control()
    try:
        data = load_data()
    except (FileNotFoundError, ValueError) as error:
        st.error(str(error))
        render_source_note()
        st.stop()

    years = sorted(data["Annee"].dropna().astype(int).unique().tolist())
    if not years:
        st.warning("Aucune année de données disponible pour une comparaison.")
        render_source_note()
        st.stop()

    region_options = (
        data[["Region_Key", "Region_Affichee"]]
        .drop_duplicates()
        .sort_values("Region_Affichee")
    )
    key_to_label = dict(
        zip(region_options["Region_Key"], region_options["Region_Affichee"])
    )
    label_to_key = {label: key for key, label in key_to_label.items()}
    key_to_region_name = (
        data[["Region_Key", "Region_Nom"]]
        .drop_duplicates("Region_Key")
        .set_index("Region_Key")["Region_Nom"]
        .to_dict()
    )
    available_region_names = list(key_to_region_name.values())
    available_regions = sorted(label_to_key)
    shared_region = st.session_state.get("selected_region")
    shared_region_key = _region_key(shared_region) if shared_region else ""
    shared_region_label = key_to_label.get(shared_region_key)
    default_regions = [
        key_to_label[key] for key in DEFAULT_REGION_KEYS if key in key_to_label
    ]
    if len(default_regions) < 3:
        default_regions.extend(
            region
            for region in available_regions
            if region not in default_regions
        )
        default_regions = default_regions[:3]
    if shared_region_label is not None:
        default_regions = [
            shared_region_label,
            *(
                region
                for region in default_regions
                if region != shared_region_label
            ),
        ][:3]

    last_shared_region = st.session_state.get("_analyse_shared_region")
    stored_regions = st.session_state.get("analyse_regions")
    if (
        not isinstance(stored_regions, list)
        or last_shared_region != shared_region
    ):
        valid_stored_regions = [
            region
            for region in (stored_regions or default_regions)
            if region in available_regions
        ]
        if shared_region_label is not None:
            valid_stored_regions = [
                shared_region_label,
                *(
                    region
                    for region in valid_stored_regions
                    if region != shared_region_label
                ),
            ][:3]
        st.session_state["analyse_regions"] = (
            valid_stored_regions[:3] or default_regions[:3]
        )

    shared_years = sync_shared_year_range(years)
    if shared_years is None:
        st.stop()
    st.session_state["analyse_years"] = shared_years

    with st.sidebar:
        st.subheader("Filtres")
        selected_years = st.slider(
            "Période",
            min_value=years[0],
            max_value=years[-1],
            step=1,
            key="analyse_years",
            on_change=update_shared_year_range,
            args=("analyse_years", years),
        )
        selected_regions = st.multiselect(
            "Régions à comparer",
            options=available_regions,
            key="analyse_regions",
        )
        if selected_regions:
            current_primary = st.session_state.get("analyse_primary_region")
            incoming_region = (
                shared_region_label
                if last_shared_region != shared_region
                else None
            )
            if incoming_region in selected_regions:
                current_primary = incoming_region
            elif current_primary not in selected_regions:
                current_primary = (
                    shared_region_label
                    if shared_region_label in selected_regions
                    else selected_regions[0]
                )
            st.session_state["analyse_primary_region"] = current_primary
            primary_region = st.selectbox(
                "Région principale",
                options=selected_regions,
                key="analyse_primary_region",
            )
        else:
            primary_region = None

    start_year, end_year = selected_years
    period = (
        str(start_year)
        if start_year == end_year
        else f"{start_year}–{end_year}"
    )
    render_journey_banner(2)
    st.title(f"Comparaison des régions ({period})")
    st.markdown("Quelles régions remplissent mieux leurs mois creux ?")
    if primary_region is not None:
        primary_key = label_to_key[primary_region]
        shared_region = sync_selected_region(
            available_region_names,
            candidate=key_to_region_name[primary_key],
        )
        st.session_state["_analyse_shared_region"] = shared_region

    filtered = data[
        data["Annee"].between(start_year, end_year)
        & data["Region_Key"].isin(
            [label_to_key[region] for region in selected_regions]
        )
    ].copy()

    if not selected_regions:
        st.warning("Sélectionnez au moins une région pour afficher les comparaisons.")
        render_source_note()
        return

    monthly = _monthly_data(filtered)
    if monthly.empty:
        st.info(
            "Aucune donnée mensuelle ne correspond à la période et aux régions "
            "sélectionnées. Les lignes annuelles ne sont pas utilisées dans ces "
            "graphiques afin d'éviter le double comptage."
        )
        render_source_note()
        return

    seasonality = _build_seasonality(monthly)
    if seasonality.empty:
        st.info("Les nuitées disponibles ne permettent pas de calculer des parts mensuelles.")
        render_source_note()
        return

    # La région principale vient en premier : elle garde la couleur « région ».
    ordered_regions = [
        primary_region,
        *(region for region in selected_regions if region != primary_region),
    ]
    _render_seasonality_line(seasonality, ordered_regions)
    with st.expander("Voir les parts exactes par mois"):
        _render_heatmap(seasonality, ordered_regions)
    _render_insights(seasonality)
    _render_clientele(monthly, ordered_regions)
    # Toutes les régions sont examinées, pas seulement celles choisies à gauche.
    _render_inspiration(
        _monthly_data(data[data["Annee"].between(start_year, end_year)]),
        label_to_key[primary_region],
    )
    render_source_note()
    render_page_transition(
        "pages/A_propos.py",
        "Voir la page Sources et méthode",
    )


if __name__ == "__main__":
    main()
