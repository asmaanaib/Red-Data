"""Interface : retrouver le bon fichier, et voir ce qui cloche dans les documents."""
import html
import re
from datetime import date
from pathlib import Path

import streamlit as st

from src import vision
from src.anomalies import ERREUR, VERIFIER, analyser, est_fiche
from src.chemins import CORPUS
from src.extraction import FORMATS, apercu
from src.indexation import Index
from src.recherche import Moteur, codes, compact, mots, relecteur

NOM = "Repère"
EXEMPLES = ["Err42 étage 3", "candidat qui connaît le RAG et FastAPI",
            "photo d'un jean bleu clair et foncé", "la teinture déteint quand le tissu est mouillé"]
STYLE = """<style>
[data-testid="stMainBlockContainer"]{padding-top:2.2rem;padding-bottom:3rem;max-width:1400px}
[data-testid="stSidebarHeader"]{height:1.5rem;padding:0}
.marque{border-bottom:3px solid #17181C;padding-bottom:.7rem;margin-bottom:.4rem;display:flex;align-items:baseline;
  justify-content:space-between;gap:1rem;flex-wrap:wrap}
.marque b{font-family:Kanit,sans-serif;font-weight:600;font-size:2.1rem;line-height:1}
.marque span{font-family:"DM Mono",monospace;font-size:.82rem;color:#55575F}
.rep{display:inline-flex;align-items:center;justify-content:center;flex:none;min-width:1.55rem;height:1.55rem;border-radius:50%;
  background:#C9303A;color:#fff;font-weight:600;font-size:.86rem}
.tete{display:flex;gap:.65rem;align-items:flex-start}
.tete .nom{font-weight:600;font-size:1.03rem;line-height:1.45;overflow-wrap:anywhere;flex:1}
.etat{font-size:.82rem;font-weight:500;white-space:nowrap;padding:.12rem .5rem;border-radius:3px;line-height:1.4}
.vert{background:#E1F2E8;color:#14603A}.ambre{background:#FBEBCB;color:#734A00}
.rouge{background:#FBE3E4;color:#9A1D27}.gris{background:#E9E9EF;color:#45474F}
.meta{color:#55575F;font-weight:400;font-size:.88rem;line-height:1.5;margin-top:.15rem}
.passage{background:#F7F7FA;padding:.55rem .75rem;margin:.55rem 0 .35rem;line-height:1.55;overflow-wrap:anywhere;font-size:.95rem;
  border-radius:3px;max-height:15rem;overflow-y:auto}
.passage mark{background:#FFE28A;color:inherit;padding:0 .1em;border-radius:2px}
.texte{line-height:1.55;margin:.4rem 0 .2rem}
[class*="st-key-choisi_"]{outline:2px solid #C9303A;outline-offset:-1px;border-radius:4px}
[data-testid="stFileUploaderDropzone"] button{font-size:0}
[data-testid="stFileUploaderDropzone"] button *{font-size:0}
[data-testid="stFileUploaderDropzone"] button :is(svg,[data-testid="stIconMaterial"]){display:none}
[data-testid="stFileUploaderDropzone"] button::after{content:"Choisir des fichiers";font-size:.95rem}
[data-testid="stFileUploaderDropzoneInstructions"]{display:none}
@media(min-width:900px){[data-testid="stColumn"]:has(>div .st-key-panneau){position:sticky;top:1rem;align-self:flex-start;
  max-height:calc(100vh - 2rem);overflow-y:auto}}
@media(max-width:899px){[data-testid="stMainBlockContainer"]{padding-top:4.2rem}}
</style>"""

st.set_page_config(page_title=NOM, page_icon="🔴", layout="wide")
st.markdown(STYLE, unsafe_allow_html=True)


# ---------------------------------------------------------------- données

@st.cache_resource(show_spinner="Ouverture de l'index…")
def ouvrir_index():
    return Index()


@st.cache_resource(show_spinner="Chargement des modèles (plus long au premier lancement)…")
def charger_moteur():
    relecteur()
    return Moteur(ouvrir_index())


