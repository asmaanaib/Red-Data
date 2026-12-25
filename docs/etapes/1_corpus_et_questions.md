# Étape 1 : corpus et questions

**But** : réunir assez de fichiers pour que le classement ait un sens, et écrire les questions avant de régler le moteur.

## Le corpus

Avec trois fichiers de domaines différents, même un mauvais moteur paraît bon. La vraie difficulté est de départager deux documents **proches**. Le corpus compte donc 16 fichiers : 3 documents de départ et 13 documents fictifs, créés par `creer_corpus.py`.

| Dossier | Difficulté introduite |
|---|---|
| `industrie` | Trois rapports sur des ascenseurs, dont deux sur le même appareil ; un contrat ; une liste de pièces |
| `textile` | Deux révisions de la même fiche ; d'autres vêtements ; un rapport d'essais ; des commandes |
| `cv` | Deux profils data ; un CV scanné en PDF et un en image ; des profils sans rapport |

Du CV, seul le PDF est indexé. Le JSON et `text.txt` ont le même contenu et feraient apparaître trois fois la même personne. Ils servent de référence pour contrôler l'OCR.

## Le jeu de questions

`questions.csv` contient la question, le ou les fichiers attendus (séparés par `|`), le type et l'usage.

| Type | Ce qu'il vérifie |
|---|---|
| `code` | Err42, ISO 4915 : correspondance exacte |
| `sens` | Aucun mot, ou presque, en commun avec le document |
| `anglais` | Question en anglais, document en français |
| `image` | Information présente seulement dans une photo ou un croquis |
| `hors_corpus` | Le système doit répondre qu'il n'a rien trouvé |

Les questions `reserve` ne servent jamais au réglage.

## Pièges

- Recopier les mots du document dans la question : seul BM25 est alors testé.
- Modifier une question parce qu'elle échoue.
- Ajouter de vrais CV : ce sont des données personnelles.
