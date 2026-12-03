"""Documentation des sources, méthodes et modalités de reproduction du projet."""

import streamlit as st

from src.dashboard_utils import render_accessibility_control


render_accessibility_control()
st.title("Méthodologie, Sources & Transparence (IA)")
st.info(
    "Cette page documente les données, les choix méthodologiques, l'usage des "
    "outils d'intelligence artificielle et les étapes nécessaires pour reproduire "
    "l'application localement."
)
st.subheader("Objectifs du projet et questions métier")
st.table(
    [
        {
            "Objectif": "1. Diagnostiquer une région",
            "Page et visualisations": (
                "Diagnostic régional — carte, indicateurs, clientèle et profil "
                "saisonnier"
            ),
            "Question métier": (
                "Quelle est la fréquentation de cette région, qui sont ses visiteurs "
                "et quand viennent-ils ?"
            ),
        },
        {
            "Objectif": "2. Comparer plusieurs régions",
            "Page et visualisations": (
                "Comparaison multi-régions — courbes mensuelles, heatmap et barres "
                "de clientèle"
            ),
            "Question métier": (
                "Quelles régions ont des profils saisonniers ou des clientèles "
                "comparables ?"
            ),
        },
        {
            "Objectif": "3. Simuler une action hors-saison",
            "Page et visualisations": (
                "Simulation & Pistes — mois creux, scénario de hausse et barres "
                "historique/simulation"
            ),
            "Question métier": (
                "Quel gain théorique représenterait une hausse ciblée pendant les "
                "mois les moins fréquentés ?"
            ),
        },
        {
            "Objectif": "4. S'inspirer et documenter",
            "Page et visualisations": (
                "Simulation & Pistes — atouts d'autres régions ; Méthodologie & "
                "Sources — documentation"
            ),
            "Question métier": (
                "Quelles pratiques peuvent inspirer une action locale, et quelles "
                "sont les limites des données et du scénario ?"
            ),
        },
    ]
)

sources_tab, scope_tab, ai_tab, guide_tab = st.tabs(
    [
        "Sources & Préparation des Données",
        "Limites & Choix de Périmètre",
        "Utilisation de l'IA",
        "Guide Technique & Reproductibilité",
    ]
)

with sources_tab:
    st.header("Sources et préparation des données")
    st.markdown(
        """
        **Source officielle :** Office fédéral de la statistique (OFS), Statistique
        de l'hébergement touristique (**HESTA**). Le projet utilise les fichiers
        OFS d'offre/demande et de provenance des hôtes :

        - `data/raw/OFS_offre_demande.xlsx` ;
        - `data/raw/OFS_provenance.xlsx`.

        Le pipeline `src/data_preparation.py` lit les dimensions et les mesures de
        ces classeurs. Les cellules fusionnées des dimensions sont propagées vers
        les lignes suivantes avec `ffill`.
        Les deux lignes d'en-tête du fichier de provenance sont aplaties pour
        produire des noms de colonnes distincts.

        Les fichiers sont nettoyés puis fusionnés en correspondance un-à-un sur
        l'année, le mois, le code de région et le nom de région. Le script ajoute
        des coordonnées indicatives pour Genève et la région zurichoise et enrichit
        les régions avec `Typologie` et `Atouts_Cles`. Il exporte ensuite
        `data/processed/master_data.csv` en UTF-8 avec BOM.
        """
    )
    st.warning(
        "La typologie et les atouts sont un enrichissement qualitatif du projet, "
        "pas des indicateurs mesurés ni des catégories officielles de l'OFS. "
        "Les coordonnées sont indicatives ; les points cartographiques ne "
        "représentent pas des frontières."
    )

    st.subheader("Notions utilisées")
    st.markdown(
        """
        - **Nuitée :** nuit passée par un hôte dans un établissement d'hébergement.
        - **Arrivée :** arrivée d'un hôte dans un établissement ; elle ne correspond
          pas à une nuitée.
        - **Durée moyenne estimée :** nuitées totales divisées par arrivées totales.
        - **Part mensuelle des nuitées :** nuitées du mois divisées par le total
          des nuitées de la région sur la période observée. Les parts des douze
          mois totalisent 100 % lorsque la période comprend des données pour
          chaque mois.
        """
    )
    st.caption(
        "La ligne nationale « Suisse » peut figurer dans le fichier maître comme "
        "référence. Elle est exclue des comparaisons entre régions pour éviter "
        "d'additionner le total national et ses composantes régionales."
    )

