# Cahier des charges : moteur de recherche documentaire (RAG) multi-fichiers

Version 1, 25/12/2026. Prototype de démonstration.

## 1. Objectif

L'utilisateur dépose ses fichiers, quel que soit leur domaine, puis pose une question en langage naturel. Le système affiche **les fichiers les plus pertinents, classés, avec le passage qui justifie chaque résultat**.

Il signale aussi les incohérences dans les documents et entre eux, avec leur preuve.

Le résultat attendu est la liste de fichiers. Le système ne rédige pas de réponse à la place de l'utilisateur.

## 2. Documents de départ

| Fichier | Contenu | Difficulté pour le système |
|---|---|---|
| `cv/cv.pdf` | CV papier scanné | Aucune couche texte : l'OCR est obligatoire. Page stockée à l'envers (rotation de 180°), annotations manuscrites |
| `cv/CV_…_raw.json`, `text.txt` | Sortie OCR (texte, position et confiance par ligne) | Confiance moyenne de 97,8 %, mais 79,6 % sur la ligne des coordonnées |
| `cv/metadata.json` | Fiche de candidature | Champs vides (formation, expérience) alors que le CV donne l'information ; e-mail différent de celui du PDF |
| `industrie/ASCENSEUR-CORP001.pdf` | Rapport d'intervention | Presque tout est en tableaux ; codes d'erreur (Err42, Err48) non expliqués dans le document |
| `textile/TEXTILE-CORP001.pdf` | Fiche technique de pantalon | Croquis et photo porteurs d'information ; les mesures C et G figurent au tableau, pas sur le croquis |

Trois domaines, trois mises en page : le système doit donc rester **générique**, sans règle écrite pour un seul type de document.

## 3. Utilisateurs et cas d'usage

| Profil | Exemple de question | Résultat attendu |
|---|---|---|
| Recruteur | « candidat qui connaît le RAG et FastAPI » | Le CV, avec la ligne d'expérience correspondante |
| Technicien | « Err42 étage 3 » | Le rapport d'intervention, avec les lignes de l'historique |
| Modéliste, qualité | « pantalon femme sergé 13 oz » | La fiche technique, avec le tableau des matières |
| Tous | Question sans rapport avec les fichiers | « Aucun fichier pertinent trouvé » |

## 4. Périmètre

**Inclus** : dépôt de fichiers, extraction du texte, indexation, recherche, classement, aperçu du passage source, filtres, recherche dans les croquis et photos, contrôle de cohérence des documents, mesure de la qualité.

**Exclus de cette version** : comptes utilisateurs, déploiement en ligne, entraînement de modèle, réponse rédigée, lecture de cotes sur un croquis.

**Volume** : la version actuelle vise quelques centaines de fichiers. Au-delà, le stockage est remplaçable sans toucher au reste (voir § 8).

## 5. Exigences fonctionnelles

Priorité **P1** : indispensable à la démonstration. **P2** : si le temps le permet.

| N° | Exigence | Priorité | Critère d'acceptation |
|---|---|---|---|
| F1 | Déposer un ou plusieurs fichiers | P1 | PDF, DOCX, XLSX, CSV, TXT, JSON, PNG et JPG acceptés |
| F2 | Refuser proprement un fichier illisible | P1 | Message clair ; les autres fichiers sont quand même traités |
| F3 | Détecter les PDF scannés et appliquer l'OCR | P1 | `cv.pdf` devient interrogeable sans action de l'utilisateur |
| F4 | Conserver les tableaux lisibles | P1 | « Err42 » reste associé à son sous-code et à son étage |
| F5 | Rechercher en langage naturel | P1 | Les questions du jeu de test aboutissent (voir § 7) |
| F6 | Rechercher un code exact | P1 | « Err42 », « ISO 4915 » et « EN 81-28 » donnent le bon fichier en tête |
| F7 | Classer les **fichiers**, pas les fragments | P1 | Un fichier n'apparaît qu'une fois, avec ses meilleurs passages |
| F8 | Justifier chaque résultat | P1 | Passage, numéro de page et termes trouvés affichés |
| F9 | Signaler l'absence de résultat | P1 | Message explicite pour les questions hors corpus |
| F10 | Voir la page source | P1 | Aperçu de la page d'où vient le passage |
| F11 | Filtrer par dossier et par type | P2 | Les filtres s'appliquent avant le classement |
| F12 | Éviter les doublons | P2 | Un fichier déposé deux fois n'est indexé qu'une fois |
| F13 | Rechercher dans les croquis et photos | P1 | « photo d'un jean bleu » donne la fiche textile ; la description est signalée comme générée |
| F14 | Signaler les anomalies | P1 | Chaque signalement montre sa preuve ; les trois anomalies des documents de départ sont trouvées automatiquement |
| F15 | Ne pas décrire les portraits | P1 | L'apparence d'une personne ne devient jamais un critère de recherche |

