"""Comparaison interactive des régions et de leurs profils saisonniers."""

from __future__ import annotations

from pathlib import Path
import re
import unicodedata

import pandas as pd
import plotly.express as px
import streamlit as st

from src.dashboard_utils import (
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
    for column in ("Region_Nom", "Mois_Nom"):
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
    """Calcule la part de chaque mois dans les nuitées de la période par région."""
    monthly_totals = (
        monthly.groupby(
            ["Region_Key", "Region_Affichee", "Mois_No"],
            as_index=False,
            observed=True,
        )["Nuitees"]
        .sum(min_count=1)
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
    st.markdown("**Profil saisonnier comparé — part des nuitées par mois**")
    st.caption(
        "Objectif visé : comparer la forme de la saisonnalité entre régions, "
        "indépendamment de leurs volumes totaux."
    )
    chart = px.line(
        seasonality.sort_values("Mois_No"),
        x="Mois_Nom",
        y="Part_nuitees_pct",
        color="Region_Affichee",
        markers=True,
        category_orders={
            "Mois_Nom": MONTH_NAMES,
            "Region_Affichee": selected_regions,
        },
        color_discrete_sequence=px.colors.qualitative.Safe,
        labels={
            "Mois_Nom": "Mois",
            "Part_nuitees_pct": "Part des nuitées sur la période (%)",
            "Region_Affichee": "Région",
        },
    )
    chart.update_layout(
        height=440,
        hovermode="x unified",
        legend_title_text="Région",
        yaxis={"tickformat": ".1f", "ticksuffix": "%"},
        xaxis={"categoryorder": "array", "categoryarray": MONTH_NAMES},
    )
    chart.update_traces(
        hovertemplate="%{x}<br>Part des nuitées : %{y:.1f} %<extra>%{fullData.name}</extra>"
    )
    st.plotly_chart(style_plotly_figure(chart), width="stretch")
    st.caption(
        "**Astuce :** cliquez sur une région dans la légende pour la masquer ou "
        "l'afficher, ou double-cliquez pour l'isoler. "
        "**Lecture :** les pics indiquent les mois où la région concentre une "
        "part élevée de ses nuitées sur la période ; les creux signalent des "
        "opportunités potentielles hors saison. Les 12 mois totalisent 100 % "
        "pour chaque région."
    )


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
    st.markdown("**Matrice de saisonnalité — part des nuitées par mois**")
    st.caption(
        "Objectif visé : repérer rapidement les mois forts et faibles de chaque "
        "région pour cibler les périodes à développer."
    )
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
        coloraxis_colorbar={"title": "Part des nuitées (%)"},
        xaxis={"categoryorder": "array", "categoryarray": MONTH_NAMES},
    )
    chart.update_traces(
        hovertemplate=(
            "Région : %{y}<br>Mois : %{x}<br>"
            "Part des nuitées : %{z:.1f} %<extra></extra>"
        )
    )
    st.plotly_chart(style_plotly_figure(chart), width="stretch")
    st.caption(
        "Chaque case indique la part (%) des nuitées de la région observée durant "
        "ce mois sur la période sélectionnée. Les parts des 12 mois totalisent "
        "100 % pour une région ; une répartition parfaitement égale correspondrait "
        "à environ 8,3 % par mois. Par exemple, 15,1 % en février signifie que "
        "15,1 % des nuitées de cette région ont été enregistrées en février. "
        "Les couleurs plus claires indiquent une part plus élevée."
    )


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
    st.markdown("**Structure de clientèle — Suisse et étranger**")
    st.caption(
        "Objectif visé : comparer le poids des nuitées des résidents suisses "
        "et des visiteurs étrangers dans chaque région."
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
        color_discrete_map={"Suisse": "#0072B2", "Étranger": "#D55E00"},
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
        xaxis={"range": [0, 100], "ticksuffix": "%", "title": "Part des nuitées"},
        legend_title_text="Origine des nuitées",
    )
    chart.update_traces(
        hovertemplate=(
            "Région : %{y}<br>Origine : %{fullData.name}<br>"
            "Part : %{x:.1f} %<br>Nuitées : %{customdata[0]:,.0f}<extra></extra>"
        )
    )
    st.plotly_chart(style_plotly_figure(chart), width="stretch")
    st.caption(
        "Chaque barre totalise 100 %. « Suisse » désigne les nuitées de résidents "
        "suisses ; « Étranger » correspond aux nuitées totales moins les nuitées suisses."
    )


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
    st.success(
        f"**Plus saisonnière :** {most_seasonal['Region_Affichee']} présente une "
        f"amplitude de **{most_seasonal['Amplitude_pp']:.1f} points de pourcentage**. "
        f"Son mois le plus fort est **{strongest_month}** et son mois le plus faible "
        f"est **{weakest_month}**."
    )
    st.info(
        f"**Plus régulière :** {most_regular['Region_Affichee']} présente l'amplitude "
        f"la plus faible (**{most_regular['Amplitude_pp']:.1f} points de pourcentage**). "
        "Une saisonnalité moins marquée peut inspirer des offres mieux réparties "
        "sur l'année."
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
        st.subheader("1. Filtres de comparaison")
        selected_years = st.slider(
            "Période d'analyse",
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
    st.title("Comparaison Multi-Régions & Saisonnalité")
    st.info(
        "Objectif : Comparer les dynamiques saisonnières et la structure de "
        "clientèle entre plusieurs régions afin d'identifier des modèles inspirants "
        "et des opportunités hors saison."
    )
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
    st.subheader(
        f"Analyse comparative — Période {period} "
        f"({len(selected_regions)} régions)"
    )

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

    st.subheader("2. Comparaison saisonnière interactive")
    _render_seasonality_line(seasonality, selected_regions)

    heatmap_column, clientele_column = st.columns(2)
    with heatmap_column:
        st.markdown("#### 3. Matrice de saisonnalité")
        _render_heatmap(seasonality, selected_regions)
    with clientele_column:
        st.markdown("#### 4. Benchmarking clientèle : Suisse vs étranger")
        _render_clientele(monthly, selected_regions)

    st.subheader("5. Enseignements clés de cette comparaison")
    _render_insights(seasonality)
    render_source_note()
    render_page_transition(
        "pages/Recommandations.py",
        f"Simuler un scénario hors-saison pour {primary_region}",
        "Poursuivez avec la région principale sélectionnée.",
    )


if __name__ == "__main__":
    main()
