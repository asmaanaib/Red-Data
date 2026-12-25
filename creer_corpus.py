"""Crée le corpus de démonstration : documents de départ + documents fictifs.

Les documents ajoutés sont inventés et portent la mention « Données fictives ».
Le script n'écrase jamais un fichier déjà présent dans corpus/.
"""
import csv
import json
import shutil
from pathlib import Path

import docx
import openpyxl
import pymupdf

RACINE = Path(__file__).parent
C = RACINE / "corpus"
MENTION = "Document d'exercice. Données fictives."
crees = 0


def cible(nom):
    global crees
    p = C / nom
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        return None
    crees += 1
    return p


def pdf(nom, titre, ref, sections, image=False):
    """sections : [(titre, lignes de tableau ou texte)]"""
    p = cible(nom)
    if not p:
        return
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((40, 60), titre, fontsize=20, fontname="hebo")
    page.insert_text((40, 80), ref, fontsize=9)
    y = 110
    for nom_s, lignes in sections:
        page.insert_text((40, y), nom_s, fontsize=12, fontname="hebo")
        y += 8
        if isinstance(lignes, str):
            reste = page.insert_textbox((40, y, 555, y + 90), lignes, fontsize=10)
            assert reste >= 0, nom
            y += 90 - reste + 18
            continue
        n = len(lignes[0])
        larg = 515 / n
        for l in lignes:
            for j, c in enumerate(l):
                r = pymupdf.Rect(40 + j * larg, y, 40 + (j + 1) * larg, y + 20)
                page.draw_rect(r, color=(.6, .6, .65), width=.8)
                assert pymupdf.get_text_length(c, fontsize=9.5) < larg - 8, (nom, c)
                page.insert_text((r.x0 + 5, r.y0 + 14), c, fontsize=9.5)
            y += 20
        y += 24
    page.insert_text((40, 810), MENTION, fontsize=8)
    if image:
        page.get_pixmap(dpi=130).save(str(p))
    else:
        doc.save(str(p))
    doc.close()


def word(nom, titre, sections):
    p = cible(nom)
    if not p:
        return
    d = docx.Document()
    d.add_heading(titre, 0)
    for nom_s, contenu in sections:
        d.add_heading(nom_s, 1)
        if isinstance(contenu, str):
            d.add_paragraph(contenu)
        else:
            t = d.add_table(rows=0, cols=len(contenu[0]), style="Table Grid")
            for l in contenu:
                for cell, v in zip(t.add_row().cells, l):
                    cell.text = v
    d.add_paragraph(MENTION)
    d.save(str(p))


