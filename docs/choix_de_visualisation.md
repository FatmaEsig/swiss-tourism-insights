# Justification des choix de visualisation

> Brouillon à relire et à compléter par l'équipe.

**Public cible :** hôteliers en Suisse.
**But :** comprendre la fréquentation de leur région et repérer les mois creux.

Les chapitres cités sont ceux du cours Information Visualization.

## Choix des graphiques

| Question de l'hôtelier | Graphique | Pourquoi |
|---|---|---|
| Où vont les visiteurs ? | Carte à points | La position montre la région, la taille les nuitées (quantité) et la couleur l'occupation (taux). Marques et canaux, ch. 4 |
| Quel est le poids de ma région ? | Barres horizontales triées | 13 régions : trop pour un camembert (3 à 8 parts, ch. 2). Triées, elles se lisent comme un classement |
| Qui sont-ils ? | Barres horizontales | Deux longueurs se comparent mieux que deux angles d'un camembert (ch. 2, note sur Tufte et Wainer) |
| De quels pays viennent-ils, et quand ? | Barres triées, puis barres par mois | 8 pays au plus (règle de 4 à 8 barres, ch. 2). Le choix d'un pays relie les deux graphiques (*connect*, Stasko, ch. 6) |
| Quand viennent-ils ? | Barres par mois et ligne de référence | Les barres montrent la région, la ligne la moyenne des autres |
| Ma région est-elle plus saisonnière que d'autres ? | Courbes en % | Une courbe montre une évolution dans le temps (ch. 2). Les % permettent de comparer des régions de tailles différentes |
| De quelles régions m'inspirer ? | Tableau | Peu de lignes, avec du texte et un seul chiffre : un graphique n'apporterait rien de plus |

## Texte et interaction

- **Mantra de Shneiderman (ch. 6) :** vue d'ensemble sur la carte, filtres par
  période et typologie, puis détails à la demande.
- **Détails à la demande :** les explications sont derrière un « ? » à côté du
  titre. Les tableaux détaillés sont dans des panneaux à ouvrir.
- **Data-ink ratio (Tufte, ch. 4) :** les sous-titres et les légendes qui
  répétaient le graphique ont été supprimés.

## Couleurs

| Couleur | Sens, identique sur toutes les pages |
|---|---|
| Bleu `#0072B2` | Résidents suisses |
| Orange `#D55E00` | Visiteurs étrangers |
| Violet `#8A63D2` | Région étudiée |
| Ligne pointillée noire (blanche en mode sombre) | Moyenne des autres régions |

- **Daltonisme (ch. 4) :** bleu et orange restent distincts, contrairement au
  rouge et au vert. L'échelle de la carte est Cividis, conçue pour le daltonisme.
- **Ne pas dépendre que de la couleur (ch. 4) :** chaque région a aussi un
  symbole différent sur les courbes.
- **Guider le regard (propriétés préattentives, ch. 4) :** dans le tableau, la
  ligne de la région étudiée a un fond violet clair.
- **Saisons en fond :** des teintes très claires regroupent les mois par saison
  (région commune, Gestalt). Chaque saison est aussi nommée.
- **Figure et fond (Gestalt, ch. 4) :** les pays voisins sont grisés pour faire
  ressortir la Suisse.

## Accessibilité

- Contraste des petits textes d'environ 7,9 en mode clair. Le cours demande plus
  de 4,5 (WCAG, ch. 4).
- Taille du texte et police réglables avec le bouton Accessibilité.
- Modes clair et sombre.

## Préparation des données

- Deux fichiers Excel de l'OFS (offre et provenance), nettoyés puis fusionnés par
  année, mois et région dans `data/processed/master_data.csv`.
- Le total « Suisse » est exclu des comparaisons pour éviter le double comptage.
- Les données 2026 s'arrêtent en août. La saisonnalité utilise donc des moyennes
  par mois, pas des sommes.

## Améliorations possibles

- Simulation d'une hausse des nuitées pendant les mois creux, avec la capacité et
  les prix. Nous l'avons retirée, car elle n'était pas encore assez claire.
- Prévision de la fréquentation pour les prochaines années (par exemple 2028).
- Ajout de la météo et des prix.
- Test de l'application avec de vrais hôteliers (ch. 7 : 5 utilisateurs suffisent
  pour trouver environ 80 % des problèmes).

## À compléter par l'équipe

- Ce que nous avons demandé à l'IA (prompts) et ce que nous avons corrigé.
