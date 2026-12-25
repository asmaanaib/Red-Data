# Étape 6 : contrôle de cohérence

**But** : signaler ce qui cloche dans les documents, avec une preuve que chacun peut vérifier.

## Pourquoi des règles

Un modèle de langage peut inventer une erreur, ou en manquer une d'un essai à l'autre. Une règle donne toujours le même résultat, s'explique en une phrase et se teste. Quand elle n'a pas de quoi conclure, elle se tait.

## Les contrôles

| Contrôle | Principe | Trouvé dans le corpus |
|---|---|---|
| Fiche / document | E-mail et téléphone de `metadata.json` comparés au document ; champs vides alors que la rubrique existe | E-mail erroné ; formation et expérience vides |
| Repères | Lettres d'un tableau de mesures comparées à celles du croquis | C et G absents du croquis |
| Remise en service | « Remis en service : Oui » alors que des points restent ouverts | Appel de secours en cabine sans retour |
| Échéance | Date dépassée et aucun rapport ne cite celui-ci | Aucun cas : une suite existe |
| Révisions | Même référence, révisions différentes, valeurs changées | Révision A encore présente |
| Statuts | « Non conforme », « en retard »… dans un tableau | Un essai, une commande |
| Lecture | Ligne OCR sous 80 % de confiance | Aucun cas |
| Doublons de personne | Même e-mail dans plusieurs documents | Selon les fichiers ajoutés |

Les révisions, l'essai non conforme et la commande en retard proviennent de documents fictifs, tout comme la fiche `metadata (2).json`, volontairement fautive. Les autres cas viennent des documents de départ.

## Relier une fiche à son document

La fiche déclare la taille du fichier décrit : c'est le premier critère. À défaut, le nom de la personne est cherché dans les documents.

Les formats sont neutralisés avant comparaison : « +212 600 0000 00 » et « +212 6 00 00 00 00 » sont le même numéro et ne déclenchent rien.

## Niveaux

- **Incohérence** : deux informations se contredisent, ou l'une manque.
- **À vérifier** : la situation demande un avis métier. Le système ne juge pas la sécurité d'un ascenseur.
- **Information** : utile à savoir, sans erreur.

## Limites

Seuls les cas prévus sont détectés : aucune alerte ne signifie pas aucune erreur. Plusieurs règles dépendent des formulations du corpus (« Remis en service », « Réf. … · Rév. … ») et sont à adapter à d'autres modèles de documents.
