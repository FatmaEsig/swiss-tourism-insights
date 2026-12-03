"""Catalogue régional d'activités et de manifestations touristiques."""

from __future__ import annotations

import re
import unicodedata

import pandas as pd
import streamlit as st


ACTIVITY_SEASONS = ("Toutes", "Hiver", "Printemps", "Été", "Automne")
ACTIVITY_CATEGORIES = ("Toutes", "Culture", "Événements", "Sports")

REGIONAL_ACTIVITY_CATALOG: dict[str, list[tuple[str, str, str]]] = {
    "suisse": [
        ("Toutes saisons", "Culture", "Musée national suisse, Zurich"),
        ("Hiver", "Événements", "Marchés de Noël, Zurich et Bâle"),
        ("Printemps", "Événements", "Sechseläuten, vieille ville de Zurich"),
        ("Été", "Événements", "Fête nationale suisse, célébrations au Rütli"),
        ("Automne", "Événements", "OLMA, Saint-Gall"),
        ("Hiver", "Sports", "Ski alpin, domaines des Alpes suisses"),
        ("Printemps", "Sports", "Vélo le long de la Route du Rhône"),
        ("Été", "Sports", "Randonnée dans le Parc national suisse, Zernez"),
        ("Automne", "Sports", "Randonnée dans les vignobles de Lavaux"),
    ],
    "grisons": [
        ("Toutes saisons", "Culture", "Musée Kirchner, Davos"),
        ("Hiver", "Événements", "Arosa Humorfestival, Arosa"),
        ("Printemps", "Événements", "Chalandamarz, villages de l'Engadine"),
        ("Été", "Événements", "Davos Festival, Davos"),
        ("Automne", "Événements", "Fête de la désalpe, villages de l'Engadine"),
        ("Hiver", "Sports", "Ski sur le domaine de Davos-Klosters"),
        ("Printemps", "Sports", "Randonnée autour de Pontresina"),
        ("Été", "Sports", "Sentiers du Parc national suisse, Zernez"),
        ("Automne", "Sports", "Vélo et randonnée autour de Flims-Laax"),
    ],
    "region zurichoise": [
        ("Toutes saisons", "Culture", "Lindt Home of Chocolate, Kilchberg"),
        ("Hiver", "Événements", "Marché de Noël de la gare centrale, Zurich"),
        ("Printemps", "Événements", "Sechseläuten, vieille ville de Zurich"),
        ("Été", "Événements", "Street Parade, Zurich"),
        ("Automne", "Événements", "Zurich Film Festival, Zurich"),
        ("Hiver", "Sports", "Patinage à la patinoire du Dolder, Zurich"),
        ("Printemps", "Sports", "Vélo au bord du lac de Zurich"),
        ("Été", "Sports", "Baignade et navigation sur le lac de Zurich"),
        ("Automne", "Sports", "Randonnée sur l'Uetliberg, Zurich"),
    ],
    "lucerne lac des quatre cantons": [
        ("Toutes saisons", "Culture", "Musée des transports, Lucerne"),
        ("Hiver", "Événements", "Carnaval de Lucerne, centre-ville"),
        ("Printemps", "Événements", "Lucerne Festival de printemps, Lucerne"),
        ("Été", "Événements", "Luzern Live, bord du lac à Lucerne"),
        ("Automne", "Événements", "SwissCityMarathon, Lucerne"),
        ("Hiver", "Sports", "Ski et neige sur le Titlis, Engelberg"),
        ("Printemps", "Sports", "Vélo le long du lac des Quatre-Cantons"),
        ("Été", "Sports", "Sports nautiques sur le lac des Quatre-Cantons"),
        ("Automne", "Sports", "Randonnée sur le Pilate, Alpnach / Lucerne"),
    ],
    "region baloise": [
        ("Toutes saisons", "Culture", "Fondation Beyeler, Riehen"),
        ("Hiver", "Événements", "Carnaval de Bâle, centre-ville"),
        ("Printemps", "Événements", "Foire de printemps de Bâle, Bâle"),
        ("Été", "Événements", "Art Basel, Bâle"),
        ("Automne", "Événements", "Foire d'automne de Bâle, Bâle"),
        ("Hiver", "Sports", "Patinage à la patinoire St. Jakob-Arena, Bâle"),
        ("Printemps", "Sports", "Vélo le long du Rhin, Bâle"),
        ("Été", "Sports", "Baignade dans le Rhin, Bâle"),
        ("Automne", "Sports", "Randonnée dans les collines du Baselbiet"),
    ],
    "region berne": [
        ("Toutes saisons", "Culture", "Zentrum Paul Klee et vieille ville, Berne"),
        ("Hiver", "Événements", "Marchés de Noël, Münsterplatz, Berne"),
        ("Printemps", "Événements", "Grand Prix de Berne, Berne"),
        ("Été", "Événements", "Gurtenfestival, Gurten près de Berne"),
        ("Automne", "Événements", "Zibelemärit, vieille ville de Berne"),
        ("Hiver", "Sports", "Ski dans la région de la Jungfrau"),
        ("Printemps", "Sports", "Vélo dans la région de Berne"),
        ("Été", "Sports", "Randonnée dans la vallée de Lauterbrunnen"),
        ("Automne", "Sports", "Randonnée au bord du lac de Thoune"),
    ],
    "jura trois lacs": [
        ("Toutes saisons", "Culture", "Laténium, Hauterive près de Neuchâtel"),
        ("Hiver", "Événements", "Carnaval de Bienne, centre-ville"),
        ("Printemps", "Événements", "Caves ouvertes du Littoral neuchâtelois"),
        ("Été", "Événements", "Fête de la musique, Neuchâtel"),
        ("Automne", "Événements", "Fête des Vendanges, Neuchâtel"),
        ("Hiver", "Sports", "Ski de fond aux Bugnenets-Savagnières"),
        ("Printemps", "Sports", "Vélo au bord du lac de Bienne"),
        ("Été", "Sports", "Voile sur le lac de Neuchâtel"),
        ("Automne", "Sports", "Randonnée au Creux du Van, Val-de-Travers"),
    ],
    "vaud": [
        ("Toutes saisons", "Culture", "Château de Chillon, Veytaux / Montreux"),
        ("Hiver", "Événements", "Marché de Noël Montreux Noël, Montreux"),
        ("Printemps", "Événements", "Cully Jazz Festival, Cully / Lavaux"),
        ("Été", "Événements", "Montreux Jazz Festival, Montreux"),
        ("Automne", "Événements", "Fête des Vendanges, Lutry"),
        ("Hiver", "Sports", "Ski aux Diablerets, Alpes vaudoises"),
        ("Printemps", "Sports", "Randonnée dans les vignobles de Lavaux"),
        ("Été", "Sports", "Voile et paddle sur le Léman, Lausanne / Vevey"),
        ("Automne", "Sports", "Randonnée des vendanges, Lavaux"),
    ],
    "geneve": [
        ("Toutes saisons", "Culture", "Musée Patek Philippe, Genève"),
        ("Hiver", "Événements", "Fête de l'Escalade, vieille ville de Genève"),
        ("Printemps", "Événements", "Marathon de Genève, Genève"),
        ("Été", "Événements", "Fête de la musique, Genève"),
        ("Automne", "Événements", "Geneva International Film Festival, Genève"),
        ("Hiver", "Sports", "Patinage à la patinoire des Vernets, Genève"),
        ("Printemps", "Sports", "Vélo sur les rives du Léman, Genève"),
        ("Été", "Sports", "Voile et paddle sur le Léman, Genève"),
        ("Automne", "Sports", "Promenade au bord du lac et dans les parcs, Genève"),
    ],
    "valais": [
        ("Toutes saisons", "Culture", "Matterhorn Museum, Zermatt"),
        ("Hiver", "Événements", "Carnaval de Sion, Sion"),
        ("Printemps", "Événements", "Zermatt Unplugged, Zermatt"),
        ("Été", "Événements", "Course Sierre-Zinal, Val d'Anniviers"),
        ("Automne", "Événements", "Foire du Valais, Martigny"),
        ("Hiver", "Sports", "Ski à Verbier, domaine des 4 Vallées"),
        ("Printemps", "Sports", "Randonnée dans les vignobles de Sion"),
        ("Été", "Sports", "Randonnée au glacier d'Aletsch, Bettmeralp"),
        ("Automne", "Sports", "Vélo le long de la Route du Rhône, Sion"),
    ],
    "tessin": [
        ("Toutes saisons", "Culture", "Swissminiatur, Melide"),
        ("Hiver", "Événements", "Carnaval Rabadan, Bellinzone"),
        ("Printemps", "Événements", "Fête des camélias, Locarno"),
        ("Été", "Événements", "Locarno Film Festival, Locarno"),
        ("Automne", "Événements", "Fêtes de la châtaigne, région de Lugano"),
        ("Hiver", "Sports", "Ski à Airolo, domaine de Pesciüm"),
        ("Printemps", "Sports", "Vélo au bord du lac Majeur, Locarno"),
        ("Été", "Sports", "Baignade et kayak sur le lac de Lugano"),
        ("Automne", "Sports", "Randonnée au Monte Brè, Lugano"),
    ],
    "suisse orientale": [
        ("Toutes saisons", "Culture", "Abbaye et bibliothèque, Saint-Gall"),
        ("Hiver", "Événements", "Marché de Noël, Saint-Gall"),
        ("Printemps", "Événements", "Marchés de printemps, Appenzell"),
        ("Été", "Événements", "St. Galler Festspiele, Saint-Gall"),
        ("Automne", "Événements", "OLMA, Saint-Gall"),
        ("Hiver", "Sports", "Ski au Flumserberg, Flums"),
        ("Printemps", "Sports", "Vélo au bord du lac de Constance"),
        ("Été", "Sports", "Baignade et voile sur le lac de Constance"),
        ("Automne", "Sports", "Randonnée dans le massif de l'Alpstein"),
    ],
    "fribourg": [
        (
            "Toutes saisons",
            "Culture",
            "Maison du Gruyère, Gruyères ; vieille ville de Fribourg",
        ),
        ("Hiver", "Événements", "Marché de Noël, vieille ville de Fribourg"),
        ("Printemps", "Événements", "Festival international du film de Fribourg"),
        ("Été", "Événements", "Belluard Bollwerk Festival, Fribourg"),
        ("Automne", "Événements", "Bénichon et désalpe, région de Gruyères"),
        ("Hiver", "Sports", "Ski au Moléson, Gruyères"),
        ("Printemps", "Sports", "Randonnée autour de la Gruyère"),
        ("Été", "Sports", "Randonnée dans les Préalpes fribourgeoises"),
        ("Automne", "Sports", "Vélo autour du lac de la Gruyère"),
    ],
    "region argovie et soleure": [
        (
            "Toutes saisons",
            "Culture",
            "Château de Hallwyl, Seengen ; vieille ville de Soleure",
        ),
        ("Hiver", "Événements", "Journées de Soleure, Soleure"),
        ("Printemps", "Événements", "Marchés de printemps, Baden"),
        ("Été", "Événements", "Solothurn Classics, Soleure"),
        ("Automne", "Événements", "Foire d'automne, Baden"),
        ("Hiver", "Sports", "Ski de fond au Passwang, Jura soleurois"),
        ("Printemps", "Sports", "Vélo le long de l'Aar, Soleure"),
        ("Été", "Sports", "Baignade dans l'Aar, Soleure"),
        ("Automne", "Sports", "Randonnée dans le Jura soleurois"),
    ],
}