@st.cache_data(show_spinner="Contrôle des documents…")
def trouver_anomalies(empreintes, jour):
    """empreintes et jour ne servent qu'à invalider le cache."""
    return analyser(ouvrir_index().documents(), CORPUS, jour)


@st.cache_data(show_spinner=False, max_entries=60)
def image_page(chemin, modifie, page, bboxes, repere, entiere):
    return apercu(chemin, page, bboxes, repere, entiere)


def synchroniser():
    change = ouvrir_index().synchroniser(
        lambda i, n, nom: barre.progress(i / n, f"Lecture de {nom} ({i + 1} sur {n})"))
    barre.empty()
    st.session_state.synchro = True
    if change:
        charger_moteur.clear()


def deposer(depots, dossier):
    """Enregistre les fichiers dans corpus/<dossier>, sans jamais écraser un fichier existant."""
    messages = []
    destination = CORPUS / dossier
    destination.mkdir(parents=True, exist_ok=True)
    for d in depots:
        nom = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(d.name.replace("\\", "/")).name).lstrip(".")
        if Path(nom).suffix.lower() not in FORMATS:
            messages.append((d.name, "format non pris en charge"))
            continue
        chemin, n = destination / nom, 2
        while chemin.exists() and chemin.read_bytes() != d.getvalue():
            chemin = destination / f"{Path(nom).stem} ({n}){Path(nom).suffix}"
            n += 1
        if chemin.exists():
            messages.append((d.name, "déjà présent"))
            continue
        chemin.write_bytes(d.getvalue())
        messages.append((d.name, chemin.relative_to(CORPUS).as_posix()))
    return messages


# ---------------------------------------------------------------- affichage

def bloc(contenu):
    st.markdown(contenu, unsafe_allow_html=True)


def pluriel(n, mot):
    return f"{n} {mot}{'s' if n > 1 else ''}"


def surligner(texte, question=""):
    """Met en évidence les mots et codes de la question. Le texte est échappé avant affichage."""
    cherches, cs = set(mots(question)), codes(question)

    def marque(mot):
        if set(mots(mot)) & cherches or any(compact(mot) in c for c in cs if len(mot) > 1):
            return f"<mark>{html.escape(mot)}</mark>"
        return html.escape(mot)
    morceaux = re.split(r"([\w]+(?:-[\w]+)*)", texte)
    return "".join(marque(m) if i % 2 else html.escape(m) for i, m in enumerate(morceaux)).replace("\n", "<br>")


def tete(repere, titre, etat, couleur):
    bloc(f"<div class='tete'><span class='rep'>{repere}</span><span class='nom'>{html.escape(titre)}</span>"
         f"<span class='etat {couleur}'>{html.escape(etat)}</span></div>")


def montrer(cle, preuve, repere, question=""):
    """Panneau de droite : le document source, avec le passage surligné."""
    chemin = CORPUS / preuve["nom"]
    if not chemin.exists():
        st.warning("Ce fichier n'est plus dans le dossier. Rechargez la page.")
        return
    visuel = chemin.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg")
    a, b = st.columns([3, 2], vertical_alignment="center")
    with a:
        bloc(f"<div class='tete'><span class='rep'>{repere}</span><span class='nom'>{html.escape(chemin.name)}"
             + (f"<div class='meta'>page {preuve['page']}</div>" if visuel else "") + "</span></div>")
    b.download_button("Télécharger", chemin.read_bytes(), chemin.name, key=f"tel_{cle}", width="stretch")
    if not visuel:
        bloc(f"<div class='passage'>{surligner(preuve['texte'], question)}</div>")
        st.caption("Ce format n'a pas d'aperçu de page : voici le texte extrait.")
        return
    entiere = st.toggle("Page entière", key=f"entiere_{cle}") if preuve["bboxes"] else True
    st.image(image_page(str(chemin), chemin.stat().st_mtime, preuve["page"],
                        tuple(map(tuple, preuve["bboxes"])), repere, entiere), width="stretch")


