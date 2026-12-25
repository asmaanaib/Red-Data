"""Contrôles de cohérence dans les documents et entre eux.

Ce sont des règles explicites, pas un modèle : chaque signalement montre sa
preuve et peut être vérifié. Une règle qui n'a pas de quoi conclure se tait.
"""
import difflib
import json
import re
from datetime import date

ERREUR, VERIFIER, INFO = "Incohérence", "À vérifier", "Information"
ORDRE = {ERREUR: 0, VERIFIER: 1, INFO: 2}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TELEPHONE = re.compile(r"(?:\+\d{1,3}|\b0)(?:[ .()-]{0,2}\d){8,10}")
REF_RAPPORT = re.compile(r"\bINT-\d{4}-\d+\b")
REVISION = re.compile(r"Réf\.\s*([\w-]+)\s*·\s*Rév\.\s*([A-Z])\b")
OUVERT = re.compile(r"à reprendre|à confirmer|à remplacer|à prévoir", re.I)
SECOURS = re.compile(r"appel en cabine|interphone|téléalarme|alarme", re.I)
ECHEANCE = re.compile(r"avant le (\d{2})/(\d{2})/(\d{4})", re.I)
STATUT = re.compile(r": (non conforme|en retard|rupture|périmé)\s*(?:\||$)", re.I)
OCR_FAIBLE = 0.80


def est_fiche(nom):
    """Une fiche décrit un autre document : elle sert aux contrôles, pas à la recherche."""
    return re.fullmatch(r"metadata( \(\d+\))?\.json", nom.rsplit("/", 1)[-1], re.I) is not None


def analyser(documents, corpus, aujourdhui=None):
    """documents : [{"nom", "pages"}]. Rend les signalements, les plus graves d'abord."""
    docs = [d for d in documents if not est_fiche(d["nom"])]
    sortie = []
    for d in documents:
        if est_fiche(d["nom"]):
            sortie += _fiche(d["nom"], docs, corpus)
    for d in docs:
        sortie += _reperes(d) + _rapport(d, docs, aujourdhui or date.today()) + _statuts(d) + _ocr(d)
    sortie += _revisions(docs) + _meme_personne(docs)
    return sorted(sortie, key=lambda a: ORDRE[a["gravite"]])


def _lignes(doc):
    for p in doc["pages"]:
        for l in p["lignes"]:
            yield p["page"], l


def _preuve(doc, trouvees):
    """trouvees : [(page, ligne)], limitées à la première page concernée pour l'aperçu."""
    page = trouvees[0][0]
    lignes = [l for n, l in trouvees if n == page]
    return {"nom": doc["nom"], "page": page, "texte": "\n".join(l["texte"] for l in lignes),
            "bboxes": [l["bbox"] for l in lignes if l["bbox"]]}


def _signal(gravite, titre, explication, *preuves):
    return {"gravite": gravite, "titre": titre, "explication": explication, "preuves": list(preuves)}


# ------------------------------------------------ fiche de données / document

def _feuilles(v, cle=""):
    if isinstance(v, dict):
        for k, x in v.items():
            yield from _feuilles(x, k)
    elif isinstance(v, list):
        for x in v:
            yield from _feuilles(x, cle)
    else:
        yield cle, v


def _tel(t):
    return re.sub(r"\D", "", t)[-9:]


def _document_decrit(champs, docs, corpus):
    """Le document de même taille que celle déclarée, sinon celui qui contient le nom de la personne."""
    tailles = {v for k, v in champs if k == "size" and isinstance(v, int)}
    for d in docs:
        if tailles and (corpus / d["nom"]).stat().st_size in tailles:
            return d
    noms = [v.lower() for k, v in champs if k in ("candidate_name", "name") and isinstance(v, str) and len(v) > 4]
    return next((d for d in docs if any(n in l["texte"].lower() for n in noms for _, l in _lignes(d))), None)