def _normalise_region_name(region_name: str) -> str:
    """Normalise un nom régional pour retrouver sa clé catalogue."""
    normalized = unicodedata.normalize(
        "NFKD",
        region_name.casefold().replace("\ufffd", "e"),
    )
    normalized = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return re.sub(r"[^\w]+", " ", normalized).strip()


def get_region_activities(
    region_name: str,
    season: str = "Toutes",
    category: str = "Toutes",
) -> pd.DataFrame:
    """Retourne les activités de la région correspondant aux filtres."""
    region_key = _normalise_region_name(region_name)
    if region_key == "region beloise":
        region_key = "region baloise"

    columns = ["Activité ou lieu", "Saison", "Catégorie"]
    offers = REGIONAL_ACTIVITY_CATALOG.get(region_key, [])
    activities = pd.DataFrame.from_records(
        [
            {
                "Activité ou lieu": name,
                "Saison": offer_season,
                "Catégorie": offer_category,
            }
            for offer_season, offer_category, name in offers
        ],
        columns=columns,
    )
    if season != "Toutes":
        activities = activities[
            activities["Saison"].isin((season, "Toutes saisons"))
        ]
    if category != "Toutes":
        activities = activities[activities["Catégorie"].eq(category)]
    return activities.reset_index(drop=True)


