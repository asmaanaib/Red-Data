# Stratégie générale

Ce guide fixe l'ordre de travail et les priorités. Le détail de chaque étape est dans `etapes/`.

## Principes

1. **Le bon fichier, avec sa preuve** : chaque résultat montre le passage et la page.
2. **Des mesures** : chaque choix technique est justifié par un essai chiffré, échecs compris.
3. **Des données comprises avant d'être indexées** : les pièges des documents sont identifiés dès le départ.
4. **Aller au-delà de la recherche** : signaler ce qui cloche dans les documents, preuve à l'appui.
5. **Tout en local** : aucun document ne quitte le poste.

## Ce que les essais ont montré

Un premier essai sur 3 fichiers donnait un score parfait avec une recherche hybride simple. Sur 16 fichiers, dont des documents proches entre eux, le résultat a changé :

| Méthode (18 questions ayant une réponse) | Bon fichier en tête |
|---|---|
| BM25 seul (mots exacts) | 14 / 18 |
| Vecteurs MiniLM seuls | 8 / 18 |
| Hybride | 12 / 18 |
| **Hybride + relecture par un second modèle** | **18 / 18** |

- **La relecture fait la différence.** Les vecteurs comparent des résumés ; le relecteur lit la question et le passage ensemble.
- **Elle coûte du temps** : 2 à 3 s par question, contre moins de 0,1 s sans elle.
- **Les seuils ont été réglés sur ces questions.** Les questions gardées de côté donnent 4 / 4, mais elles sont trop peu nombreuses pour conclure. Un score parfait sur un si petit corpus ne garantit rien sur de vrais volumes.

Mesures à jour : [resultats_evaluation.md](resultats_evaluation.md).

## Les étapes

| Étape | Résultat visible | Guide |
|---|---|---|
| 1. Corpus et questions | Fichiers variés et jeu de test | [Étape 1](etapes/1_corpus_et_questions.md) |
| 2. Extraction | Texte, tableaux et images lisibles par le système | [Étape 2](etapes/2_extraction.md) |
| 3. Découpage et indexation | Index rechargeable | [Étape 3](etapes/3_decoupage_indexation.md) |
| 4. Recherche et classement | Fichiers classés | [Étape 4](etapes/4_recherche_classement.md) |
| 5. Interface | Outil utilisable à la souris | [Étape 5](etapes/5_interface.md) |
| 6. Contrôle de cohérence | Anomalies signalées avec preuve | [Étape 6](etapes/6_anomalies.md) |
| 7. Évaluation | Mesures et échecs | [Résultats](resultats_evaluation.md) |

## Règles de travail

- **Un fil complet d'abord** : un seul fichier de bout en bout, puis les autres formats.
- **Mesurer avant de régler** : lancer les questions, lire les échecs, changer une seule chose, relancer.
- **Séparer les rôles** : l'interface ne contient aucune logique de recherche. Elle peut donc être remplacée par FastAPI et React sans toucher au moteur.

## Structure du projet

```
├── explore/          documents de départ, jamais modifiés
├── corpus/           documents indexés
├── docs/             cahier des charges et guides
├── src/
│   ├── extraction.py    texte, tableaux, OCR
│   ├── vision.py        croquis et photos
│   ├── indexation.py    fragments, vecteurs, SQLite
│   ├── recherche.py     présélection et relecture
│   ├── anomalies.py     contrôles de cohérence
│   └── evaluation.py    mesures
├── static/           polices (licence libre OFL)
├── tests/            tests automatiques
├── app.py            interface Streamlit
├── creer_corpus.py   crée les documents fictifs
├── questions.csv     jeu de test
└── lancer.bat        lancement en un double-clic
```