def _fiche(nom, docs, corpus):
    try:
        champs = list(_feuilles(json.loads((corpus / nom).read_text(encoding="utf-8-sig"))))
    except (OSError, ValueError):
        return []
    doc = _document_decrit(champs, docs, corpus)
    if not doc:
        return []
    lignes = list(_lignes(doc))
    confiance = next((v for k, v in champs if k == "confidence" and isinstance(v, str)), None)
    sortie = []

    def comparer(cles, motif, norme, quoi, consequence):
        dans_doc = [(m, p, l) for p, l in lignes for m in motif.findall(l["texte"])]
        for k, v in champs:
            if k not in cles or not isinstance(v, str) or not dans_doc:
                continue
            if norme(v) in {norme(m) for m, _, _ in dans_doc}:
                continue
            proche, page, ligne = max(dans_doc, key=lambda x: difflib.SequenceMatcher(None, norme(v), norme(x[0])).ratio())
            texte = f"La fiche indique « {v} », le document « {proche} ». {consequence}"
            if confiance == "high":
                texte += " La fiche se déclare pourtant en confiance « high »."
            sortie.append(_signal(ERREUR, f"{quoi} différent entre la fiche et le document", texte,
                                  {"nom": nom, "page": 1, "texte": f"{k} : {v}", "bboxes": []},
                                  _preuve(doc, [(page, ligne)])))

    comparer({"email"}, EMAIL, str.lower, "E-mail", "Un message envoyé à l'adresse de la fiche n'arriverait pas.")
    comparer({"mobile", "phone"}, TELEPHONE, _tel, "Téléphone", "La personne ne serait pas joignable à ce numéro.")

    vides = {k for k, v in champs if v is None or v == ""}
    manques = []
    for cle, libelle, motif in [("education_level", "formation", r"formation|education|études"),
                                ("experience", "expérience", r"exp[ée]rience")]:
        titre = next(((p, l) for p, l in lignes if l["section"] == l["texte"] and re.search(motif, l["texte"], re.I)), None)
        if cle in vides and titre:
            suite = [(p, l) for p, l in lignes if l["section"] == titre[1]["texte"]][:3]
            manques.append((cle, libelle, suite))
    if manques:
        sortie.append(_signal(
            ERREUR, "Champs vides alors que le document contient l'information",
            f"Non renseigné dans la fiche : {', '.join(m[1] for m in manques)}. Le document a pourtant une rubrique pour chacun. "
            "L'extraction de la fiche est donc incomplète.",
            {"nom": nom, "page": 1, "texte": "\n".join(f"{m[0]} : vide" for m in manques), "bboxes": []},
            _preuve(doc, [x for m in manques for x in m[2]])))
    return sortie


# ------------------------------------------------ dans un document

def _reperes(doc):
    """Lettres repères d'un tableau de mesures absentes du croquis (et inversement)."""
    sortie = []
    for p in doc["pages"]:
        tableau = {l["texte"][0]: l for l in p["lignes"] if re.match(r"[A-Z] \| .+\d", l["texte"])}
        dessin = {l["texte"]: l for l in p["lignes"] if re.fullmatch(r"[A-Z]", l["texte"])}
        if len(tableau) < 3 or len(set(tableau) & set(dessin)) < 2:
            continue
        for absents, source, ou, manque in [(sorted(set(tableau) - set(dessin)), tableau, "le tableau", "le croquis"),
                                            (sorted(set(dessin) - set(tableau)), dessin, "le croquis", "le tableau")]:
            if absents:
                liste = " et ".join(absents) if len(absents) < 3 else ", ".join(absents)
                sortie.append(_signal(
                    ERREUR, f"Repère{'s' if len(absents) > 1 else ''} {liste} : dans {ou}, pas sur {manque}",
                    f"Les autres repères figurent aux deux endroits. Sans indication sur {manque}, "
                    "on ne sait pas exactement où prendre la mesure.",
                    _preuve(doc, [(p["page"], source[a]) for a in absents])))
    return sortie


def _suite(doc, docs):
    """Autre rapport qui cite le numéro de celui-ci."""
    propres = {m for _, l in _lignes(doc) if not l["section"] for m in REF_RAPPORT.findall(l["texte"])}
    for d in docs:
        if d is doc:
            continue
        for p, l in _lignes(d):
            if l["section"] and propres & set(REF_RAPPORT.findall(l["texte"])):
                return d, (p, l)
    return None


