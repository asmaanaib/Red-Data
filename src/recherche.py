"""Recherche en deux temps : présélection hybride (mots exacts + sens), puis relecture par un modèle."""
import math
import re
import unicodedata
from collections import Counter

import numpy as np

from .chemins import DONNEES
from .indexation import vectoriser

RELECTEUR = "BAAI/bge-reranker-v2-m3-int8"
CANDIDATS = 20       # passages retenus par chaque index
A_RELIRE = 12        # passages relus : plus = plus lent
PAR_FICHIER = 3
K_RRF = 60
# Notes du relecteur (sans unité, réglées sur questions.csv)
NOTE_FORTE = -3.0
NOTE_FAIBLE = -6.0
SEUIL_SENS = 0.35    # utilisé seulement par les modes de comparaison

VIDES = set("""le la les l un une des de du d et ou a au aux en dans sur sous pour par avec sans ce cet cette
ces ca c se s sa son ses leur leurs qui que qu quoi dont quel quelle quels quelles est sont etre ont avoir il elle
ils elles on je tu nous vous me m te t ne n pas plus tres y si mon ma mes the an of to in on for with who is are
and what which does do find cherche trouve trouver""".split())

CODE = re.compile(r"""\bISO\s*\d[\d\w-]*          # ISO 13934-1, ISO 105-X12
    | \b(?-i:EN)\s*\d[\d-]* | \bEN\s*\d+-\d+      # EN 81-28, sans confondre avec « en 2026 »
    | \b[a-z]+(?:-[a-z0-9]+)*-?\d[\w-]*           # Err42, ASC-B2, TX-5P-0417
    """, re.I | re.X)


def normaliser(t):
    t = unicodedata.normalize("NFD", t.lower().replace("’", "'").replace("œ", "oe"))
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def mots(t):
    sortie = []
    for m in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", normaliser(t)):
        for x in ([m, *m.split("-")] if "-" in m else [m]):
            if x in VIDES:
                continue
            if x.isalpha() and len(x) > 4 and x[-1] in "sx":
                x = x[:-1]  # pluriel simple
            sortie.append(x)
    return sortie


def compact(t):
    return re.sub(r"\s+", "", normaliser(t))


def codes(question):
    return list(dict.fromkeys(compact(c) for c in CODE.findall(question)))


def contient_code(texte_compact, code):
    # « iso4915 » ne doit pas être trouvé dans « iso49150 » ni « iso4915-2 »
    return re.search(r"(?<![0-9])" + re.escape(code) + r"(?!-?\d)", texte_compact) is not None


def fusion(listes, k=K_RRF):
    scores = {}
    for liste in listes:
        for rang, ident in enumerate(liste, 1):
            scores[ident] = scores.get(ident, 0) + 1 / (k + rang)
    return scores


class BM25:
    def __init__(self, documents, k1=1.5, b=0.75):
        self.docs = [Counter(d) for d in documents]
        self.long = np.array([len(d) for d in documents], dtype=float)
        self.moy = self.long.mean() if len(documents) else 1.0
        self.k1, self.b = k1, b
        self.df = Counter(m for d in self.docs for m in d)

    def idf(self, mot):
        n = self.df.get(mot, 0)
        return math.log(1 + (len(self.docs) - n + 0.5) / (n + 0.5))

    def scores(self, requete):
        s = np.zeros(len(self.docs))
        for m in set(requete):
            if m in self.df:
                tf = np.array([d.get(m, 0) for d in self.docs], dtype=float)
                s += self.idf(m) * tf * (self.k1 + 1) / (
                    tf + self.k1 * (1 - self.b + self.b * self.long / self.moy))
        return s


_relecteur = None


def relecteur():
    """Modèle qui lit la question et le passage ensemble : plus lent, bien plus juste."""
    global _relecteur
    if _relecteur is None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        cache = str(DONNEES / "modeles")
        try:
            _relecteur = TextCrossEncoder(RELECTEUR, cache_dir=cache, local_files_only=True)
        except Exception:
            _relecteur = TextCrossEncoder(RELECTEUR, cache_dir=cache)
    return _relecteur


