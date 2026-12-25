"""Transforme un fichier en pages de texte structuré.

Chaque page contient des lignes : {"texte", "section", "bbox", "conf"}.
bbox est exprimée en fractions de la page affichée (0 à 1), pour le surlignage.
"""
import csv
import io
import json
import re
import urllib.error
from collections import Counter
from pathlib import Path

import pymupdf

from . import vision

PDF = {".pdf"}
IMAGES = {".png", ".jpg", ".jpeg"}
FORMATS = PDF | IMAGES | {".docx", ".xlsx", ".csv", ".txt", ".json"}
SEUIL_SCAN = 30  # caractères : en dessous, la page est considérée comme un scan
DPI_OCR = 150
PART_MIN = 0.03   # une image plus petite que 3 % de la page est ignorée (logo, puce)
IMAGES_MAX = 6    # par page

_ocr = None


class ErreurExtraction(Exception):
    """Erreur dont le message peut être montré à l'utilisateur."""


def extraire(chemin, voir=False):
    """voir=True : décrit aussi les croquis et photos (Ollama doit être disponible)."""
    chemin = Path(chemin)
    ext = chemin.suffix.lower()
    if ext not in FORMATS:
        raise ErreurExtraction(f"format {ext or 'inconnu'} non pris en charge")
    try:
        if ext in PDF:
            pages = _pdf(chemin, voir)
        elif ext in IMAGES:
            pages = [_image(chemin, voir)]
        else:
            lire = {".docx": _docx, ".xlsx": _xlsx, ".csv": _csv, ".txt": _txt, ".json": _json}[ext]
            pages = lire(chemin)
    except (ErreurExtraction, urllib.error.URLError, TimeoutError):
        raise
    except Exception as e:
        raise ErreurExtraction(f"fichier illisible ou endommagé ({type(e).__name__})") from e
    if not any(l["texte"].strip() for p in pages for l in p["lignes"]):
        raise ErreurExtraction("aucun texte trouvé dans ce fichier")
    return pages


def _ligne(texte, section="", bbox=None, conf=None):
    return {"texte": re.sub(r"\s+", " ", texte).strip(), "section": section, "bbox": bbox, "conf": conf}


def _page(num, methode, lignes, titre=""):
    return {"page": num, "methode": methode, "titre": titre, "lignes": [l for l in lignes if l["texte"]]}


# ---------------------------------------------------------------- PDF

def _description(png, bbox):
    texte = vision.decrire(png)
    return [_ligne(texte, vision.SECTION, bbox)] if texte else []


def _image(chemin, voir):
    page = _page_ocr(1, pymupdf.Pixmap(str(chemin)))
    if voir and sum(len(l["texte"]) for l in page["lignes"]) < 200:  # au-delà, c'est un document scanné
        pix = pymupdf.Pixmap(str(chemin))
        while max(pix.width, pix.height) > 1600:
            pix.shrink(1)
        page["lignes"] += _description(pix.tobytes("png"), [0, 0, 1, 1])
    return page


def _zones_visuelles(page, tables):
    """Photos et groupes de tracés qui ne sont pas des tableaux."""
    aire = abs(page.rect)
    photos = [pymupdf.Rect(i["bbox"]) & page.rect for i in page.get_image_info()]
    traces = []
    for z in page.cluster_drawings(x_tolerance=12, y_tolerance=12):
        z = pymupdf.Rect(z)
        if abs(z) < aire * PART_MIN or any(abs(z & t) > 0.3 * abs(z) for t in tables):
            continue
        # les vues d'un même croquis (devant, dos) sont décrites ensemble
        for t in traces:
            if t.y0 < z.y1 and z.y0 < t.y1 and max(t.x0, z.x0) - min(t.x1, z.x1) < 40:
                t |= z
                break
        else:
            traces.append(z)
    # un cadre ou un tableau n'a que des traits droits ; un croquis a des courbes ou des obliques
    libres = [pymupdf.Rect(d["rect"]) for d in page.get_drawings() if any(
        i[0] == "c" or (i[0] == "l" and abs(i[1].x - i[2].x) > 2 and abs(i[1].y - i[2].y) > 2)
        for i in d["items"])]
    traces = [z for z in traces if any(z.contains(l) for l in libres)]
    return [z for z in photos + traces if aire * PART_MIN <= abs(z) <= aire * 0.9][:IMAGES_MAX]


