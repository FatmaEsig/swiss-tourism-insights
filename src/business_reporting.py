"""Indicateurs métier de fréquentation, de capacité et de saisonnalité."""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.dashboard_utils import MONTH_NAMES, format_number, style_plotly_figure


CAPACITY_COLUMNS = (
    ("Lits", "Lits"),
    ("Chambres", "Chambres"),
    ("Etablissements", "Établissements"),
)
CLIENTELE_COLUMNS = (
    ("Suisse_Nuitees", "Résidents suisses", "#0072B2"),
    ("Etranger_Nuitees", "Visiteurs étrangers", "#D55E00"),
)


@dataclass(frozen=True)
class RegionalBusinessReport:
    """Mesures mensuelles consolidées pour une région et une période."""

    nights: float | None
    arrivals: float | None
    average_occupancy: float | None
    average_stay: float | None
    capacities: tuple[tuple[str, float], ...]
    unavailable_capacities: tuple[str, ...]
    monthly_profile: pd.DataFrame
    strongest_month: int | None
    weakest_month: int | None
    low_months: tuple[int, ...]
    low_months_share_pct: float | None


def _normalise_text(value: object) -> str:
    """Uniformise accents et séparateurs pour reconnaître la ligne nationale."""
    text = unicodedata.normalize("NFKD", str(value).casefold().replace("\ufffd", "e"))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", text)


def _sum(values: pd.Series) -> float:
    """Somme les valeurs disponibles sans convertir une série vide en zéro."""
    return values.sum(min_count=1)


def _optional_float(value: object) -> float | None:
    """Convertit une mesure en nombre ou en valeur absente."""
    return None if pd.isna(value) else float(value)


def _monthly_region_rows(data: pd.DataFrame, region_name: str) -> pd.DataFrame:
    """Garde uniquement les lignes mensuelles de la région, hors total Suisse."""
    required = {"Region_Nom", "Mois_No"}
    if not required.issubset(data.columns):
        return data.iloc[0:0].copy()

    rows = data.copy()
    region_names = rows["Region_Nom"].astype("string").str.strip()
    mask = region_names.eq(region_name) & ~region_names.map(
        lambda value: _normalise_text(value) == "suisse"
    )
    if "Region_Code" in rows.columns:
        region_codes = pd.to_numeric(rows["Region_Code"], errors="coerce")
        mask &= region_codes.ne(8100) | region_codes.isna()
    months = pd.to_numeric(rows["Mois_No"], errors="coerce")
    rows = rows.loc[mask & months.between(1, 12)].copy()
    rows["Mois_No"] = months.loc[rows.index].astype(int)

    aliases = {
        "Suisse_Nuitees": ("Suisse_Nuitees", "Suisse_Nuitées"),
        "Etranger_Nuitees": ("Etranger_Nuitees", "Etranger_Nuitées"),
    }
    for target, candidates in aliases.items():
        if target not in rows.columns:
            source = next((name for name in candidates if name in rows.columns), None)
            if source is not None:
                rows[target] = rows[source]

    for column in (
        "Annee",
        "Nuitees",
        "Arrivees",
        "Suisse_Nuitees",
        "Etranger_Nuitees",
        "Taux_occupation_chambres_pct",
        *(name for name, _ in CAPACITY_COLUMNS),
    ):
        if column in rows.columns:
            rows[column] = pd.to_numeric(rows[column], errors="coerce")

    if (
        "Etranger_Nuitees" not in rows.columns
        and {"Nuitees", "Suisse_Nuitees"}.issubset(rows.columns)
    ):
        rows["Etranger_Nuitees"] = (
            rows["Nuitees"] - rows["Suisse_Nuitees"]
        ).clip(lower=0)
    return rows


def _monthly_profile(rows: pd.DataFrame) -> pd.DataFrame:
    """Calcule les volumes mensuels moyens à partir des seules lignes mensuelles."""
    measures = [
        column
        for column in (
            "Nuitees",
            "Suisse_Nuitees",
            "Etranger_Nuitees",
        )
        if column in rows.columns
    ]
    profile = pd.DataFrame(
        index=pd.Index(range(1, 13), name="Mois_No"),
        columns=measures,
        dtype="float64",
    )
    if rows.empty or not measures:
        return profile

    group_columns = ["Mois_No"]
    if "Annee" in rows.columns:
        group_columns.insert(0, "Annee")
    year_month = (
        rows.groupby(group_columns, as_index=False)[measures]
        .agg(_sum)
    )
    calendar_month = year_month.groupby("Mois_No")[measures].mean()
    return calendar_month.reindex(range(1, 13)).rename_axis("Mois_No")


