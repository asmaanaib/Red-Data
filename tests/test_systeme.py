"""Lancement : python -m unittest discover tests"""
import shutil
import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.extraction import _zones_visuelles, extraire
from src.chemins import RACINE
from src.indexation import Index
from src.recherche import codes, compact, contient_code

EXPLORE = RACINE / "explore"


def textes(chemin):
    return [l["texte"] for p in extraire(chemin) for l in p["lignes"]]


DEPART = unittest.skipUnless(EXPLORE.exists(), "documents de départ absents (non publiés)")


@DEPART
class Extraction(unittest.TestCase):
    def test_tableau_garde_ses_entetes(self):
        t = textes(EXPLORE / "industrie/ASCENSEUR-CORP001.pdf")
        self.assertIn("Date : 12/12 | Heure : 18:07 | Code : Err42 | Sous-code : 101 | Étage : 3 | Nb : 4", t)
        self.assertIn("EN 81-28", t)

    def test_coutures_et_essais_separes(self):
        t = textes(EXPLORE / "textile/TEXTILE-CORP001.pdf")
        self.assertIn("Côtés : 516", t)
        self.assertFalse([l for l in t if "516" in l and "ISO" in l])

    def test_scan_lu_par_ocr(self):
        pages = extraire(EXPLORE / "cv/cv.pdf")
        self.assertEqual(pages[0]["methode"], "OCR")
        self.assertIn("DeepSeek-R1", " ".join(l["texte"] for l in pages[0]["lignes"]))


@DEPART
class ZonesVisuelles(unittest.TestCase):
    def zones(self, chemin):
        with pymupdf.open(chemin) as doc:
            page = doc[0]
            return len(_zones_visuelles(page, [pymupdf.Rect(t.bbox) for t in page.find_tables().tables]))

    def test_photo_et_croquis_mais_pas_les_tableaux(self):
        self.assertEqual(self.zones(EXPLORE / "textile/TEXTILE-CORP001.pdf"), 2)
        self.assertEqual(self.zones(EXPLORE / "industrie/ASCENSEUR-CORP001.pdf"), 0)
        self.assertEqual(self.zones(RACINE / "corpus/industrie/ASCENSEUR-FICTIF003.pdf"), 0)


class Codes(unittest.TestCase):
    def test_reperage(self):
        self.assertEqual(codes("Err42 étage 3"), ["err42"])
        self.assertEqual(codes("norme ISO 13934-1 et EN 81-28"), ["iso13934-1", "en81-28"])
        self.assertEqual(codes("embauche en 2026"), [])

    def test_pas_de_faux_positif(self):
        self.assertFalse(contient_code(compact("ISO 49150"), "iso4915"))
        self.assertFalse(contient_code(compact("Err421"), "err42"))


class Indexation(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.corpus = self.tmp / "corpus"
        self.index = Index(self.corpus, self.tmp / "i.db", voir=False)

    def tearDown(self):
        self.index.db.close()
        shutil.rmtree(self.tmp)

    def etats(self):
        self.index.synchroniser()
        return {f["nom"]: f["erreur"] for f in self.index.fichiers()}

    def test_erreurs_doublons_et_suppression(self):
        (self.corpus / "a.txt").write_text("Le chat dort sur le canapé.", encoding="utf-8")
        (self.corpus / "b.txt").write_text("Le chat dort sur le canapé.", encoding="utf-8")
        (self.corpus / "casse.pdf").write_bytes(b"pas un pdf")
        (self.corpus / "plan.dwg").write_bytes(b"x")
        (self.corpus / "vide.txt").write_text("")
        e = self.etats()
        self.assertIsNone(e["a.txt"])
        self.assertEqual(e["b.txt"], "doublon de a.txt")
        self.assertTrue(e["casse.pdf"] and e["plan.dwg"] and e["vide.txt"])
        self.assertFalse(self.index.synchroniser(), "rien n'a changé : pas de réindexation")
        (self.corpus / "a.txt").unlink()
        self.assertIsNone(self.etats()["b.txt"], "l'ancien doublon devient l'original")
        self.assertEqual({f["nom"] for f in self.index.fragments()[0]}, {"b.txt"})


if __name__ == "__main__":
    unittest.main()