def choisir(cle, i):
    st.session_state[cle] = i


def carte(cle, i, contenu):
    """Carte sélectionnable ; contenu() dessine l'intérieur."""
    actif = st.session_state.get(cle, 0) == i
    with st.container(border=True, key=f"{'choisi' if actif else 'carte'}_{cle}_{i}"):
        contenu()
        st.button("Affiché" if actif else "Voir dans le document", key=f"voir_{cle}_{i}",
                  disabled=actif, on_click=choisir, args=(cle, i))


def vue_recherche():
    question = st.text_input("Que cherchez-vous ?", key="question",
                             placeholder="Une question, un code, une référence…")
    if not question.strip():
        st.write("Quelques exemples :")
        with st.container(horizontal=True):
            for e in EXEMPLES:
                st.button(e, on_click=lambda e=e: st.session_state.update(question=e))
        return
    moteur = charger_moteur()
    demande = (question, tuple(dossiers), tuple(types), tuple(f["empreinte"] for f in fichiers))
    if st.session_state.get("demande") != demande:  # un simple clic sur une carte ne relance pas la recherche
        with st.spinner("Recherche…"):
            st.session_state.reponse = moteur.chercher(question, dossiers, types)
        st.session_state.demande = demande
        st.session_state.resultat = 0
    rep = st.session_state.reponse
    if rep["codes_absents"]:
        st.warning("Absent des fichiers trouvés : " + ", ".join(rep["codes_absents"]))
    if not rep["resultats"]:
        st.info("Aucun fichier pertinent. Essayez un autre terme ou retirez les filtres.")
        return
    gauche, droite = st.columns([5, 6], gap="medium")
    with gauche:
        st.write(f"**{pluriel(len(rep['resultats']), 'fichier')}** à consulter sur {len(prets)}")
        for i, r in enumerate(rep["resultats"]):
            def contenu(r=r, i=i):
                p = r["passages"][0]
                tete(i + 1, Path(r["nom"]).name, r["niveau"], "vert" if r["niveau"] == "Pertinent" else "ambre")
                origine = "description générée par IA, à vérifier" if p["section"] == vision.SECTION else \
                    "texte lu par OCR" if r["methode"] == "OCR" else ""
                bloc(f"<div class='meta'>{html.escape(' · '.join(x for x in (r['dossier'], 'page ' + str(p['page']), p['section'], origine) if x))}</div>"
                     f"<div class='passage'>{surligner(p['texte'], question)}</div>")
                raisons = [f"code exact {c.upper()}" for c in r["codes"]]
                raisons.append("mots en commun : " + ", ".join(r["communs"]) if r["communs"]
                               else "sens proche, sans mot en commun")
                bloc(f"<div class='meta'>Trouvé grâce à : {html.escape(' ; '.join(raisons))}</div>")
            carte("resultat", i, contenu)
    with droite, st.container(key="panneau"):
        i = min(st.session_state.get("resultat", 0), len(rep["resultats"]) - 1)
        r = rep["resultats"][i]
        montrer(f"r{i}", {**r["passages"][0], "nom": r["nom"]}, str(i + 1), question)


def vue_anomalies():
    if not anomalies:
        st.info("Aucune anomalie trouvée dans ces documents.")
        return
    st.write("Des règles vérifiables comparent les documents entre eux et avec leurs fiches. "
             "Chaque signalement montre sa preuve ; la décision reste humaine.")
    gauche, droite = st.columns([5, 6], gap="medium")
    with gauche:
        for i, a in enumerate(anomalies):
            def contenu(a=a, i=i):
                tete(i + 1, a["titre"], a["gravite"], {ERREUR: "rouge", VERIFIER: "ambre"}.get(a["gravite"], "gris"))
                bloc(f"<div class='texte'>{html.escape(a['explication'])}</div>"
                     f"<div class='meta'>{html.escape(' · '.join(p['nom'] for p in a['preuves']))}</div>")
            carte("anomalie", i, contenu)
    with droite, st.container(key="panneau"):
        i = min(st.session_state.get("anomalie", 0), len(anomalies) - 1)
        for j, p in enumerate(anomalies[i]["preuves"]):
            montrer(f"a{i}_{j}", p, str(i + 1))
            if j + 1 < len(anomalies[i]["preuves"]):
                st.divider()


