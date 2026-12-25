"""Description locale des croquis et photos, via Ollama. Aucune image ne quitte le poste.

Les portraits ne sont jamais décrits : l'apparence d'une personne ne doit pas
devenir un critère de recherche, en particulier pour les CV.
"""
import base64
import hashlib
import json
import os
import re
import urllib.request

from .chemins import DONNEES

ADRESSE = "http://127.0.0.1:11434"
MODELE_VISION = "qwen2.5vl:3b"
SECTION = "Croquis ou photo"
CACHE = DONNEES / "descriptions.json"

Q_PERSONNE = "Y a-t-il une personne ou un visage humain sur cette image ? Réponds seulement OUI ou NON."
Q_DESCRIPTION = ("Décris en français, en deux phrases courtes, ce que montre cette image : photo ou croquis, "
                 "type d'objet, forme, couleurs, détails visibles. N'invente rien.")


def disponible():
    try:
        with urllib.request.urlopen(ADRESSE + "/api/tags", timeout=3) as r:
            return any(m["name"] == MODELE_VISION for m in json.load(r)["models"])
    except (OSError, ValueError, KeyError):
        return False


def _demander(png, question, maxi):
    corps = json.dumps({"model": MODELE_VISION, "prompt": question, "stream": False, "keep_alive": "5m",
                        "images": [base64.b64encode(png).decode()],
                        "options": {"temperature": 0, "num_predict": maxi}}).encode()
    requete = urllib.request.Request(ADRESSE + "/api/generate", corps, {"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=240) as r:
        return json.load(r)["response"].strip()


def decrire(png):
    """Rend la description, ou "" si l'image montre une personne. Lève OSError si Ollama échoue."""
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    cle = hashlib.sha256((MODELE_VISION + Q_DESCRIPTION).encode() + png).hexdigest()
    if cle not in cache:
        # dans le doute (réponse autre que NON), on ne décrit pas
        personne = not _demander(png, Q_PERSONNE, 5).upper().startswith("NON")
        texte = "" if personne else _demander(png, Q_DESCRIPTION, 160)
        cache[cle] = re.sub(r"\s+", " ", texte)
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        provisoire = CACHE.with_suffix(".tmp")
        provisoire.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(provisoire, CACHE)
    return cache[cle]