def _toggle_activities_section() -> None:
    """Inverse l'état d'ouverture du panneau d'activités."""
    st.session_state["activities_section_open"] = not st.session_state.get(
        "activities_section_open", False
    )


def render_activities_section(region_name: str, region_label: str) -> None:
    """Affiche à la demande les activités emblématiques de la région."""
    st.session_state.setdefault("activities_section_open", False)
    is_open = st.session_state["activities_section_open"]
    button_label = (
        f"Masquer les activités & événements — {region_label}"
        if is_open
        else f"Voir les activités & événements — {region_label}"
    )
    st.button(
        button_label,
        key="activities_section_toggle",
        on_click=_toggle_activities_section,
    )
    if not st.session_state["activities_section_open"]:
        return

    season_column, category_column = st.columns(2)
    with season_column:
        season = st.selectbox(
            "Saison",
            options=ACTIVITY_SEASONS,
            key="activities_season",
        )
    with category_column:
        category = st.selectbox(
            "Catégorie",
            options=ACTIVITY_CATEGORIES,
            key="activities_category",
        )

    activities = get_region_activities(region_name, season, category)
    st.caption(
        "Sélection d'attractions et d'événements emblématiques de la région pour "
        "contextualiser l'offre touristique selon les saisons "
        "(source : offices du tourisme régionaux / Suisse Tourisme)."
    )
    if activities.empty:
        st.info("Aucune activité ne correspond à ces filtres pour cette région.")
        return
    st.dataframe(activities, hide_index=True, width="stretch")