def build_regional_business_report(
    data: pd.DataFrame,
    region_name: str,
) -> RegionalBusinessReport:
    """Calcule des indicateurs de période sans agréger les totaux annuels."""
    rows = _monthly_region_rows(data, region_name)
    profile = _monthly_profile(rows)

    nights = _optional_float(_sum(rows["Nuitees"])) if "Nuitees" in rows else None
    arrivals = (
        _optional_float(_sum(rows["Arrivees"])) if "Arrivees" in rows else None
    )
    occupancy = (
        _optional_float(rows["Taux_occupation_chambres_pct"].mean())
        if "Taux_occupation_chambres_pct" in rows
        else None
    )
    average_stay = (
        nights / arrivals
        if nights is not None and arrivals is not None and arrivals > 0
        else None
    )

    capacities: list[tuple[str, float]] = []
    unavailable: list[str] = []
    for column, label in CAPACITY_COLUMNS:
        if column not in rows.columns or not rows[column].notna().any():
            unavailable.append(label)
            continue
        capacities.append((label, float(rows[column].mean())))

    monthly_nights = (
        profile["Nuitees"].dropna()
        if "Nuitees" in profile.columns
        else pd.Series(dtype="float64")
    )
    strongest_month = (
        int(monthly_nights.idxmax()) if not monthly_nights.empty else None
    )
    weakest_month = (
        int(monthly_nights.idxmin()) if not monthly_nights.empty else None
    )
    low_months: tuple[int, ...] = ()
    low_share: float | None = None
    if len(monthly_nights) == 12:
        lowest = monthly_nights.nsmallest(4)
        annual_nights = monthly_nights.sum(min_count=1)
        if annual_nights > 0:
            low_months = tuple(int(month) for month in lowest.index)
            low_share = float(lowest.sum(min_count=1) / annual_nights * 100)

    return RegionalBusinessReport(
        nights=nights,
        arrivals=arrivals,
        average_occupancy=occupancy,
        average_stay=average_stay,
        capacities=tuple(capacities),
        unavailable_capacities=tuple(unavailable),
        monthly_profile=profile,
        strongest_month=strongest_month,
        weakest_month=weakest_month,
        low_months=low_months,
        low_months_share_pct=low_share,
    )


def _format_measure(value: float | None, suffix: str = "") -> str:
    """Formate un indicateur absent sans afficher de zéro artificiel."""
    return f"{format_number(value)}{suffix}" if value is not None else "—"


def render_capacity_demand(report: RegionalBusinessReport) -> None:
    """Présente l'offre, la demande et le poids des mois creux à la demande."""
    with st.expander("Capacité vs fréquentation — Offre et demande", expanded=False):
        st.caption(
            "**Objectif visé :** mettre en regard les capacités mensuelles "
            "disponibles et la fréquentation observée, puis repérer le poids "
            "des périodes creuses."
        )
        capacity_column, demand_column = st.columns(2)
        with capacity_column:
            st.markdown("**Offre — capacité mensuelle moyenne**")
            if report.capacities:
                capacity_metrics = st.columns(len(report.capacities))
                for column, (label, value) in zip(
                    capacity_metrics, report.capacities
                ):
                    column.metric(label, format_number(value))
            if report.unavailable_capacities:
                unavailable = ", ".join(report.unavailable_capacities)
                st.info(f"Capacité non disponible pour : {unavailable}.")

        with demand_column:
            st.markdown("**Demande — période sélectionnée**")
            demand_metrics = st.columns(2)
            demand_metrics[0].metric("Nuitées", _format_measure(report.nights))
            demand_metrics[1].metric("Arrivées", _format_measure(report.arrivals))
            demand_metrics[0].metric(
                "Occupation moyenne",
                _format_measure(report.average_occupancy, " %"),
            )
            demand_metrics[1].metric(
                "Durée moyenne",
                _format_measure(report.average_stay, " nuits"),
            )
            if report.nights is None and report.arrivals is None:
                st.info("La fréquentation n'est pas disponible pour cette sélection.")

        if report.strongest_month is None or report.weakest_month is None:
            st.info("Les lignes mensuelles ne permettent pas de mesurer la saisonnalité.")
        elif report.low_months_share_pct is None:
            st.info(
                "Le poids des quatre mois les plus faibles nécessite des données "
                "disponibles pour les douze mois."
            )
        else:
            low_month_names = ", ".join(
                MONTH_NAMES[month - 1] for month in report.low_months
            )
            st.info(
                f"Les quatre mois les moins fréquentés ({low_month_names}) "
                f"concentrent **{report.low_months_share_pct:.1f} %** des nuitées "
                "mensuelles moyennes de l'année. "
                f"Mois le plus fort : **{MONTH_NAMES[report.strongest_month - 1]}**."
            )

        st.caption(
            "Méthode : capacités et taux d'occupation = moyennes des observations "
            "mensuelles disponibles ; nuitées et arrivées = sommes des lignes "
            "mensuelles ; durée de séjour = nuitées ÷ arrivées. Les données OFS "
            "décrivent l'offre et la fréquentation observées sans établir de "
            "causalité directe."
        )