def _rapport(doc, docs, aujourdhui):
    lignes = list(_lignes(doc))
    remise = [(p, l) for p, l in lignes if re.match(r"Remis en service : Oui", l["texte"], re.I)]
    if not remise:
        return []
    ouverts = [(p, l) for p, l in lignes if OUVERT.search(l["texte"])]
    suite = _suite(doc, docs)
    sortie = []
    if ouverts:
        secours = any(SECOURS.search(l["texte"]) for _, l in ouverts)
        titre = "Remis en service avec un défaut sur l'appel de secours" if secours else "Remis en service avec des points non résolus"
        texte = f"Le rapport laisse {len(ouverts)} point{'s' if len(ouverts) > 1 else ''} en suspens."
        if secours:
            texte += " L'un d'eux touche l'appel en cabine : à faire valider par un spécialiste."
        preuves = [_preuve(doc, ouverts + remise)]
        if suite:
            texte += f" Un rapport ultérieur le cite ({suite[0]['nom'].rsplit('/', 1)[-1]}) : vérifier que tout y est traité."
            travaux = [(p, l) for p, l in _lignes(suite[0]) if l["section"] == "Travaux" and l["texte"] != "Travaux"]
            preuves.append(_preuve(suite[0], [suite[1]] + travaux))
        sortie.append(_signal(VERIFIER, titre, texte, *preuves))
    if not suite:
        for p, l in lignes:
            m = ECHEANCE.search(l["texte"])
            try:
                limite = m and date(int(m[3]), int(m[2]), int(m[1]))
            except ValueError:
                continue
            if limite and limite < aujourdhui:
                sortie.append(_signal(VERIFIER, "Échéance dépassée sans suite connue",
                                      f"Un passage était prévu avant le {limite:%d/%m/%Y} et aucun autre rapport ne cite celui-ci.",
                                      _preuve(doc, [(p, l)])))
    return sortie


def _statuts(doc):
    par_statut = {}
    for p, l in _lignes(doc):
        m = STATUT.search(l["texte"])
        if m:
            par_statut.setdefault(m[1].lower(), []).append((p, l))
    return [_signal(VERIFIER, f"Statut « {s} » relevé dans un document",
                    "Le document signale lui-même ce point. Rien n'indique ici qu'il a été traité.", _preuve(doc, t))
            for s, t in par_statut.items()]


def _ocr(doc):
    faibles = [(p, l) for p, l in _lignes(doc) if l["conf"] is not None and l["conf"] < OCR_FAIBLE and len(l["texte"]) > 3]
    if not faibles:
        return []
    return [_signal(VERIFIER, "Lecture incertaine sur un document scanné",
                    f"{len(faibles)} ligne{'s' if len(faibles) > 1 else ''} lue{'s' if len(faibles) > 1 else ''} avec moins de "
                    f"{OCR_FAIBLE:.0%} de confiance. À relire sur l'original.", _preuve(doc, faibles))]


# ------------------------------------------------ entre documents

def _valeurs(doc):
    """{libellé: (valeur, page, ligne)} pour les lignes « libellé : valeur » et « A | libellé | valeur »."""
    v = {}
    for p, l in _lignes(doc):
        m = re.fullmatch(r"([^|:]{2,40}) : ([^|]+)", l["texte"]) or re.fullmatch(r"(?:[A-Z] \| )?([^|:]{2,40}) \| ([^|]+)", l["texte"])
        if m:
            v.setdefault(m[1].strip().lower(), (m[2].strip(), p, l))
    return v


def _revisions(docs):
    groupes = {}
    for d in docs:
        m = next((m for p, l in _lignes(d) if not l["section"] for m in [REVISION.search(l["texte"])] if m), None)
        if m:
            groupes.setdefault(m[1], []).append((m[2], d))
    sortie = []
    for ref, versions in groupes.items():
        versions.sort(key=lambda x: x[0])
        derniere, actuel = versions[-1]
        for rev, ancien in versions[:-1]:
            if rev == derniere:
                continue
            a, b = _valeurs(ancien), _valeurs(actuel)
            ecarts = [k for k in a if k in b and a[k][0].lower() != b[k][0].lower()]
            if not ecarts:
                continue
            detail = " ; ".join(f"{k} : {a[k][0]} → {b[k][0]}" for k in ecarts[:4])
            sortie.append(_signal(
                VERIFIER, f"{ref} : l'ancienne révision {rev} est encore présente",
                f"La révision {derniere} existe aussi et {len(ecarts)} valeur{'s ont' if len(ecarts) > 1 else ' a'} changé. {detail}."
                " Risque de travailler sur la mauvaise version.",
                _preuve(ancien, [a[k][1:] for k in ecarts]), _preuve(actuel, [b[k][1:] for k in ecarts])))
    return sortie


def _meme_personne(docs):
    par_email = {}
    for d in docs:
        for p, l in _lignes(d):
            for m in EMAIL.findall(l["texte"]):
                par_email.setdefault(m.lower(), {}).setdefault(d["nom"], (d, p, l))
    return [_signal(INFO, "Même adresse e-mail dans plusieurs documents",
                    f"« {e} » apparaît dans {len(t)} fichiers : probablement plusieurs versions d'un même dossier.",
                    *[_preuve(d, [(p, l)]) for d, p, l in list(t.values())[:2]])
            for e, t in par_email.items() if len(t) > 1]