class Moteur:
    def __init__(self, index):
        self.frag, self.vect = index.fragments()
        self.complets = [f["entete"] + f["texte"] for f in self.frag]
        self.bm25 = BM25([mots(t) for t in self.complets])
        # séparateur de ligne : évite de créer de faux codes en collant deux lignes
        self.compacts = ["|".join(map(compact, t.split("\n"))) for t in self.complets]

    def chercher(self, question, dossiers=None, types=None, limite=5, mode="complet"):
        """Rend {"resultats", "codes_absents"}.

        mode "complet" : présélection hybride puis relecture. Les modes "mots",
        "sens" et "hybride" servent de comparaison dans l'évaluation.
        """
        garde = [i for i, f in enumerate(self.frag)
                 if (not dossiers or f["dossier"] in dossiers) and (not types or f["type"] in types)]
        if not question.strip() or not garde:
            return {"resultats": [], "codes_absents": []}
        requete, demandes = mots(question), codes(question)
        sens = self.vect @ vectoriser([question])[0]
        lexical = self.bm25.scores(requete)
        porteurs = {i: [c for c in demandes if contient_code(self.compacts[i], c)] for i in garde}

        listes = []
        if mode != "mots":
            listes.append(sorted(garde, key=lambda i: -sens[i])[:CANDIDATS])
        if mode != "sens":
            listes.append([i for i in sorted(garde, key=lambda i: -lexical[i]) if lexical[i] > 0][:CANDIDATS])
            listes.append([i for i in sorted(garde, key=lambda i: -lexical[i]) if porteurs[i]][:CANDIDATS])
        scores = fusion(listes)
        ordre = sorted(scores, key=scores.get, reverse=True)
        if mode == "complet":
            choisis = self._varies(ordre)
            notes = relecteur().rerank(question, [self.complets[i] for i in choisis],
                                       batch_size=1)  # par lot, les notes du modèle compressé varient
            scores = dict(zip(choisis, map(float, notes)))
            ordre = sorted(choisis, key=scores.get, reverse=True)

        par_fichier = {}
        for i in ordre:
            par_fichier.setdefault(self.frag[i]["nom"], []).append(i)
        resultats = []
        for nom, ids in par_fichier.items():
            trouves = sorted({c for i in garde if self.frag[i]["nom"] == nom for c in porteurs[i]}) \
                if mode != "sens" else []
            if mode == "complet":
                niveau = self._niveau(scores[ids[0]], demandes, trouves)
            else:
                niveau = "À vérifier" if mode != "sens" and lexical[ids[0]] > 0 or \
                    mode != "mots" and sens[ids[0]] >= SEUIL_SENS else None
            if niveau is None:
                continue
            ids.sort(key=lambda i: -len(porteurs[i]))  # le passage qui porte le code d'abord
            passages = [self.frag[i] for i in ids[:3]]
            presents = {m for i in ids[:3] for m in mots(self.complets[i])}
            resultats.append({
                "nom": nom, "dossier": passages[0]["dossier"], "type": passages[0]["type"],
                "methode": passages[0]["methode"], "niveau": niveau, "codes": trouves,
                "communs": [m for m in dict.fromkeys(requete) if m in presents
                            and not any(m in c.split("-") for c in demandes)],
                "score": max(scores[i] for i in ids), "passages": passages})
        resultats.sort(key=lambda r: (-len(r["codes"]), -r["score"]))
        vus = {c for r in resultats for c in r["codes"]}
        return {"resultats": resultats[:limite], "codes_absents": [c.upper() for c in demandes if c not in vus]}

    def _varies(self, ordre):
        """Limite les passages par fichier, pour qu'un long document n'occupe pas toute la présélection."""
        choisis, compte = [], Counter()
        for i in ordre:
            if compte[self.frag[i]["nom"]] < PAR_FICHIER:
                compte[self.frag[i]["nom"]] += 1
                choisis.append(i)
        return choisis[:A_RELIRE]

    @staticmethod
    def _niveau(note, demandes, trouves):
        if demandes:
            return "Pertinent" if len(trouves) == len(demandes) else \
                "À vérifier" if trouves or note >= NOTE_FORTE else None
        return "Pertinent" if note >= NOTE_FORTE else "À vérifier" if note >= NOTE_FAIBLE else None