def vue_fichiers():
    if any(f["sans_vision"] for f in fichiers):
        st.warning("Croquis et photos non décrits : lancez Ollama avec le modèle "
                   f"{vision.MODELE_VISION}, puis rechargez la page.")
    st.write("Ce que le système a lu dans chaque fichier. Un texte mal lu ne peut pas être retrouvé.")
    pct = lambda v: "-" if v is None else str(round(v * 100))
    st.dataframe([{"Fichier": f["nom"], "Lecture": f["methode"] or "-",
                   "Confiance OCR moyenne (%)": pct(f["conf_moy"]), "Confiance OCR minimale (%)": pct(f["conf_min"]),
                   "État": f["erreur"] or ("sert aux contrôles" if est_fiche(f["nom"]) else "prêt")}
                  for f in fichiers], hide_index=True, width="stretch")
    lisibles = [f for f in fichiers if not f["erreur"]]
    if lisibles:
        choix = st.selectbox("Voir le texte extrait de", [f["nom"] for f in lisibles])
        st.text(next(f["texte"] for f in lisibles if f["nom"] == choix))


# ---------------------------------------------------------------- page

barre = st.empty()
if "synchro" not in st.session_state:
    synchroniser()

with st.sidebar:
    with st.form("depot", clear_on_submit=True):
        depots = st.file_uploader("Ajouter des fichiers", accept_multiple_files=True,
                                  help="PDF, Word, Excel, CSV, texte, JSON, PNG, JPG, 50 Mo au plus. "
                                       "Les fichiers restent sur cet ordinateur.")
        existants = sorted({p.name for p in CORPUS.iterdir() if p.is_dir()} | {"depots"})
        dossier = st.selectbox("Ranger dans", existants, index=existants.index("depots"))
        if st.form_submit_button("Ajouter et indexer", width="stretch", type="primary"):
            st.session_state.messages = deposer(depots, dossier) if depots else []
            synchroniser()
    fichiers = ouvrir_index().fichiers()
    etats = {f["nom"]: f["erreur"] for f in fichiers}
    for nom, suite in st.session_state.pop("messages", []):
        if suite in etats and not etats[suite]:
            st.success(f"{nom} : prêt")
        else:
            st.warning(f"{nom} : {etats.get(suite) or suite}")
    prets = [f for f in fichiers if not f["erreur"] and not est_fiche(f["nom"])]
    dossiers = st.multiselect("Limiter au dossier", sorted({f["dossier"] for f in prets}), placeholder="Tous")
    types = st.multiselect("Limiter au type", sorted({f["type"] for f in prets}), placeholder="Tous")

try:
    anomalies = trouver_anomalies(tuple((f["nom"], f["empreinte"]) for f in fichiers), date.today())
except Exception:  # un contrôle en échec ne doit jamais empêcher de chercher
    anomalies = []
    st.warning("Les contrôles de cohérence ont échoué. La recherche reste disponible.")

bloc(f"<div class='marque'><b>{NOM}</b><span>{pluriel(len(prets), 'fichier')} · traitement local</span></div>")
VUES = {"recherche": "Recherche", "anomalies": f"Anomalies ({len(anomalies)})", "fichiers": "Fichiers"}
vue = st.segmented_control("Vue", list(VUES), format_func=VUES.get, default="recherche", key="vue",
                           label_visibility="collapsed") or "recherche"
if vue == "fichiers":
    vue_fichiers()
elif not prets:
    st.info("Ajoutez un premier fichier dans la colonne de gauche pour commencer.")
elif vue == "anomalies":
    vue_anomalies()
else:
    vue_recherche()
