# Swiss Tourism Insights - Projet de Visualisation de Données

Application web interactive développée avec **Streamlit** et **Plotly** pour
analyser la fréquentation hôtelière en Suisse, comparer la saisonnalité des
régions et repérer celles dont la fréquentation est la plus régulière.

## Auteurs

- **Fatma AYDIN**
- **Tugba AYDIN**
- **Nolan ZOSSO**

Projet réalisé en **2026-2027**.

## Objectifs

L'application permet de :

- suivre les nuitées et les arrivées touristiques ;
- comparer les régions touristiques suisses ;
- analyser la part de clientèle suisse et étrangère ;
- étudier les profils de séjour ;
- visualiser la saisonnalité mensuelle ;
- trouver des régions au même profil, mais plus régulières sur l'année.

## Sources de données

Les données proviennent de l'**Office fédéral de la statistique (OFS)**, dans le
cadre de la **Statistique de l’hébergement touristique (HESTA)**.

Les deux fichiers bruts utilisés sont :

- `data/raw/OFS_offre_demande.xlsx` ;
- `data/raw/OFS_provenance.xlsx`.

Le projet prépare ces fichiers en :

1. gérant les en-têtes Excel complexes et les cellules fusionnées ;
2. normalisant les dimensions temporelles et géographiques ;
3. fusionnant les données d'offre, de demande et de provenance ;
4. ajoutant les coordonnées indicatives des régions ;
5. exportant le fichier maître `data/processed/master_data.csv`.

## Structure du projet

```text
swiss-tourism-insights/
│
├── app.py
├── requirements.txt
├── README.md
│
├── data/
│   ├── raw/
│   │   ├── OFS_offre_demande.xlsx
│   │   └── OFS_provenance.xlsx
│   │
│   ├── processed/
│   │   └── master_data.csv       # Généré par le script de préparation
│   │
│   └── geo/
│       └── suisse.geojson        # Contour de la Suisse (Natural Earth)
│
├── pages/
│   ├── A_propos.py
│   ├── Analyse.py
│   └── Diagnostic.py
│
├── src/
│   ├── activities.py
│   ├── business_reporting.py
│   ├── dashboard_utils.py
│   └── data_preparation.py
│
├── .streamlit/
│   └── config.toml               # Couleur des filtres
│
├── assets/
│   ├── logo.png
│   └── logo_sombre.png
│
├── docs/
│   └── choix_de_visualisation.md
│
└── tests/
    └── test_business_reporting.py
```

## Installation et exécution

### Prérequis

- Python 3.11 ou version ultérieure (testé avec 3.12) ;
- `pip` ;
- une connexion Internet lors de l'installation des dépendances.

### Étape 1 : Cloner le dépôt

```bash
git clone https://github.com/FatmaEsig/swiss-tourism-insights.git
cd swiss-tourism-insights
```

### Étape 2 : Créer et activer un environnement virtuel

Sous Windows PowerShell :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Sous macOS ou Linux :

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Étape 3 : Installer les dépendances

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Étape 4 : Régénérer le fichier maître (facultatif)

Le fichier `master_data.csv` est déjà dans le dépôt : vous pouvez passer à
l'étape 5. Cette commande le recrée à partir des fichiers OFS bruts.

```bash
python src/data_preparation.py
```

### Étape 5 : Lancer l'application

```bash
python -m streamlit run app.py
```

L'application s'ouvre ensuite dans le navigateur à l'adresse indiquée par
Streamlit, généralement `http://localhost:8501`.

## Navigation dans l'application

La navigation explicite de Streamlit guide l'utilisateur à travers trois pages :

1. **Diagnostic régional** : carte interactive, indicateurs, clientèle et
   saisonnalité d'une région ;
2. **Comparaison des régions** : profils saisonniers, structure de clientèle et
   régions dont s'inspirer ;
3. **Sources et méthode** : préparation, limites, transparence sur l'IA et
   guide de reproduction.

## Technologies utilisées

- **Python** : langage de développement ;
- **Pandas** : lecture, nettoyage, transformation et agrégation des données ;
- **Plotly** : visualisations interactives ;
- **Streamlit** : interface web et navigation ;
- **OpenPyXL** : lecture des fichiers Excel OFS.

## Définitions principales

- **Nuitée** : nuit passée par un client dans un établissement d'hébergement ;
- **Arrivée** : début du séjour d'un client ;
- **Durée moyenne** : nombre moyen de nuitées par arrivée, calculé par
  `Nuitées / Arrivées` ;
- **Taux d'occupation des chambres** : part des chambres disponibles occupées ;
- **Mois creux** : les quatre mois avec le moins de nuitées en moyenne pour la
  région sélectionnée.

## Limites

Les analyses décrivent les données historiques disponibles auprès de l'OFS.
Les coordonnées utilisées dans la carte sont des points indicatifs des régions
et ne représentent pas leurs frontières administratives ou touristiques.

Les données 2026 s'arrêtent en août : les profils mensuels utilisent des moyennes
par mois pour ne pas sous-estimer septembre à décembre.

Les atouts des régions sont décrits par l'équipe. Ils ne prouvent pas la cause
d'une meilleure fréquentation.