def _pdf(chemin, voir):
    with pymupdf.open(chemin) as doc:
        if doc.needs_pass:
            raise ErreurExtraction("PDF protégé par un mot de passe")
        pages = []
        for i, page in enumerate(doc, 1):
            if len(page.get_text().strip()) < SEUIL_SCAN:
                # get_pixmap applique la rotation déclarée dans le PDF
                pages.append(_page_ocr(i, page.get_pixmap(dpi=DPI_OCR)))
            else:
                pages.append(_page_texte(i, page, voir))
        return pages


def _page_texte(num, page, voir):
    lignes = []
    for bloc in page.get_text("dict")["blocks"]:
        for l in bloc.get("lines", []):
            spans = [s for s in l["spans"] if s["text"].strip()]
            if spans:
                lignes.append({
                    "texte": "".join(s["text"] for s in l["spans"]).strip(),
                    "rect": pymupdf.Rect(l["bbox"]),
                    "taille": max(s["size"] for s in spans),
                    "gras": all("bold" in s["font"].lower() or s["flags"] & 16 for s in spans),
                })
    tailles = Counter()
    for l in lignes:
        tailles[round(l["taille"], 1)] += len(l["texte"])
    corps = tailles.most_common(1)[0][0]
    tables = [t for t in page.find_tables().tables if t.row_count and t.col_count > 1]
    zones = [pymupdf.Rect(t.bbox) for t in tables]

    def dans_table(r):
        centre = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        return any(z.contains(centre) for z in zones)

    titres = [l for l in lignes if not dans_table(l["rect"]) and len(l["texte"]) > 2
              and (l["taille"] > corps * 1.12 or (l["gras"] and l["taille"] >= corps))]
    maxi = max((l["taille"] for l in titres), default=0)
    titre_doc = " ".join(l["texte"] for l in titres if l["taille"] == maxi and maxi > corps * 1.3)
    sections = [l for l in titres if not (titre_doc and l["taille"] == maxi)]

    def section(r):
        """Titre le plus proche au-dessus, dans la même colonne."""
        dessus = [t for t in sections if t["rect"].y0 <= r.y0 + 2 and t["rect"].x0 <= r.x0 + 20]
        if not dessus:
            return ""
        bas = max(t["rect"].y0 for t in dessus)
        return max((t for t in dessus if t["rect"].y0 > bas - 5), key=lambda t: t["rect"].x0)["texte"]

    def norm(r):
        r = pymupdf.Rect(r) * page.rotation_matrix
        r.normalize()
        L, H = page.rect.width, page.rect.height
        return [r.x0 / L, r.y0 / H, r.x1 / L, r.y1 / H]

    elements = [(l["rect"], _ligne(l["texte"], section(l["rect"]), norm(l["rect"])))
                for l in lignes if not dans_table(l["rect"])]
    for t in tables:
        for rect, texte in _lignes_table(page, t, sections):
            elements.append((rect, _ligne(texte, section(rect), norm(rect))))

    # Lecture section par section, puis de haut en bas
    ordre = {}
    for rect, l in sorted(elements, key=lambda e: (e[0].y0, e[0].x0)):
        ordre.setdefault(l["section"], []).append(l)
    lignes = [l for groupe in ordre.values() for l in groupe]
    if voir:
        for z in _zones_visuelles(page, zones):
            lignes += _description(page.get_pixmap(clip=z, dpi=130).tobytes("png"), norm(z))
    return _page(num, "texte", lignes, titre_doc)