## 6. Exigences non fonctionnelles

- **Confidentialité** : les CV contiennent des données personnelles. Tout le traitement est local ; aucun service cloud n'est utilisé.
- **Traçabilité** : aucun résultat sans source ; les textes issus de l'OCR sont signalés, avec leur confiance.
- **Rapidité** : recherche en moins de 3 s sur le corpus de démonstration ; progression visible pendant l'indexation.
- **Langues** : documents en français, questions en français ou en anglais.
- **Installation** : lancement en une commande, sur un PC portable, sans carte graphique obligatoire. Sans Ollama, tout fonctionne sauf la recherche dans les images.

## 7. Critères de réussite

Mesurés sur un corpus d'au moins 15 fichiers et un jeu d'au moins 20 questions rédigées à l'avance.

| Mesure | Définition | Cible |
|---|---|---|
| Top 1 | Le bon fichier est en première position | ≥ 80 % |
| Rappel à 3 | Le bon fichier est parmi les trois premiers | ≥ 90 % |
| Codes exacts | Top 1 sur les questions contenant un code | 100 % |
| Hors corpus | Questions sans réponse correctement signalées | ≥ 80 % |

Les chiffres obtenus sont présentés tels quels, échecs compris.

## 8. Architecture

```
Fichiers → Extraction (texte / OCR / tableaux / images) → Fragments + métadonnées
                                                        ↓
                                    Index lexical (BM25) + index vectoriel
                                                        ↓
Question → Présélection hybride → Relecture des 12 meilleurs passages
                                                        ↓
                                      Regroupement par fichier → Interface
```

| Brique | Choix | Raison |
|---|---|---|
| Extraction PDF | PyMuPDF | Texte, tableaux et rendu des pages avec un seul outil |
| OCR | RapidOCR | Local, sans logiciel à installer à côté |
| Vecteurs | MiniLM multilingue (via FastEmbed) | Fonctionne sur processeur, comprend le français et l'anglais |
| Mots exacts | BM25 | Indispensable pour les codes et les normes |
| Relecture | bge-reranker-v2-m3 (int8, local) | Lit la question et le passage ensemble : c'est ce qui fait la qualité du classement |
| Stockage | SQLite (vecteurs inclus) | Suffisant pour ce volume ; remplaçable par pgvector ou ChromaDB |
| Anomalies | Règles explicites en Python | Vérifiables et explicables, contrairement à l'avis d'un modèle |
| Interface | Streamlit | Le chemin le plus court vers une démonstration soignée |
| Croquis et photos | qwen2.5vl:3b (via Ollama) | Description produite sur le poste, une seule fois par image |

## 9. Livrables

1. L'application, avec un README et une commande de lancement.
2. Le corpus de démonstration, sans donnée personnelle réelle ajoutée.
3. Le jeu de questions et le tableau des résultats mesurés.
4. Une démonstration de 5 minutes.

## 10. Risques

| Risque | Parade |
|---|---|
| Trois fichiers seulement : tout classement paraît bon | Porter le corpus à 15 fichiers ou plus, dont des documents proches entre eux |
| Texte mal extrait, donc introuvable | Afficher le texte extrait dans l'interface pour contrôle |
| Description d'image inexacte | Mention « générée par IA, à vérifier » et image source affichée |
| Fausse alerte dans les anomalies | Une règle sans élément suffisant se tait ; niveaux « Incohérence » et « À vérifier » distincts |
| Retard | Livrer d'abord les exigences P1 ; ne commencer une P2 que lorsque la démonstration P1 fonctionne |
