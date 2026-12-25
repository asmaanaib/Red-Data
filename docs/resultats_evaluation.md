# Résultats de l'évaluation

Corpus : 16 fichiers, 86 fragments. Généré par `python -m src.evaluation`.

## Questions de réglage (22)

| Méthode | Top 1 | Rappel à 3 | Codes | Hors corpus | Temps moyen |
|---|---|---|---|---|---|
| BM25 seul | 14/18 | 15/18 | 5/5 | 2/4 | 0.02 s |
| Vecteurs seuls | 8/18 | 11/18 | 2/5 | 1/4 | 0.03 s |
| Hybride | 12/18 | 14/18 | 5/5 | 1/4 | 0.02 s |
| Hybride + relecture | 18/18 | 18/18 | 5/5 | 4/4 | 2.18 s |

## Questions gardées de côté (5)

| Méthode | Top 1 | Rappel à 3 | Codes | Hors corpus | Temps moyen |
|---|---|---|---|---|---|
| BM25 seul | 2/4 | 2/4 | 1/1 | 0/1 | 0.01 s |
| Vecteurs seuls | 1/4 | 4/4 | 0/1 | 1/1 | 0.02 s |
| Hybride | 3/4 | 4/4 | 1/1 | 0/1 | 0.03 s |
| Hybride + relecture | 4/4 | 4/4 | 1/1 | 1/1 | 2.41 s |

Top 1, rappel à 3 et codes sont calculés sur les questions qui ont une réponse dans le corpus.

## Échecs de la méthode retenue (hybride + relecture)

Aucun.
