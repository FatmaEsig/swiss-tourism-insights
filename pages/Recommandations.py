"""Simulation hors-saison et pistes d'inspiration entre régions touristiques."""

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
DEFAULT_REGION_KEYS = ("grisons", "valais")


def _normalized_key(value: object) -> str:
    """Crée une clé de comparaison indépendante des accents et de leur encodage."""
    if pd.isna(value):
        return ""
    text = str(value).casefold().replace("\ufffd", "e")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(character for character in text if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", "", text)


def _region_key(value: object) -> str:
    """Harmonise les variantes connues des libellés de régions."""
    key = _normalized_key(value)
    return REGION_KEY_ALIASES.get(key, key)


def _region_label(value: object) -> str:
    """Fournit un libellé propre pour les sélecteurs et les graphiques."""
    raw_label = "" if pd.isna(value) else str(value).strip()
    key = _region_key(raw_label)
    if key in REGION_LABELS:
        return REGION_LABELS[key]
    return {
        "grisons": "Grisons",
        "valais": "Valais",
        "suisseorientale": "Suisse orientale",
        "tessin": "Tessin",
        "vaud": "Vaud",
        "fribourg": "Fribourg",
    }.get(key, raw_label.replace("\ufffd", "e"))


def _find_column(columns: pd.Index, expected_name: str) -> str | None:
    """Retrouve une colonne même si ses accents sont mal encodés."""
    expected_key = _normalized_key(expected_name)
    return next(
        (str(column) for column in columns if _normalized_key(column) == expected_key),
        None,
    )


@st.cache_data(show_spinner=False)
def load_data() -> pd.DataFrame:
    """Charge le CSV, normalise les champs utiles et exclut le total national."""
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
    is_national |= data["Typologie"].map(_normalized_key).eq("nationalreference")
    data = data.loc[~is_national].copy()
    return data.dropna(subset=["Annee", "Mois_No", "Region_Nom"]).copy()


def _monthly_data(data: pd.DataFrame) -> pd.DataFrame:
    """Ne garde que les lignes mensuelles afin d'éviter le double comptage."""
    return data.loc[
        data["Mois_No"].between(1, 12) & data["Nuitees"].notna()
    ].copy()


def _format_number(value: object) -> str:
    """Formate un nombre en français avec des espaces pour les milliers."""
    if pd.isna(value):
        return "—"
    return f"{float(value):,.0f}".replace(",", " ")


def _regional_profiles(monthly: pd.DataFrame) -> pd.DataFrame:
    """Calcule l'amplitude saisonnière et les atouts disponibles par région."""
    monthly_totals = (
        monthly.groupby(
            ["Region_Key", "Region_Affichee", "Mois_No"],
            as_index=False,
            observed=True,
        )
        .agg(Nuitees=("Nuitees", "sum"))
    )
    if monthly_totals.empty:
        return pd.DataFrame()

    monthly_totals["Total_Nuitees"] = monthly_totals.groupby(
        "Region_Key"
    )["Nuitees"].transform("sum")
    monthly_totals["Part_mensuelle_pct"] = (
        monthly_totals["Nuitees"] / monthly_totals["Total_Nuitees"] * 100
    )
    profiles = (
        monthly_totals.groupby(
            ["Region_Key", "Region_Affichee"],
            as_index=False,
            observed=True,
        )
        .agg(
            Amplitude_pp=(
                "Part_mensuelle_pct",
                lambda values: values.max() - values.min(),
            ),
        )
    )
    metadata = (
        monthly.groupby("Region_Key", as_index=False, observed=True)
        .agg(
            Typologie=("Typologie", "first"),
            Atouts_Cles=("Atouts_Cles", "first"),
        )
    )
    return profiles.merge(metadata, on="Region_Key", how="left")


def _select_inspiration_regions(
    profiles: pd.DataFrame,
    target_key: str,
) -> tuple[pd.Series | None, pd.DataFrame]:
    """Priorise les régions de même typologie et/ou plus régulières."""
    target_rows = profiles[profiles["Region_Key"].eq(target_key)]
    if target_rows.empty:
        return None, pd.DataFrame()

    target = target_rows.iloc[0]
    others = profiles[profiles["Region_Key"].ne(target_key)].copy()
    if others.empty:
        return target, others

    same_typology = (
        others["Typologie"].eq(target["Typologie"])
        if pd.notna(target["Typologie"])
        else pd.Series(False, index=others.index)
    )
    more_regular = others["Amplitude_pp"] < target["Amplitude_pp"]
    others["Priorite"] = 3
    others.loc[same_typology & more_regular, "Priorite"] = 0
    others.loc[~same_typology & more_regular, "Priorite"] = 1
    others.loc[same_typology & ~more_regular, "Priorite"] = 2
    others = others.sort_values(
        ["Priorite", "Amplitude_pp", "Region_Affichee"]
    ).head(3)
    return target, others


def _recommendation_text(
    quiet_month_names: list[str],
    target_typology: str,
    reference_region: pd.Series | None,
) -> str:
    """Construit des pistes d'action à tester, sans les présenter comme des prévisions."""
    quiet_period = ", ".join(quiet_month_names)
    recommendations = [
        (
            f"Tester pendant {quiet_period} une offre de séjour thématique ou "
            f"combinée adaptée au profil {target_typology.lower()} de la région."
        )
    ]
    if reference_region is not None:
        ref_atouts = reference_region["Atouts_Cles"]
        ref_asset = (
            str(ref_atouts).split(",")[0].strip()
            if pd.notna(ref_atouts)
            else "son offre régionale"
        )
        recommendations.append(
            f"S'inspirer de {_region_label(reference_region['Region_Affichee'])} "
            f"et de son positionnement autour de {ref_asset.lower()}, en l'adaptant "
            "aux ressources et à la clientèle locales."
        )
    recommendations.append(
        "Mesurer le résultat mois par mois avec les nuitées et les arrivées, puis "
        "comparer les observations à la moyenne historique avant d'élargir l'offre."
    )
    return "\n".join(f"- {recommendation}" for recommendation in recommendations)


def main() -> None:
    """Affiche le scénario hors-saison et les recommandations régionales."""
    render_accessibility_control()
    try:
        data = load_data()
    except (FileNotFoundError, ValueError) as error:
        st.error(str(error))
        render_source_note()
        st.stop()

    years = sorted(data["Annee"].dropna().astype(int).unique().tolist())
    if not years:
        st.warning("Aucune année de données disponible pour le simulateur.")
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
    available_regions = sorted(label_to_key)
    default_region = next(
        (
            key_to_label[key]
            for key in DEFAULT_REGION_KEYS
            if key in key_to_label
        ),
        available_regions[0] if available_regions else None,
    )
    key_to_region_name = (
        data[["Region_Key", "Region_Nom"]]
        .drop_duplicates("Region_Key")
        .set_index("Region_Key")["Region_Nom"]
        .to_dict()
    )
    available_region_names = list(key_to_region_name.values())
    fallback_region = (
        key_to_region_name.get(_region_key(default_region))
        if default_region is not None
        else None
    )
    shared_region = sync_selected_region(
        available_region_names,
        fallback=fallback_region,
    )
    shared_region_label = (
        key_to_label.get(_region_key(shared_region))
        if shared_region is not None
        else None
    )
    shared_years = sync_shared_year_range(years)
    if shared_years is None:
        st.stop()
    st.session_state["recommendations_years"] = shared_years
    if available_regions and (
        st.session_state.get("recommendations_region") not in available_regions
        or st.session_state.get("_recommendations_shared_region") != shared_region
    ):
        st.session_state["recommendations_region"] = (
            shared_region_label or default_region
        )

    with st.sidebar:
        st.subheader("Filtres du simulateur")
        selected_years = st.slider(
            "Période d'analyse",
            min_value=years[0],
            max_value=years[-1],
            step=1,
            key="recommendations_years",
            on_change=update_shared_year_range,
            args=("recommendations_years", years),
        )
        if available_regions:
            selected_region = st.selectbox(
                "Région cible",
                options=available_regions,
                key="recommendations_region",
            )
            selected_region_name = key_to_region_name[
                label_to_key[selected_region]
            ]
            selected_region_name = sync_selected_region(
                available_region_names,
                candidate=selected_region_name,
                fallback=fallback_region,
            )
            st.session_state["_recommendations_shared_region"] = (
                selected_region_name
            )
        else:
            selected_region = None

    start_year, end_year = selected_years
    period = (
        str(start_year)
        if start_year == end_year
        else f"{start_year}–{end_year}"
    )
    render_journey_banner(3)
    st.title("Simulateur Hors-Saison & Recommandations Stratégiques")
    st.info(
        "Objectif : Simuler l'impact d'une hausse de fréquentation pendant les "
        "4 mois les plus creux d'une région et identifier des pistes d'inspiration "
        "auprès d'autres régions suisses."
    )

    if selected_region is None:
        st.warning("Aucune région touristique n'est disponible.")
        render_source_note()
        return

    target_key = label_to_key[selected_region]
    filtered = data[
        data["Annee"].between(start_year, end_year)
        & data["Region_Key"].eq(target_key)
    ].copy()
    monthly_target = _monthly_data(filtered)
    if monthly_target.empty:
        st.info(
            f"Aucune donnée mensuelle disponible pour {selected_region} sur "
            f"la période {period}."
        )
        render_source_note()
        return

    st.subheader(f"Simulation pour {selected_region} — Période {period}")
    historical = (
        monthly_target.groupby("Mois_No")["Nuitees"]
        .mean()
        .reindex(range(1, 13))
    )
    observed_months = historical.dropna()
    if observed_months.empty:
        st.info("Les données mensuelles ne permettent pas de construire une simulation.")
        render_source_note()
        return
    if len(observed_months) < 12:
        missing_months = [
            MONTH_LABELS[month]
            for month in range(1, 13)
            if month not in observed_months.index
        ]
        st.warning(
            "Données mensuelles incomplètes : "
            + ", ".join(missing_months)
            + " ne sont pas inclus dans le classement ni dans les totaux simulés."
        )

    quiet_months = observed_months.nsmallest(min(4, len(observed_months))).index.tolist()
    quiet_months.sort()
    quiet_month_names = [MONTH_LABELS[month] for month in quiet_months]
    quiet_month_details = [
        f"{MONTH_LABELS[month]} ({_format_number(historical.loc[month])} nuitées moyennes)"
        for month in quiet_months
    ]
    st.info(
        f"**Mois les moins fréquentés pour {selected_region} :** "
        + ", ".join(quiet_month_details)
        + ". Le classement se base sur la moyenne des nuitées mensuelles observées "
        "sur la période sélectionnée."
    )

    increase_pct = st.slider(
        "Hypothèse : Augmentation des nuitées en basse saison (%)",
        min_value=0,
        max_value=100,
        value=20,
        step=5,
        key="recommendations_increase_pct",
    )
    simulated = historical.copy()
    simulated.loc[quiet_months] = historical.loc[quiet_months] * (
        1 + increase_pct / 100
    )
    historical_total = historical.sum(min_count=1)
    simulated_total = simulated.sum(min_count=1)
    estimated_gain = simulated_total - historical_total

    kpi_columns = st.columns(3)
    kpi_columns[0].metric(
        "Total annuel moyen Historique",
        _format_number(historical_total),
        help=(
            "Somme des moyennes mensuelles historiques de janvier à décembre "
            "sur la période sélectionnée. Si des mois manquent, le total est partiel."
        ),
    )
    kpi_columns[1].metric(
        "Total annuel moyen Simulé",
        _format_number(simulated_total),
        help=(
            "Total historique moyen avec la hausse appliquée uniquement aux "
            "quatre mois les moins fréquentés disponibles."
        ),
    )
    kpi_columns[2].metric(
        "Gain annuel estimé (nuitées)",
        _format_number(estimated_gain),
        delta=f"+{_format_number(estimated_gain)} nuitées",
        help=(
            "Différence entre le total annuel moyen simulé et historique. "
            "Il s'agit d'un scénario, pas d'une prévision."
        ),
    )

    simulation_data = pd.DataFrame(
        {
            "Mois_No": range(1, 13),
            "Nuitees_Historiques": historical.to_numpy(),
            "Nuitees_Simulees": simulated.to_numpy(),
        }
    )
    simulation_data["Mois_Nom"] = simulation_data["Mois_No"].map(MONTH_LABELS)
    chart_data = simulation_data.melt(
        id_vars=["Mois_No", "Mois_Nom"],
        value_vars=["Nuitees_Historiques", "Nuitees_Simulees"],
        var_name="Scenario",
        value_name="Nuitees",
    )
    chart_data["Scenario"] = chart_data["Scenario"].replace(
        {
            "Nuitees_Historiques": "Historique",
            "Nuitees_Simulees": "Simulation",
        }
    )
    chart_data["Mois_Nom"] = pd.Categorical(
        chart_data["Mois_Nom"],
        categories=MONTH_NAMES,
        ordered=True,
    )
    st.markdown(
        f"**Historique et simulation mensuelle — {selected_region} ({period})**"
    )
    st.caption(
        "Objectif visé : estimer le gain potentiel d'une hausse des nuitées "
        "pendant les mois les moins fréquentés, sans modifier les autres mois."
    )
    figure = px.bar(
        chart_data,
        x="Mois_Nom",
        y="Nuitees",
        color="Scenario",
        barmode="group",
        category_orders={
            "Mois_Nom": MONTH_NAMES,
            "Scenario": ["Historique", "Simulation"],
        },
        color_discrete_map={
            "Historique": "#7F8C8D",
            "Simulation": "#D55E00",
        },
        hover_data={"Nuitees": ":,.0f", "Mois_No": False},
        labels={
            "Mois_Nom": "Mois",
            "Nuitees": "Nuitées moyennes par mois",
            "Scenario": "Scénario",
        },
    )
    figure.update_layout(
        height=440,
        barmode="group",
        xaxis={"categoryorder": "array", "categoryarray": MONTH_NAMES},
        yaxis={"tickformat": ",.0f", "title": "Nuitées moyennes par mois"},
        legend_title_text="",
    )
    st.plotly_chart(style_plotly_figure(figure), width="stretch")
    st.caption(
        "Les barres grises représentent la moyenne historique des nuitées par mois. "
        "Les barres orange appliquent la hausse choisie aux seuls mois creux ; "
        "les autres mois restent inchangés."
    )
    st.caption(
        "Ce scénario suppose que la hausse hypothétique est atteinte sans contrainte "
        "de capacité. Il ne constitue pas une prévision."
    )

    st.subheader("Comment atteindre cet objectif ? (Inspiration des autres régions)")
    target_profile_rows = data[data["Region_Key"].eq(target_key)]
    target_typology = (
        str(target_profile_rows["Typologie"].dropna().iloc[0])
        if not target_profile_rows["Typologie"].dropna().empty
        else "Non renseignée"
    )
    target_atouts = (
        str(target_profile_rows["Atouts_Cles"].dropna().iloc[0])
        if not target_profile_rows["Atouts_Cles"].dropna().empty
        else "Atouts non documentés."
    )
    st.markdown(
        f"**Profil de {selected_region} — {target_typology}**  \n"
        f"**Atouts clés :** {target_atouts}"
    )

    monthly_all_regions = _monthly_data(
        data[data["Annee"].between(start_year, end_year)]
    )
    profiles = _regional_profiles(monthly_all_regions)
    _, inspiration_regions = _select_inspiration_regions(
        profiles,
        target_key,
    )
    if inspiration_regions.empty:
        st.info("Aucune autre région ne dispose de données mensuelles comparables.")
        reference_region = None
    else:
        st.markdown(
            "Les régions ci-dessous sont proposées pour leurs profils similaires "
            "ou leur saisonnalité plus régulière. Le rapprochement sert à inspirer "
            "des pistes, pas à attribuer un effet causal aux atouts."
        )
        reference_region = inspiration_regions.iloc[0]
        recommendation_columns = st.columns(len(inspiration_regions))
        for column, (_, profile) in zip(
            recommendation_columns,
            inspiration_regions.iterrows(),
        ):
            with column:
                st.markdown(f"**{profile['Region_Affichee']}**")
                st.caption(
                    f"{profile['Typologie']} · Amplitude saisonnière : "
                    f"{profile['Amplitude_pp']:.1f} points"
                )
                st.write(
                    profile["Atouts_Cles"]
                    if pd.notna(profile["Atouts_Cles"])
                    else "Atouts non documentés."
                )
    st.success(
        "**Pistes à tester pendant "
        + ", ".join(quiet_month_names)
        + " :**\n\n"
        + _recommendation_text(
            quiet_month_names,
            target_typology,
            reference_region,
        )
    )
    st.caption(
        "Évaluez chaque action à partir des nuitées et des arrivées observées après "
        "sa mise en œuvre ; une hausse simulée ne garantit pas une hausse réelle."
    )
    render_source_note()
    render_page_transition(
        "pages/A_propos.py",
        "4. Méthodologie & Sources",
        "Consultez les sources, les limites et les choix méthodologiques.",
    )


if __name__ == "__main__":
    main()