def main(destination=None):
    global C
    if destination:
        C = Path(destination)
    # 1. Documents de départ (le JSON et text.txt du CV sont le même contenu que le PDF : non copiés)
    for source, nom in [("cv/cv.pdf", "cv/cv.pdf"),
                        ("cv/metadata.json",) * 2,  # fiche : sert aux contrôles, pas à la recherche
                        ("industrie/ASCENSEUR-CORP001.pdf",) * 2, ("textile/TEXTILE-CORP001.pdf",) * 2]:
        source = RACINE / "explore" / source
        if not source.exists():  # non publiés : le reste du corpus est créé quand même
            print(f"Document de départ absent, ignoré : {nom}")
            continue
        p = cible(nom)
        if p:
            shutil.copy2(source, p)

    # 2. Industrie
    pdf("industrie/ASCENSEUR-FICTIF002.pdf", "Rapport d'intervention", "ASCENSEUR-FICTIF002 · N° INT-2026-1203", [
        ("Appareil", [["Site", "Immeuble B, 7 niveaux", "Appareil", "ASC-B2"], ["Contrôleur", "NICE3000new", "Charge", "630 kg / 8 pers."]]),
        ("Motif", "Visite de suite après l'intervention INT-2026-1187."),
        ("Travaux", [["Contact de porte palière remplacé à l'étage 3"], ["Interphone de cabine réparé, essai concluant avec le central"], ["Essai de marche sur 30 trajets, aucun défaut"]]),
        ("État au départ", [["Remis en service", "Oui, sans réserve"], ["Date", "18/12/2026"]])])
    pdf("industrie/ASCENSEUR-FICTIF003.pdf", "Rapport d'intervention", "ASCENSEUR-FICTIF003 · N° INT-2026-1175", [
        ("Appareil", [["Site", "Clinique Atlas, 5 niveaux", "Appareil", "ASC-K1"], ["Contrôleur", "NICE3000new", "Charge", "1000 kg / 13 pers."]]),
        ("Appel", [["Message", "La porte reste bloquée au rez-de-chaussée"], ["Reçu", "10/12/2026, 14:05"]]),
        ("Historique", [["Date", "Heure", "Code", "Sous-code", "Étage"], ["10/12", "13:48", "Err48", "101", "0"], ["10/12", "13:59", "Err48", "101", "0"]]),
        ("Travaux", [["Caillou retiré du rail de porte"], ["Courroie de l'opérateur retendue"]])])
    word("industrie/contrat_maintenance.docx", "Contrat de maintenance d'ascenseurs", [
        ("Objet", "Entretien préventif et dépannage de deux ascenseurs de l'Immeuble B pour une durée de trois ans."),
        ("Délais", [["Personne bloquée en cabine", "Arrivée sous 45 minutes"], ["Appareil à l'arrêt", "Arrivée sous 4 heures"], ["Visite préventive", "Toutes les 6 semaines"]]),
        ("Prix", "Le forfait annuel est de 18 000 dirhams hors taxes, payable par trimestre."),
        ("Résiliation", "Chaque partie peut mettre fin au contrat avec un préavis de trois mois.")])
    p = cible("industrie/pieces_detachees.xlsx")
    if p:
        wb = openpyxl.Workbook()
        f = wb.active
        f.title = "Stock"
        for l in [["Référence", "Désignation", "Quantité", "Emplacement", "Remarque"],
                  ["PD-1042", "Contact de porte palière", 6, "Étagère A3", MENTION], ["PD-1077", "Courroie opérateur de porte", 2, "Étagère A4", ""],
                  ["PD-2010", "Bouton d'appel cabine", 11, "Étagère B1", ""], ["PD-3300", "Câble de traction 8 mm", 1, "Sol zone C", "À recommander"]]:
            f.append(l)
        wb.save(str(p))

    # 3. Textile
    pdf("textile/TEXTILE-FICTIF001-revA.pdf", "Fiche technique", "TEXTILE-FICTIF001 · Réf. TX-5P-0417 · Rév. A", [
        ("Article", [["Article", "Pantalon femme, 5 poches"], ["Statut", "Remplacée par la révision B"], ["Fermeture", "Zip métal, 1 bouton"], ["Bas", "Ourlet 2 cm"]]),
        ("Mesures à plat, taille 38", [["1/2 ceinture", "38 cm"], ["1/2 bas", "24 cm"], ["Entrejambe", "80 cm"]]),
        ("Matières", [["Tissu", "Sergé 3/1, 11 oz, 98 % CO 2 % EA"]])])
    pdf("textile/TEXTILE-FICTIF002.pdf", "Fiche technique", "TEXTILE-FICTIF002 · Réf. TX-JU-0220 · Rév. A", [
        ("Article", [["Article", "Jupe plissée mi-longue"], ["Taille de base", "38"], ["Fermeture", "Zip invisible côté gauche"]]),
        ("Mesures à plat, taille 38", [["1/2 ceinture", "35 cm"], ["Longueur totale", "72 cm"]]),
        ("Matières", [["Tissu", "Crêpe, 100 % polyester recyclé"], ["Doublure", "Voile polyester"]])])
    pdf("textile/TEXTILE-FICTIF003.pdf", "Fiche technique", "TEXTILE-FICTIF003 · Réf. TX-CH-0101 · Rév. C", [
        ("Article", [["Article", "Chemise homme, manches longues"], ["Taille de base", "40"], ["Col", "Italien, thermocollé"], ["Fermeture", "7 boutons nacre"]]),
        ("Matières", [["Tissu", "Popeline, 120 g/m2, 100 % CO"]]),
        ("Coutures (ISO 4915)", [["Côtés", "Couture rabattue 401"], ["Ourlet", "301"]])])
    word("textile/rapport_essais_labo.docx", "Rapport d'essais de laboratoire", [
        ("Échantillon", "Tissu sergé prélevé sur la référence TX-5P-0417, révision B."),
        ("Résultats", [["Essai", "Norme", "Note ou écart", "Verdict"], ["Solidité au frottement à sec", "ISO 105-X12", "4", "Conforme"],
                       ["Solidité au frottement humide", "ISO 105-X12", "2", "Non conforme"], ["Retrait au lavage", "ISO 5077", "-2,5 %", "Conforme"]]),
        ("Conclusion", "La couleur dégorge sur support humide. Un nouveau fixateur de teinture est recommandé.")])
    p = cible("textile/commandes_tissus.csv")
    if p:
        with open(p, "w", encoding="utf-8-sig", newline="") as g:
            csv.writer(g, delimiter=";").writerows([
                ["Commande", "Fournisseur", "Tissu", "Métrage", "Livraison", "Remarque"],
                ["CMD-881", "Filature Exemple Nord", "Sergé denim 13 oz", "1200 m", "12/01/2027", MENTION],
                ["CMD-882", "Tissages Exemple Sud", "Popeline blanche", "800 m", "20/01/2027", ""],
                ["CMD-883", "Tissages Exemple Sud", "Crêpe recyclé noir", "450 m", "En retard", ""]])

    # 4. CV (personnes inventées)
    pdf("cv/cv_fictif_analyste.pdf", "Profil fictif A", "Analyste de données · Rabat · profil.fictif.a@exemple.ma", [
        ("Expériences", "Deux ans dans une compagnie d'assurance. Tableaux de bord Power BI et Tableau, requêtes SQL, nettoyage de données avec pandas. Prévision des sinistres avec scikit-learn."),
        ("Compétences", "SQL, Python, Power BI, Tableau, Excel avancé, statistiques."),
        ("Langues", "Arabe, français, espagnol.")])
    # fiche volontairement fautive, pour montrer le contrôle de cohérence
    p = cible("cv/metadata (2).json")
    if p:
        p.write_text(json.dumps({"candidate_name": "Profil fictif A", "email": "profil.fictf.a@exemple.ma",
                                 "experience": None, "confidence": "high", "remarque": MENTION},
                                ensure_ascii=False, indent=2), encoding="utf-8")
    word("cv/cv_fictif_frontend.docx", "Profil fictif B", [
        ("Profil", "Développeuse d'interfaces web, quatre ans d'expérience à Tanger."),
        ("Expériences", "Refonte d'une boutique en ligne avec React et TypeScript. Accessibilité et tests automatisés avec Cypress."),
        ("Compétences", "React, Vue, TypeScript, CSS, Figma."), ("Langues", "Français, anglais courant.")])
    p = cible("cv/cv_fictif_comptable.txt")
    if p:
        p.write_text("Profil fictif C\nComptable confirmé, Marrakech\n\nEXPÉRIENCES\nHuit ans en cabinet : tenue des comptes, déclarations de TVA, bilans annuels, paie de 60 salariés.\n\n"
                     "COMPÉTENCES\nSage, Excel, fiscalité marocaine, clôture mensuelle.\n\nLANGUES\nArabe, français.\n\n" + MENTION + "\n", encoding="utf-8")
    pdf("cv/cv_fictif_technicien_scan.png", "Profil fictif D", "Technicien de maintenance · Fès", [
        ("EXPÉRIENCES", "Six ans de dépannage d'ascenseurs et de monte-charges. Lecture de schémas électriques, astreinte de nuit."),
        ("COMPÉTENCES", "Électromécanique, habilitation électrique, soudure, automates Siemens."),
        ("LANGUES", "Arabe, français.")], image=True)
    print(f"{crees} fichier(s) créé(s) dans {C}")


if __name__ == "__main__":
    main()
