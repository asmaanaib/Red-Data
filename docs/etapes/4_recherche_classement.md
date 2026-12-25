# Étape 4 : recherche et classement

**But** : à partir d'une question, rendre une liste de **fichiers** classés, chacun avec sa preuve.

## Le déroulé

1. Appliquer les filtres (dossier, type).
2. Retenir les 20 meilleurs fragments par vecteurs et les 20 meilleurs par BM25.
3. Fusionner les listes et garder 12 passages, 3 au maximum par fichier.
4. Faire relire ces passages par `bge-reranker-v2-m3`, qui leur donne une note.
5. Regrouper par fichier : la note du fichier est celle de son **meilleur** passage. Une somme avantagerait les longs documents.
6. Afficher les 5 premiers fichiers.

## La fusion

Les scores BM25 et cosinus n'ont pas la même échelle. Ce sont donc les **rangs** qui sont fusionnés (méthode RRF) : chaque fragment reçoit `1 / (60 + rang)` dans chaque liste, et les valeurs s'additionnent.

## La relecture

Un modèle de vecteurs résume chaque texte séparément. Un relecteur (*reranker*) lit la question et le passage ensemble : plus juste, mais trop lent pour tout le corpus. D'où les deux temps : présélection rapide, puis relecture de 12 passages.

Les passages sont relus un par un : traités par lot, leurs notes variaient d'environ 0,5 avec la version compressée du modèle, assez pour changer un classement.

## Les codes exacts

Si la question contient un code (`Err42`, `ISO 4915`, `TX-5P-0417`), les fichiers qui le contiennent passent en tête. Un code absent de tous les résultats est signalé à l'utilisateur.

## Savoir dire « rien trouvé »

| Note du relecteur | Affichage |
|---|---|
| -3 ou plus | Pertinent |
| entre -6 et -3 | À vérifier |
| moins de -6 | Non affiché |

La marge est étroite : dans les essais, la plus faible bonne réponse est à -5,0 et la plus forte question hors corpus à -6,25. Des erreurs restent possibles des deux côtés, et ce réglage est à refaire si le corpus change beaucoup.

Aucun pourcentage n'est affiché : cette note n'est pas une probabilité.

## Ce que le moteur ne peut pas savoir

La fiche textile cite « ISO 13934-1 » sans préciser que c'est un essai de traction. Les codes Err41, Err42 et Err48 ne sont expliqués dans aucun document. La solution est d'ajouter au corpus les documents de référence, comme le [manuel du NICE3000new](https://manualzz.com/doc/o/bfqsj/monarch-nice3000-new-elevator-controller-user-manual-8.3-fault-information-and-troubleshooting).
