# Étape 3 : découpage et indexation

**But** : découper chaque document en fragments cherchables, puis construire les deux index.

## Découpage

1. Couper d'abord aux titres (« Travaux », « Matières », « PROJETS »).
2. Limiter chaque fragment à 120 tokens, en-tête compris : le modèle de vecteurs ignore ce qui dépasse 128.
3. Ne jamais couper une ligne de tableau, sauf si elle dépasse seule la limite.
4. Commencer chaque fragment par son contexte :

```
[Rapport d'intervention | ASCENSEUR-CORP001 | Historique lu sur l'afficheur]
Date : 12/12 | Code : Err42 | Sous-code : 101 | Étage : 3 | Nb : 4
```

## Les deux index

**Vectoriel** : `paraphrase-multilingual-MiniLM-L12-v2`, via FastEmbed. Les vecteurs sont normalisés, donc un produit scalaire donne la similarité cosinus.

**Lexical (BM25)** : la qualité dépend du découpage en mots.

- minuscules, sans accents, pluriels simples ramenés au singulier ;
- codes conservés entiers : `13934-1`, `81-28`, `err42` ;
- mots vides retirés (« le », « de », « du »).

## Stockage

Un seul fichier SQLite contient les fragments, leurs métadonnées et leurs vecteurs : aucun décalage possible entre un vecteur et son texte.

Pour quelques centaines de fragments, la comparaison exacte est instantanée, et une base vectorielle n'améliorerait pas le classement. Pour un grand volume, pgvector ou ChromaDB remplace ce module.

## Mise à jour

- L'empreinte SHA-256 de chaque fichier permet de ne réindexer que ce qui change et d'écarter les doublons.
- Supprimer un fichier du corpus supprime ses fragments.
- `VERSION`, dans `indexation.py`, est à augmenter si l'extraction ou le découpage change : tout est alors réindexé.
