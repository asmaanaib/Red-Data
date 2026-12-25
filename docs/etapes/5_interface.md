# Étape 5 : interface

**But** : une personne qui n'a jamais vu l'outil dépose un fichier, pose une question et comprend le résultat sans explication.

## L'écran

L'écran reprend un code des fiches techniques : un **repère rond rouge** relie chaque résultat à l'endroit exact du document.

- **Colonne de gauche** : dépôt de fichiers, filtres par dossier et par type, nombre de fichiers prêts.
- **Vue Recherche** : la question, une carte par fichier, et le document source à côté.
- **Vue Anomalies** : une carte par signalement, avec les documents comparés.
- **Vue Fichiers** : méthode de lecture, confiance OCR et texte extrait, pour vérifier la qualité des données.

## La carte de résultat

| Élément | Rôle |
|---|---|
| Nom, dossier, page, section | Situer |
| Pertinent / À vérifier | Dire le degré de confiance, sans faux pourcentage |
| Passage, mots de la question en évidence | Justifier |
| Trouvé grâce à… | Expliquer : code exact, mots en commun ou sens |
| Voir dans le document | Contrôler sur l'original, passage surligné ; « Page entière » élargit la vue |

Le surlignage repose sur la position de chaque ligne, gardée à l'extraction. Il fonctionne donc aussi sur un scan ou un croquis.

## Les états prévus

| État | Affichage |
|---|---|
| Aucun fichier | Invitation à en ajouter un |
| Indexation | Nom du fichier en cours et progression |
| Aucun résultat | Message et suggestion |
| Fichier refusé ou doublon | Raison, par fichier |
| Texte OCR, description d'image | Origine indiquée sur la carte |

## Points techniques

- Streamlit relance le script à chaque clic : les modèles et l'index sont gardés en mémoire.
- Le texte des documents est échappé avant affichage : un fichier ne peut pas injecter de code dans la page.
- Un fichier déposé n'écrase jamais un fichier existant.
