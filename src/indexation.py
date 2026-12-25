"""Index local : découpage en fragments, vecteurs et stockage SQLite."""
import hashlib
import json
import os
import sqlite3
import urllib.error
from pathlib import Path

import numpy as np

from . import vision
from .anomalies import est_fiche
from .chemins import CORPUS, DONNEES
from .extraction import ErreurExtraction, extraire

MODELE = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MAX_TOKENS = 120  # le modèle tronque à 128
VERSION = 4  # à augmenter si l'extraction, le découpage ou les tables changent : force la réindexation

VISUELS = {".pdf", ".png", ".jpg", ".jpeg"}

_modele = None


def modele():
    global _modele
    if _modele is None:
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from fastembed import TextEmbedding
        cache = str(DONNEES / "modeles")
        try:  # d'abord hors ligne ; le téléchargement ne sert qu'au premier lancement
            _modele = TextEmbedding(MODELE, cache_dir=cache, local_files_only=True)
        except Exception:
            _modele = TextEmbedding(MODELE, cache_dir=cache)
    return _modele


def vectoriser(textes):
    v = np.array(list(modele().embed(textes)), dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def nb_tokens(texte):
    return len(modele().model.tokenizer.encode(texte).ids)


def decouper(pages, nom):
    """Regroupe les lignes d'une même section sans dépasser la limite du modèle."""
    titre = next((p["titre"] for p in pages if p["titre"]), "")
    fragments = []
    for page in pages:
        sections = {}
        for l in page["lignes"]:
            sections.setdefault(l["section"], []).append(l)
        for section, lignes in sections.items():
            entete = "[" + " | ".join(x for x in (titre, Path(nom).stem, section) if x) + "]\n"
            limite = MAX_TOKENS - nb_tokens(entete)
            groupe, taille = [], 0
            for l in _couper_longues(lignes, limite):
                n = nb_tokens(l["texte"])
                if groupe and taille + n > limite:
                    fragments.append(_fragment(page, section, entete, groupe))
                    # recouvrement : la dernière ligne, si elle est courte
                    groupe = groupe[-1:] if nb_tokens(groupe[-1]["texte"]) + n < limite // 2 else []
                    taille = sum(nb_tokens(x["texte"]) for x in groupe)
                groupe.append(l)
                taille += n
            # un titre seul n'apporte rien : il est déjà dans l'en-tête des autres fragments
            if groupe and not (len(groupe) == 1 and groupe[0]["texte"] == section and len(sections) > 1):
                fragments.append(_fragment(page, section, entete, groupe))
    return fragments


def _couper_longues(lignes, limite):
    for l in lignes:
        if nb_tokens(l["texte"]) <= limite:
            yield l
            continue
        morceau = []
        for mot in l["texte"].split():
            if morceau and nb_tokens(" ".join(morceau + [mot])) > limite:
                yield {**l, "texte": " ".join(morceau)}
                morceau = morceau[-10:]
            morceau.append(mot)
        yield {**l, "texte": " ".join(morceau)}


def _fragment(page, section, entete, lignes):
    utiles = [l for l in lignes if l["texte"] != section] or lignes
    return {"page": page["page"], "section": section, "entete": entete,
            "texte": "\n".join(l["texte"] for l in utiles),
            "bboxes": [l["bbox"] for l in utiles if l["bbox"]]}


class Index:
    def __init__(self, corpus=CORPUS, base=DONNEES / "index.db", voir=True):
        self.voir = voir
        self.corpus = Path(corpus)
        self.corpus.mkdir(parents=True, exist_ok=True)
        Path(base).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(base), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        if self.db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
            self.db.executescript(f"DROP TABLE IF EXISTS fragments; DROP TABLE IF EXISTS fichiers;"
                                  f"PRAGMA user_version = {VERSION};")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS fichiers(
                id INTEGER PRIMARY KEY, nom TEXT UNIQUE, dossier TEXT, type TEXT, empreinte TEXT,
                methode TEXT, conf_moy REAL, conf_min REAL, erreur TEXT, texte TEXT, sans_vision INTEGER, pages TEXT);
            CREATE TABLE IF NOT EXISTS fragments(
                id INTEGER PRIMARY KEY, fichier_id INTEGER, page INTEGER, section TEXT,
                entete TEXT, texte TEXT, bboxes TEXT, vecteur BLOB);
            CREATE INDEX IF NOT EXISTS i_frag ON fragments(fichier_id);
        """)

    def synchroniser(self, progres=lambda i, n, nom: None):
        """Aligne l'index sur le dossier corpus. Rend True si quelque chose a changé."""
        presents = {p.relative_to(self.corpus).as_posix(): p
                    for p in sorted(self.corpus.rglob("*"))
                    if p.is_file() and not p.name.startswith((".", "~$"))}
        connus = {r["nom"]: r["empreinte"] for r in self.db.execute("SELECT nom, empreinte FROM fichiers")}
        disparus = set(connus) - set(presents)
        for nom in disparus:
            self._oublier(nom)
        self.db.commit()
        empreintes = {n: hashlib.sha256(p.read_bytes()).hexdigest()
                      for n, p in presents.items()}
        a_faire = [n for n in presents if connus.get(n) != empreintes[n]]
        vues = {}
        # l'exemplaire déjà indexé fait foi, sinon le premier par ordre alphabétique
        deja = {r["nom"] for r in self.db.execute("SELECT nom FROM fichiers WHERE erreur IS NULL")}
        for n in sorted(presents, key=lambda n: (n not in deja or connus.get(n) != empreintes[n], n)):
            vues.setdefault(empreintes[n], n)
        # deux exemplaires indexés à la fois : n'en garder qu'un
        a_faire += [n for n in presents if n in deja and n not in a_faire and vues[empreintes[n]] != n]
        # un doublon dont l'original a disparu doit être indexé à son tour
        a_faire += [r["nom"] for r in self.db.execute("SELECT nom FROM fichiers WHERE erreur LIKE 'doublon%'")
                    if r["nom"] not in a_faire and vues.get(empreintes[r["nom"]]) == r["nom"]]
        # fichiers indexés sans description d'images : à reprendre dès que le modèle est là
        self.vision_ok = self.voir and vision.disponible()
        if self.vision_ok:
            a_faire += [r["nom"] for r in self.db.execute("SELECT nom FROM fichiers WHERE sans_vision = 1")
                        if r["nom"] not in a_faire]
        for i, nom in enumerate(a_faire):
            progres(i, len(a_faire), nom)
            original = vues[empreintes[nom]]
            self._indexer(nom, presents[nom], empreintes[nom], None if original == nom else original)
        return bool(disparus or a_faire)

    def _oublier(self, nom):
        self.db.execute("DELETE FROM fragments WHERE fichier_id IN (SELECT id FROM fichiers WHERE nom=?)", (nom,))
        self.db.execute("DELETE FROM fichiers WHERE nom=?", (nom,))

    def _indexer(self, nom, chemin, empreinte, original):
        erreur, pages, fragments, vu = None, [], [], self.vision_ok
        if original:
            erreur = f"doublon de {original}"
        else:
            try:
                try:
                    pages = extraire(chemin, vu)
                except (urllib.error.URLError, TimeoutError):  # Ollama arrêté en cours de route : le texte reste utile
                    vu = False
                    pages = extraire(chemin)
                fragments = [] if est_fiche(nom) else decouper(pages, nom)
            except ErreurExtraction as e:
                erreur = str(e)
        vecteurs = vectoriser([f["entete"] + f["texte"] for f in fragments]) if fragments else []
        confs = [l["conf"] for p in pages for l in p["lignes"] if l["conf"] is not None]
        texte = "\n\n".join(f"— Page {p['page']} —\n" + "\n".join(l["texte"] for l in p["lignes"]) for p in pages)
        dossier = nom.split("/")[0] if "/" in nom else "(racine)"
        with self.db:  # tout ou rien
            self._oublier(nom)
            fid = self.db.execute(
                "INSERT INTO fichiers(nom,dossier,type,empreinte,methode,conf_moy,conf_min,erreur,texte,sans_vision,pages) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (nom, dossier, chemin.suffix.lower().lstrip(".").upper(), empreinte,
                 "fiche" if est_fiche(nom) else " + ".join(sorted({p["methode"] for p in pages})),
                 sum(confs) / len(confs) if confs else None, min(confs) if confs else None,
                 erreur, texte, int(self.voir and not vu and Path(nom).suffix.lower() in VISUELS),
                 json.dumps(pages, ensure_ascii=False))).lastrowid
            self.db.executemany(
                "INSERT INTO fragments(fichier_id,page,section,entete,texte,bboxes,vecteur) VALUES(?,?,?,?,?,?,?)",
                [(fid, f["page"], f["section"], f["entete"], f["texte"], json.dumps(f["bboxes"]), v.tobytes())
                 for f, v in zip(fragments, vecteurs)])

    def fichiers(self):
        return [dict(r) for r in self.db.execute(
            "SELECT id, nom, dossier, type, empreinte, methode, conf_moy, conf_min, erreur, texte, sans_vision "
            "FROM fichiers ORDER BY nom")]

    def documents(self):
        """Contenu structuré des fichiers lisibles, pour les contrôles de cohérence."""
        return [{"nom": r["nom"], "pages": json.loads(r["pages"])} for r in self.db.execute(
            "SELECT nom, pages FROM fichiers WHERE erreur IS NULL ORDER BY nom")]

    def fragments(self):
        lignes = [dict(r) for r in self.db.execute(
            "SELECT f.*, d.nom, d.dossier, d.type, d.methode FROM fragments f "
            "JOIN fichiers d ON d.id = f.fichier_id ORDER BY f.id")]
        for l in lignes:
            l["bboxes"] = json.loads(l["bboxes"])
        vecteurs = np.array([np.frombuffer(l.pop("vecteur"), dtype=np.float32) for l in lignes])
        return lignes, vecteurs
