# Étape 2 : extraction

**But** : transformer n'importe quel fichier en texte fidèle, page par page. Une information perdue ici ne sera jamais retrouvée ensuite.

## Aiguillage

| Fichier | Traitement |
|---|---|
| PDF avec texte | PyMuPDF : texte, tableaux, croquis et photos |
| PDF sans texte (moins de 30 caractères sur la page) | Rendu à 150 dpi, puis RapidOCR |
| PNG, JPG | RapidOCR, et description si l'image contient peu de texte |
| DOCX | Paragraphes et tableaux, dans l'ordre |
| XLSX, CSV | Une ligne = « colonne : valeur » |
| TXT, JSON | Lecture directe |
| Autre | Refus avec un message clair |

Le choix se fait page par page : un PDF peut mélanger pages scannées et pages normales.

## Difficultés rencontrées et solutions

**CV scanné**
- Aucun texte dans le fichier : sans OCR, il est invisible.
- Image stockée à l'envers, avec une rotation de 180° déclarée. `page.get_pixmap()` applique cette rotation.
- La note manuscrite « B2 » n'est lue que partiellement.

**Rapport d'ascenseur**
- Le tableau « Références » n'est pas détecté comme tableau. Tout texte hors tableau est donc conservé.
- La détection de tableaux abîmait un mot (« confri mer »). Chaque cellule est relue directement dans la page.

**Fiche textile**
- « Coutures » et « Essais demandés », côte à côte, étaient fusionnés : la couture 516 semblait liée à l'essai ISO 13934-1. Quand plusieurs titres surmontent un même tableau, les colonnes sont séparées à leur position.

## Tableaux

Les en-têtes sont répétés sur chaque ligne, qui garde ainsi son sens même isolée :

```
Date : 12/12 | Heure : 18:07 | Code : Err42 | Sous-code : 101 | Étage : 3 | Nb : 4
```

## Croquis et photos

1. Repérer les photos et les groupes de tracés qui occupent au moins 3 % de la page et ne sont pas des tableaux.
2. Vérifier qu'aucune personne n'apparaît. Un portrait n'est **jamais** décrit : l'apparence d'un candidat ne doit pas devenir un critère de recherche.
3. Faire décrire l'image en deux phrases par `qwen2.5vl:3b`, en local.
4. Indexer la description comme un passage, signalé « générée par IA, à vérifier ».

La description est lente (de l'ordre de 30 s par image sur un PC portable), mais elle n'est faite qu'une fois, puis gardée en cache. Si Ollama est arrêté, le texte est indexé normalement et les images sont reprises plus tard.

**Limite** : le modèle reconnaît un objet et sa forme, il ne lit pas les cotes. Les images placées dans un fichier Word ne sont pas traitées.

## Contrôle

- La confiance OCR moyenne peut cacher une ligne mal lue. Dans la sortie OCR de départ, la moyenne est de 97,8 %, mais de 79,6 % sur les coordonnées. Le minimum est donc affiché aussi.
- Un fichier corrompu donne une erreur pour lui seul, sans arrêter le lot.
