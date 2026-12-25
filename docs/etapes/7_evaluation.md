# Étape 7 : évaluation

**But** : vérifier que l'outil marche et savoir où il échoue.

## Évaluation

`python -m src.evaluation` lance toutes les questions avec quatre méthodes (BM25, vecteurs, hybride, hybride + relecture) et écrit [les résultats](../resultats_evaluation.md), échecs compris.

Pour chaque échec, chercher la cause dans cet ordre :

1. **Extraction** : l'information est-elle dans le texte ?
2. **Découpage** : est-elle dans un fragment compréhensible ?
3. **Présélection** : le fragment est-il parmi les 12 relus ?
4. **Relecture** : quelle note reçoit-il, et quel fragment le bat ?

Les seuils étant réglés sur les questions `reglage`, leur score est optimiste. Celui des questions `reserve` est donné à part.