def _lignes_table(page, table, titres):
    """Rend (rectangle, texte) pour chaque ligne du tableau.

    Deux tableaux côte à côte sont parfois détectés comme un seul : s'il y a
    plusieurs titres juste au-dessus, on coupe les colonnes à leur position.
    """
    z = pymupdf.Rect(table.bbox)
    coupes = sorted(t["rect"].x0 for t in titres
                    if -5 < z.y0 - t["rect"].y1 < 30 and z.x0 - 20 <= t["rect"].x0 < z.x1)
    groupes = {}
    for ligne in table.rows:
        par_groupe = {}
        for c in ligne.cells:
            if c:
                g = sum(1 for x in coupes[1:] if c[0] >= x - 20)
                # relire la cellule évite les ligatures abîmées par find_tables
                texte = re.sub(r"\s+", " ", page.get_textbox(c)).strip()
                par_groupe.setdefault(g, []).append((pymupdf.Rect(c), texte))
        for g, cellules in par_groupe.items():
            groupes.setdefault(g, []).append(cellules)
    for lignes in groupes.values():
        textes = [[t for _, t in cellules] for cellules in lignes]
        for cellules, texte in zip(lignes, lignes_en_texte(textes)):
            if texte:
                rect = pymupdf.Rect(cellules[0][0])
                for r, _ in cellules[1:]:
                    rect |= r
                yield rect, texte


def lignes_en_texte(lignes):
    """Rend chaque ligne compréhensible seule. Même longueur que l'entrée."""
    if not lignes:
        return []
    tete = lignes[0]
    sans_chiffre = lambda t: bool(t) and not re.search(r"\d", t)
    if len(tete) >= 3 and len(lignes) >= 2 and all(sans_chiffre(t) for t in tete) \
            and any(re.search(r"\d", c) for l in lignes[1:] for c in l):
        return [""] + [" | ".join(f"{h} : {c}" for h, c in zip(tete, l) if c) for l in lignes[1:]]
    sortie = []
    for l in lignes:
        if len(l) % 2 == 0 and all(sans_chiffre(t) for t in l[::2]):
            sortie.append(" | ".join(f"{a} : {b}" for a, b in zip(l[::2], l[1::2]) if b))
        else:
            sortie.append(" | ".join(c for c in l if c))
    return sortie


# ---------------------------------------------------------------- OCR

def _page_ocr(num, pix):
    global _ocr
    if _ocr is None:
        from rapidocr import RapidOCR
        _ocr = RapidOCR()
    if pix.colorspace is None or pix.colorspace.n != 3 or pix.alpha:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        if pix.alpha:
            pix = pymupdf.Pixmap(pix, 0)
    res = _ocr(pix.tobytes("png"))
    if res.txts is None:
        return _page(num, "OCR", [])
    lignes, courante = [], ""
    for texte, conf, boite in zip(res.txts, res.scores, res.boxes):
        xs, ys = [p[0] for p in boite], [p[1] for p in boite]
        bbox = [float(v) for v in (min(xs) / pix.width, min(ys) / pix.height,
                                   max(xs) / pix.width, max(ys) / pix.height)]
        lettres = [c for c in texte if c.isalpha()]
        if len(lettres) > 4 and all(c.isupper() for c in lettres) and len(texte) < 50:
            courante = texte.strip()
        lignes.append(_ligne(texte, courante, bbox, float(conf)))
    return _page(num, "OCR", lignes)


# ---------------------------------------------------------------- Bureautique et texte

def _docx(chemin):
    import docx
    from docx.table import Table
    lignes, section, titre = [], "", ""
    for bloc in docx.Document(str(chemin)).iter_inner_content():
        if isinstance(bloc, Table):
            textes = [[c.text.strip() for c in r.cells] for r in bloc.rows]
            lignes += [_ligne(t, section) for t in lignes_en_texte(textes)]
        elif bloc.text.strip():
            style = (bloc.style.name or "").lower()
            if style == "title":
                titre = bloc.text.strip()
            elif style.startswith(("heading", "titre")):
                section = bloc.text.strip()
            lignes.append(_ligne(bloc.text, section))
    return [_page(1, "texte", lignes, titre)]


def _xlsx(chemin):
    import openpyxl
    classeur = openpyxl.load_workbook(chemin, data_only=True, read_only=True)
    try:
        return [_page(i, "tableur", _tableau([["" if v is None else str(v) for v in r]
                for r in f.iter_rows(values_only=True)], f.title), f.title)
                for i, f in enumerate(classeur.worksheets, 1)]
    finally:
        classeur.close()


def _csv(chemin):
    texte = _lire(chemin)
    try:
        dialecte = csv.Sniffer().sniff(texte[:5000], ";,\t|")
    except csv.Error:
        dialecte = csv.excel
    return [_page(1, "tableur", _tableau(list(csv.reader(io.StringIO(texte), dialecte)), ""))]


