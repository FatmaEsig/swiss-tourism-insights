"""Documentation des sources, méthodes et modalités de reproduction du projet."""

import streamlit as st

from src.dashboard_utils import render_accessibility_control


render_accessibility_control()
st.title("Sources et méthode")
st.subheader("Objectifs du projet et questions métier")
st.table(
    [
        {
            "Objectif": "1. Diagnostiquer une région",
            "Page et visualisations": (
                "Diagnostic régional : carte, indicateurs, clientèle et profil "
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
                "Comparaison des régions : courbes mensuelles, heatmap et barres "
                "de clientèle"
            ),
            "Question métier": (
                "Quelles régions ont des profils saisonniers ou des clientèles "
                "comparables ?"
            ),
        },
        {
            "Objectif": "3. S'inspirer d'autres régions",
            "Page et visualisations": (
                "Comparaison des régions : tableau des régions au même profil"
            ),
            "Question métier": (
                "Quelles régions au même profil ont une fréquentation plus "
                "régulière sur l'année ?"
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

        - `data/raw/OFS_offre_demande.xlsx` :
        [Lien vers les données d'offre/demande](https://www.pxweb.bfs.admin.ch/pxweb/fr/px-x-1003020000_203/-/px-x-1003020000_203.px/)

        - `data/raw/OFS_provenance.xlsx` :
        [Lien vers les données de provenance](https://www.pxweb.bfs.admin.ch/pxweb/fr/px-x-1003020000_103/-/px-x-1003020000_103.px/)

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
        - **Part mensuelle des nuitées :** moyenne des nuitées pour un mois donné, 
          rapportée à la somme des moyennes mensuelles des douze mois. 
          Les douze parts totalisent 100 %.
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

        ### Année 2026 incomplète

        Les données de 2026 s'arrêtent en août. Les profils de saisonnalité sont donc 
        calculés à partir des moyennes mensuelles des années disponibles, 
        afin de limiter l'effet des mois manquants en 2026.

        ### Météo et prix hôteliers

        Les variables météorologiques et les prix hôteliers n'ont pas été intégrés au 
        projet, faute de disposer, dans le périmètre de cette étude, de séries suffisamment 
        fines, homogènes et fiables à la fois par mois et par région pour les rapprocher 
        des données HESTA.

        ### Règles d'interprétation

        - Les lignes annuelles (`Mois_No == 0`) récapitulent les lignes mensuelles.
          Les analyses de saisonnalité utilisent uniquement les mois 1 à 12 afin
          d'éviter le double comptage.
        - Le total national « Suisse » n'est pas ajouté aux totaux des régions.
        - Les atouts régionaux sont descriptifs et ne prouvent pas qu'un événement,
          une attraction ou une offre particulière cause un niveau de fréquentation.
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
        rendu. Les interprétations sont établies à partir des données disponibles 
        et doivent être considérées en tenant compte des limites des données et 
        du contexte étudié.

        ### Responsabilité de l'équipe
        Les choix méthodologiques, les traitements de données et les résultats 
        présentés dans l'application restent sous la responsabilité de l'équipe 
        du projet.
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
        Exécutez les commandes depuis la **racine du dépôt**. Il faut Python 3.11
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
