"""Mesure la qualité de la recherche sur questions.csv et écrit docs/resultats_evaluation.md.

Lancement : python -m src.evaluation
"""
import csv
import time

import creer_corpus

from .chemins import DONNEES, RACINE
from .indexation import Index
from .recherche import Moteur

METHODES = [("BM25 seul", "mots"), ("Vecteurs seuls", "sens"),
            ("Hybride", "hybride"), ("Hybride + relecture", "complet")]


def evaluer(moteur, questions, mode):
    lignes = []
    for q in questions:
        attendus = {a for a in q["fichier_attendu"].split("|") if a}
        debut = time.perf_counter()
        obtenus = [r["nom"] for r in moteur.chercher(q["question"], mode=mode)["resultats"]]
        duree = time.perf_counter() - debut
        if attendus:
            top1, top3 = bool(obtenus) and obtenus[0] in attendus, bool(attendus & set(obtenus[:3]))
        else:
            top1 = top3 = not obtenus
        lignes.append({**q, "top1": top1, "top3": top3, "obtenus": obtenus, "duree": duree})
    return lignes


def taux(lignes, cle):
    return f"{sum(l[cle] for l in lignes)}/{len(lignes)}" if lignes else "-"


def main():
    # corpus de référence isolé : les fichiers ajoutés par l'utilisateur ne changent pas la mesure
    creer_corpus.main(DONNEES / "evaluation")
    index = Index(DONNEES / "evaluation", DONNEES / "evaluation.db")
    index.synchroniser()
    moteur = Moteur(index)
    moteur.chercher("mise en route")  # charge les modèles avant de chronométrer
    with open(RACINE / "questions.csv", encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f, delimiter=";"))
    bons = [f for f in index.fichiers() if not f["erreur"] and f["methode"] != "fiche"]
    sortie = ["# Résultats de l'évaluation", "",
              f"Corpus : {len(bons)} fichiers, {len(moteur.frag)} fragments. "
              "Généré par `python -m src.evaluation`.", ""]
    echecs = []
    for usage, titre in [("reglage", "Questions de réglage"), ("reserve", "Questions gardées de côté")]:
        qs = [q for q in questions if q["usage"] == usage]
        sortie += [f"## {titre} ({len(qs)})", "", "| Méthode | Top 1 | Rappel à 3 | Codes | Hors corpus | Temps moyen |", "|---|---|---|---|---|---|"]
        for nom, mode in METHODES:
            l = evaluer(moteur, qs, mode)
            avec = [x for x in l if x["type"] != "hors_corpus"]
            sortie.append(f"| {nom} | {taux(avec, 'top1')} | {taux(avec, 'top3')} | "
                          f"{taux([x for x in l if x['type'] == 'code'], 'top1')} | "
                          f"{taux([x for x in l if x['type'] == 'hors_corpus'], 'top1')} | "
                          f"{sum(x['duree'] for x in l) / len(l):.2f} s |")
        echecs += [x for x in l if not x["top1"]]
        sortie.append("")
    sortie += ["Top 1, rappel à 3 et codes sont calculés sur les questions qui ont une réponse dans le corpus.", "",
               "## Échecs de la méthode retenue (hybride + relecture)", ""]
    sortie += [f"- « {e['question']} » : attendu {e['fichier_attendu'] or 'aucun fichier'}, "
               f"obtenu {', '.join(e['obtenus'][:3]) or 'aucun fichier'}" for e in echecs] or ["Aucun."]
    texte = "\n".join(sortie) + "\n"
    (RACINE / "docs" / "resultats_evaluation.md").write_text(texte, encoding="utf-8")
    print(texte)


if __name__ == "__main__":
    main()