def _tableau(lignes, section):
    """L'en-tête est la première ligne remplie sur au moins deux colonnes."""
    sortie, tete = [], None
    for l in lignes:
        pleines = [c for c in l if c.strip()]
        if not pleines:
            continue
        if tete is None:
            if len(pleines) > 1:
                tete = l
            sortie.append(_ligne(" | ".join(pleines), section))
        else:
            sortie.append(_ligne(" | ".join(f"{h} : {c}" if h.strip() else c
                                            for h, c in zip(tete, l) if c.strip()), section))
    return sortie


def _lire(chemin):
    brut = Path(chemin).read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return brut.decode(enc)
        except UnicodeDecodeError:
            pass
    return brut.decode("latin-1")


def _txt(chemin):
    lignes, section = [], ""
    for l in _lire(chemin).splitlines():
        lettres = [c for c in l if c.isalpha()]
        if len(lettres) > 4 and all(c.isupper() for c in lettres) and len(l) < 60:
            section = l.strip()
        lignes.append(_ligne(l, section))
    return [_page(1, "texte", lignes)]


def _json(chemin):
    lignes = []

    def parcourir(v, cle):
        if isinstance(v, dict):
            for k, x in v.items():
                parcourir(x, f"{cle} > {k}" if cle else str(k))
        elif isinstance(v, list):
            for x in v:
                parcourir(x, cle)
        elif v is not None and v != "":
            for morceau in str(v).splitlines():
                lignes.append(_ligne(f"{cle} : {morceau}" if cle else morceau))

    parcourir(json.loads(_lire(chemin)), "")
    return [_page(1, "texte", lignes)]


# ---------------------------------------------------------------- Aperçu

def apercu(chemin, num, bboxes=(), repere="", entiere=False, dpi=150):
    """Image PNG de la page, passages surlignés et repère rouge dans la marge.

    Par défaut, seule la bande de page autour des passages est rendue, pour
    rester lisible. Rend None si le format n'a pas d'aperçu visuel.
    """
    chemin = Path(chemin)
    if chemin.suffix.lower() not in PDF | IMAGES:
        return None
    from PIL import Image, ImageDraw, ImageFont
    if chemin.suffix.lower() in PDF:
        with pymupdf.open(chemin) as doc:
            image = Image.open(io.BytesIO(doc[num - 1].get_pixmap(dpi=dpi).tobytes("png")))
    else:
        image = Image.open(chemin)
    image = image.convert("RGBA")
    calque = Image.new("RGBA", image.size, (0, 0, 0, 0))
    dessin = ImageDraw.Draw(calque)
    L, H = image.size
    for x0, y0, x1, y1 in bboxes:
        cadre = (x0 * L - 3, y0 * H - 1, x1 * L + 3, y1 * H + 1)
        if y1 - y0 > 0.1:  # image : on l'encadre, pour ne pas fausser ses couleurs
            dessin.rectangle(cadre, outline=(201, 48, 58, 255), width=5)
        else:
            dessin.rectangle(cadre, fill=(255, 205, 40, 95))
    if bboxes and repere:
        rayon = L * 0.02
        x = max(rayon + 4, min(b[0] for b in bboxes) * L - rayon - 10)
        premier = min(bboxes, key=lambda b: b[1])
        y = max(rayon + 4, (premier[1] + min(premier[3], premier[1] + 0.03)) / 2 * H)
        dessin.ellipse((x - rayon, y - rayon, x + rayon, y + rayon), fill=(201, 48, 58, 255))
        dessin.text((x, y), repere, fill="white", anchor="mm", font=ImageFont.load_default(rayon * 1.25))
    image = Image.alpha_composite(image, calque).convert("RGB")
    if bboxes and not entiere:
        haut, bas = min(b[1] for b in bboxes) - 0.10, max(b[3] for b in bboxes) + 0.10
        manque = max(0, 0.42 - (bas - haut))
        haut, bas = max(0, haut - manque / 2), min(1, bas + manque / 2)
        image = image.crop((0, int(haut * H), L, int(bas * H)))
    sortie = io.BytesIO()
    image.save(sortie, "PNG")
    return sortie.getvalue()