def _clientele_share_sentence(report: RegionalBusinessReport) -> str:
    """Décrit les parts et les reculs relatifs du mois le plus faible."""
    profile = report.monthly_profile
    weak_month = report.weakest_month
    if weak_month is None or not all(
        column in profile.columns for column, _, _ in CLIENTELE_COLUMNS
    ):
        return (
            "La comparaison saisonnière des clientèles n'est pas disponible "
            "pour cette sélection."
        )

    weak_values = profile.loc[weak_month]
    swiss_value = _optional_float(weak_values["Suisse_Nuitees"])
    foreign_value = _optional_float(weak_values["Etranger_Nuitees"])
    if swiss_value is None or foreign_value is None:
        return (
            "La comparaison des clientèles du mois le plus faible n'est pas "
            "calculable avec les données disponibles."
        )

    total = swiss_value + foreign_value
    if total <= 0:
        return (
            "La répartition des clientèles du mois le plus faible n'est pas "
            "calculable avec les données disponibles."
        )
    swiss_share = swiss_value / total * 100
    foreign_share = foreign_value / total * 100

    declines: list[tuple[str, float]] = []
    for column, label, _ in CLIENTELE_COLUMNS:
        values = profile[column].dropna()
        baseline = _optional_float(values.mean())
        month_value = _optional_float(profile.loc[weak_month, column])
        if baseline is not None and baseline > 0 and month_value is not None:
            declines.append((label, (baseline - month_value) / baseline * 100))

    share_text = (
        f"En {MONTH_NAMES[weak_month - 1]}, les résidents suisses représentent "
        f"{swiss_share:.1f} % et les visiteurs étrangers {foreign_share:.1f} % "
        "des nuitées."
    )
    if len(declines) != 2:
        return share_text + " Le recul relatif par clientèle ne peut pas être comparé."

    label, decline = max(declines, key=lambda item: item[1])
    if decline <= 0:
        return share_text + " Aucune des deux séries n'est sous sa moyenne mensuelle."
    return (
        share_text
        + f" Le mois faible est davantage marqué par les {label.lower()} "
        f"({decline:.1f} % sous leur moyenne mensuelle sur la période)."
    )


def render_clientele_seasonality(report: RegionalBusinessReport) -> None:
    """Affiche les profils mensuels des clientèles avec une lecture factuelle."""
    with st.expander(
        "Saisonnalité de la clientèle suisse et étrangère",
        expanded=False,
    ):
        profile = report.monthly_profile
        available = [
            (column, label, color)
            for column, label, color in CLIENTELE_COLUMNS
            if column in profile.columns and profile[column].notna().any()
        ]
        if not available:
            st.info("Aucune donnée mensuelle de provenance n'est disponible.")
            return

        mode_options = ["Volume"]
        if len(available) == len(CLIENTELE_COLUMNS):
            mode_options.append("Part mensuelle (%)")
        mode = st.radio(
            "Affichage",
            options=mode_options,
            horizontal=True,
            key="business_clientele_view",
        )
        if len(available) < len(CLIENTELE_COLUMNS):
            st.info(
                "Une seule série de provenance est disponible ; la comparaison "
                "entre clientèles n'est pas possible."
            )

        figure = go.Figure()
        for column, label, color in available:
            values = profile[column]
            if mode == "Part mensuelle (%)":
                denominator = profile[
                    ["Suisse_Nuitees", "Etranger_Nuitees"]
                ].sum(axis=1, min_count=2)
                values = values.div(denominator.where(denominator > 0)) * 100
            figure.add_trace(
                go.Scatter(
                    x=MONTH_NAMES,
                    y=values.tolist(),
                    name=label,
                    mode="lines+markers",
                    line={"color": color, "width": 2},
                    connectgaps=False,
                    hovertemplate=(
                        "%{x}<br>"
                        + ("Part mensuelle : %{y:.1f} %" if mode != "Volume"
                           else "Nuitées moyennes : %{y:,.0f}")
                        + "<extra>%{fullData.name}</extra>"
                    ),
                )
            )
        figure.update_layout(
            height=360,
            hovermode="x unified",
            xaxis={"categoryorder": "array", "categoryarray": MONTH_NAMES},
            yaxis={
                "title": "Part des nuitées (%)"
                if mode == "Part mensuelle (%)"
                else "Nuitées moyennes par mois",
                "range": [0, 100] if mode == "Part mensuelle (%)" else None,
                "ticksuffix": "%" if mode == "Part mensuelle (%)" else "",
                "tickformat": ",.0f" if mode == "Volume" else ".1f",
            },
            legend_title_text="",
            margin={"t": 30, "b": 30},
        )
        st.plotly_chart(style_plotly_figure(figure), width="stretch")
        st.info(_clientele_share_sentence(report))
        st.caption(
            "Les volumes représentent la moyenne des nuitées de chaque mois "
            "calendaire sur la période choisie. En mode Part, chaque point indique "
            "la répartition des nuitées du mois entre les deux clientèles."
        )