with scope_tab:
    st.header("Limites et choix de périmètre")
    st.markdown(
        """
        ### Données retenues

        L'analyse se concentre sur les flux d'hébergement (arrivées et nuitées),
        l'offre et les capacités disponibles, les taux d'occupation, la provenance
        des hôtes et les profils régionaux. Ces indicateurs permettent de comparer
        la fréquentation, sa saisonnalité et la structure de clientèle avec un
        périmètre commun aux régions.

        ### Météo et prix hôteliers

        Les variables météorologiques et les prix n'ont pas été intégrés :
        le projet n'a pas retenu de séries publiques présentant une couverture
        suffisamment fine, homogène et fiable à la fois par mois et par région
        pour les rapprocher des données HESTA. Leur absence limite l'analyse des
        facteurs explicatifs ; les écarts de fréquentation ne permettent donc pas,
        à eux seuls, de conclure à une relation de cause à effet.

        ### Règles d'interprétation

        - Les lignes annuelles (`Mois_No == 0`) récapitulent les lignes mensuelles.
          Les analyses de saisonnalité utilisent uniquement les mois 1 à 12 afin
          d'éviter le double comptage.
        - Le total national « Suisse » n'est pas ajouté aux totaux des régions.
        - Les atouts régionaux sont descriptifs et ne prouvent pas qu'un événement,
          une attraction ou une offre particulière cause un niveau de fréquentation.
        - Le simulateur applique une hausse hypothétique aux mois retenus comme
          creux. Il ne modélise ni les limites de capacité, ni les prix, ni les
          réactions des visiteurs ou les transferts de clientèle entre régions.
        """
    )

with ai_tab:
    st.header("Utilisation de l'intelligence artificielle")
    st.markdown(
        """
        ### Outils

        Le projet a utilisé un **assistant conversationnel fondé sur un modèle de
        langage (LLM)** ainsi que **GitHub Copilot dans Visual Studio Code** comme
        aides au développement.

        ### Contributions assistées

        Ces outils ont notamment aidé à structurer et relire le pipeline Pandas,
        proposer des visualisations Plotly et des interactions Streamlit, améliorer
        la lisibilité et l'ergonomie des pages, et préparer des explications
        méthodologiques.

        ### Vérification humaine

        Les propositions générées ne sont pas considérées comme des sources de
        données. L'équipe les a confrontées aux fichiers OFS et au code du projet,
        a vérifié les agrégations et les règles de calcul, a exécuté le pipeline
        et les pages, puis a ajusté les visualisations après inspection de leur
        rendu. Les interprétations et recommandations restent à valider avec les
        données et le contexte de terrain.
        """
    )
    st.caption(
        "Les données sources restent celles de l'OFS ; l'IA a servi d'assistance "
        "au développement et à la rédaction, pas de producteur des statistiques."
    )

with guide_tab:
    st.header("Guide technique et reproductibilité")
    st.markdown(
        """
        Exécutez les commandes depuis la **racine du dépôt**. Il faut Python 3.10
        ou une version ultérieure, `pip` et les deux classeurs OFS dans `data/raw/`.
        """
    )
    st.subheader("1. Créer l'environnement et installer les dépendances")
    st.code(
        """python --version
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt""",
        language="powershell",
    )
    st.caption(
        "Sous macOS ou Linux, activez l'environnement avec "
        "`source .venv/bin/activate`."
    )

    st.subheader("2. Générer le fichier maître")
    st.code("python src/data_preparation.py", language="powershell")
    st.markdown(
        "Le script lit `OFS_offre_demande.xlsx` et `OFS_provenance.xlsx`, puis "
        "crée ou met à jour `data/processed/master_data.csv`."
    )

    st.subheader("3. Lancer l'application")
    st.code("streamlit run app.py", language="powershell")
    st.markdown(
        "Streamlit affiche l'adresse locale de l'application dans le terminal "
        "(habituellement `http://localhost:8501`). Les pages complémentaires sont "
        "accessibles depuis le menu de navigation."
    )
