# Repère

Recherche documentaire multi-fichiers et contrôle de cohérence.

Déposez des fichiers, posez une question : l'outil affiche les fichiers les plus pertinents, avec le passage et la page qui le justifient. L'onglet « Anomalies » signale ce qui cloche dans les documents. Tout le traitement est local.

## Aperçu

Captures réalisées avec les documents fictifs du projet.

**Recherche par le sens** : « objet coincé dans la porte de l'ascenseur » trouve le rapport d'une porte bloquée par un caillou.

![Recherche](docs/images/recherche.png)

**Anomalies** : la fiche et le CV ne donnent pas la même adresse e-mail.

![Anomalies](docs/images/anomalies.png)

## Lancer

Double-cliquez sur `lancer.bat`, ou :

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python creer_corpus.py
.venv\Scripts\python -m streamlit run app.py
```

Le premier lancement télécharge deux modèles (environ 0,8 Go). Ensuite, l'outil fonctionne sans connexion.

Pour la recherche dans les croquis et photos, [Ollama](https://ollama.com) doit être lancé avec le modèle `qwen2.5vl:3b` (`ollama pull qwen2.5vl:3b`). Sans lui, le reste fonctionne.

## Fonctionnement

1. **Extraction** (`src/extraction.py`) : texte et tableaux ; OCR automatique si la page n'a pas de texte. Les croquis et photos sont décrits en local (`src/vision.py`).
2. **Indexation** (`src/indexation.py`) : fragments par section, vecteurs MiniLM multilingue, SQLite.
3. **Recherche** (`src/recherche.py`) : présélection par mots exacts (BM25) et par sens, puis relecture des 12 meilleurs passages par `bge-reranker-v2-m3`.
4. **Anomalies** (`src/anomalies.py`) : règles explicites qui comparent les documents entre eux et avec leurs fiches `metadata.json`.
5. **Interface** (`app.py`) : Streamlit.

Formats : PDF, DOCX, XLSX, CSV, TXT, JSON, PNG, JPG.

## Vérifier

```
.venv\Scripts\python -m unittest tests.test_systeme
.venv\Scripts\python -m src.evaluation
```

Résultats mesurés : [docs/resultats_evaluation.md](docs/resultats_evaluation.md).

## Données non publiées

Les documents de départ (`explore/`) et le corpus ne sont pas dans ce dépôt, car ils contiennent des données personnelles. `creer_corpus.py` recrée les 13 documents fictifs et une fiche volontairement fautive. Si vous disposez des documents de départ, placez le dossier `explore/` à la racine avant le premier lancement. Les questions qui portent sur les documents de départ échouent donc sur une copie neuve, et les tests correspondants sont ignorés.

## Polices

Kanit, DM Sans et DM Mono, sous licence SIL Open Font 1.1 (textes dans `static/`).

## Limites connues

- Les descriptions de croquis et photos sont générées par un petit modèle : à vérifier. Il ne lit pas les cotes. Les images dans les fichiers Word ne sont pas traitées.
- Les portraits ne sont volontairement pas décrits.
- L'écriture manuscrite est mal lue.
- Une recherche prend 2 à 3 s sur un PC portable, à cause de la relecture.
- Les anomalies couvrent seulement les cas prévus par les règles : aucune alerte ne veut pas dire aucune erreur.
- Les niveaux « Pertinent » et « À vérifier » sont réglés sur un petit jeu de questions.
- Les fichiers de `corpus/` dont le nom contient « fictif », le contrat, les pièces, le rapport d'essais et les commandes sont inventés.