def _summary_bullet_one(report: RegionalBusinessReport) -> str:
    """Construit le constat de fréquentation et de capacité."""
    details = [
        f"{_format_measure(report.nights)} nuitées",
        f"{_format_measure(report.arrivals)} arrivées",
        (
            f"séjour moyen de {_format_measure(report.average_stay, ' nuits')}"
        ),
        (
            f"occupation mensuelle moyenne de "
            f"{_format_measure(report.average_occupancy, ' %')}"
        ),
    ]
    if report.capacities:
        capacities = ", ".join(
            f"{format_number(value)} {label.lower()}"
            for label, value in report.capacities
        )
        details.append(f"capacité mensuelle moyenne : {capacities}")
    else:
        details.append("capacité non disponible")
    return "Fréquentation & capacité : " + " ; ".join(details) + "."


def _summary_bullet_two(report: RegionalBusinessReport) -> str:
    """Construit le constat sur les mois forts, faibles et creux."""
    if report.strongest_month is None or report.weakest_month is None:
        return (
            "Saisonnalité & mois creux : les lignes mensuelles ne permettent pas "
            "d'identifier les mois extrêmes."
        )
    text = (
        f"Saisonnalité & mois creux : mois fort "
        f"{MONTH_NAMES[report.strongest_month - 1]}, mois faible "
        f"{MONTH_NAMES[report.weakest_month - 1]}"
    )
    if report.low_months_share_pct is None:
        return text + " ; poids des quatre mois creux non calculable."
    months = ", ".join(MONTH_NAMES[month - 1] for month in report.low_months)
    return (
        text
        + f" ; les quatre mois les plus faibles ({months}) représentent "
        + f"{report.low_months_share_pct:.1f} % des nuitées mensuelles moyennes."
    )


def _summary_bullet_three(report: RegionalBusinessReport) -> str:
    """Construit la lecture clientèle et une piste d'inspiration prudente."""
    audience = _clientele_share_sentence(report)
    profile = report.monthly_profile
    if report.weakest_month is None:
        action = (
            "Piste d'inspiration : étudier une offre hors saison ancrée dans les "
            "atouts locaux, à valider avec les acteurs régionaux."
        )
    elif all(column in profile.columns for column, _, _ in CLIENTELE_COLUMNS):
        declines: list[tuple[str, float]] = []
        for column, label, _ in CLIENTELE_COLUMNS:
            values = profile[column].dropna()
            baseline = _optional_float(values.mean())
            weak_value = _optional_float(
                profile.loc[report.weakest_month, column]
            )
            if baseline is not None and baseline > 0 and weak_value is not None:
                declines.append((label, (baseline - weak_value) / baseline * 100))
        if len(declines) == 2:
            audience_group, decline = max(declines, key=lambda item: item[1])
            if decline > 0:
                target = (
                    "des offres accessibles aux résidents suisses"
                    if audience_group == "Visiteurs étrangers"
                    else "des séjours hors saison pour les visiteurs étrangers"
                )
                action = (
                    f"Piste à tester : renforcer {target}, en s'appuyant sur les "
                    "atouts locaux."
                )
            else:
                action = (
                    "Piste à tester : concevoir des offres hors saison pour les "
                    "deux clientèles, en s'appuyant sur les atouts locaux."
                )
        else:
            action = (
                "Piste d'inspiration : étudier une offre hors saison ancrée dans "
                "les atouts locaux, à valider avec les acteurs régionaux."
            )
    else:
        action = (
            "Piste d'inspiration : étudier une offre hors saison ancrée dans les "
            "atouts locaux, à valider avec les acteurs régionaux."
        )
    return f"Clientèle & piste d'action : {audience} {action}"


def render_executive_summary(
    report: RegionalBusinessReport,
    region_label: str,
    period_label: str,
) -> None:
    """Affiche trois constats factuels et leur version texte facile à copier."""
    bullets = (
        _summary_bullet_one(report),
        _summary_bullet_two(report),
        _summary_bullet_three(report),
    )
    summary_text = "\n".join(f"- {bullet}" for bullet in bullets)

    with st.container(border=True):
        st.subheader("Résumé exécutif de la sélection")
        st.caption(f"{region_label} · période {period_label}")
        for bullet in bullets:
            st.markdown(f"- {bullet}")
        with st.expander("Consulter ou copier le résumé texte"):
            st.code(summary_text, language=None)
