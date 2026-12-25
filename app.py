"""Interface : déposer des fichiers, poser une question, voir les fichiers pertinents."""
import html
import re
from pathlib import Path

import streamlit as st

from src import vision
from src.chemins import CORPUS
from src.extraction import FORMATS, apercu
from src.indexation import Index
from src.recherche import Moteur, codes, compact, mots, relecteur

st.set_page_config(page_title="Recherche documentaire", page_icon="🔎", layout="wide")
st.markdown("""<style>
.passage{border-left:3px solid #C9CAD1;padding:.3rem 0 .3rem .8rem;margin:.4rem 0;line-height:1.5;overflow-wrap:anywhere}
.passage mark{background:#FFE28A;color:inherit;padding:0 .1em;border-radius:2px}
.meta{color:#5B5D66;font-size:.875rem}
</style>""", unsafe_allow_html=True)

EXEMPLES = ["Err42 étage 3", "candidat qui connaît le RAG et FastAPI", "la teinture déteint quand le tissu est mouillé"]


@st.cache_resource(show_spinner="Ouverture de l'index…")
def ouvrir_index():
    return Index()


@st.cache_resource(show_spinner="Chargement des modèles (plus long au premier lancement)…")
def charger_moteur(version):
    relecteur()
    return Moteur(ouvrir_index())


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


def surligner(texte, question):
    """Met en évidence les mots et codes de la question. Le texte est échappé avant affichage."""
    cherches, cs = set(mots(question)), codes(question)

    def marque(m):
        mot = m.group()
        if set(mots(mot)) & cherches or any(compact(mot) in c for c in cs if len(mot) > 1):
            return f"<mark>{html.escape(mot)}</mark>"
        return html.escape(mot)
    morceaux = re.split(r"([\w]+(?:-[\w]+)*)", texte)
    return "".join(marque(re.match(r"(?s).+", m)) if i % 2 else html.escape(m)
                   for i, m in enumerate(morceaux)).replace("\n", "<br>")


@st.cache_data(show_spinner=False, max_entries=50)
def image_page(chemin, modifie, page, bboxes):
    return apercu(chemin, page, bboxes)


@st.dialog("Page source", width="large")
def voir_page(r):
    chemin = CORPUS / r["nom"]
    p = r["passages"][0]
    st.markdown(f"**{Path(r['nom']).name}**, page {p['page']}")
    img = image_page(str(chemin), chemin.stat().st_mtime, p["page"], tuple(map(tuple, p["bboxes"])))
    if img:
        st.image(img)
    else:
        st.caption("Aperçu visuel non disponible pour ce format : texte extrait.")
        st.text(next(f["texte"] for f in ouvrir_index().fichiers() if f["nom"] == r["nom"]))


def carte(rang, r, question):
    with st.container(border=True):
        gauche, droite = st.columns([4, 1])
        p = r["passages"][0]
        with gauche:
            st.markdown(f"**{rang}. {html.escape(Path(r['nom']).name)}**", unsafe_allow_html=True)
            details = [r["dossier"], f"page {p['page']}", p["section"]]
            if r["methode"] == "OCR" and p["section"] != vision.SECTION:
                details.append("texte lu par OCR")
            if p["section"] == vision.SECTION:
                details.append("description générée par IA, à vérifier")
            st.markdown(f"<div class='meta'>{html.escape(' · '.join(d for d in details if d))}</div>",
                        unsafe_allow_html=True)
        with droite:
            st.badge(r["niveau"], color="green" if r["niveau"] == "Pertinent" else "orange")
        st.markdown(f"<div class='passage'>{surligner(p['texte'], question)}</div>", unsafe_allow_html=True)
        raisons = [f"code exact {c.upper()}" for c in r["codes"]]
        raisons.append("mots en commun : " + ", ".join(r["communs"]) if r["communs"] else "sens proche, sans mot en commun")
        st.markdown(f"<div class='meta'>Trouvé grâce à : {html.escape(' ; '.join(raisons))}</div>", unsafe_allow_html=True)
        a, b, _ = st.columns([1, 1, 2])
        if a.button("Voir la page", key=f"voir{rang}", width="stretch"):
            voir_page(r)
        b.download_button("Télécharger", (CORPUS / r["nom"]).read_bytes(), Path(r["nom"]).name,
                          key=f"tel{rang}", width="stretch")
        if len(r["passages"]) > 1:
            with st.expander("Autre passage de ce fichier"):
                for q in r["passages"][1:]:
                    st.markdown(f"<div class='meta'>{html.escape(q['section'])} · page {q['page']}</div>"
                                f"<div class='passage'>{surligner(q['texte'], question)}</div>", unsafe_allow_html=True)


barre = st.empty()
if "synchro" not in st.session_state:
    synchroniser()

with st.sidebar:
    st.header("Mes fichiers")
    with st.form("depot", clear_on_submit=True):
        depots = st.file_uploader("Ajouter des fichiers", accept_multiple_files=True,
                                  help="PDF, Word, Excel, CSV, texte, JSON, PNG, JPG. Les fichiers restent sur cet ordinateur.")
        existants = sorted({p.name for p in CORPUS.iterdir() if p.is_dir()} | {"depots"})
        dossier = st.selectbox("Ranger dans", existants, index=existants.index("depots"))
        if st.form_submit_button("Ajouter et indexer", width="stretch"):
            st.session_state.messages = deposer(depots, dossier) if depots else []
            synchroniser()
    fichiers = ouvrir_index().fichiers()
    etats = {f["nom"]: f["erreur"] for f in fichiers}
    for nom, suite in st.session_state.pop("messages", []):
        if suite in etats and not etats[suite]:
            st.success(f"{nom} : prêt")
        else:
            st.warning(f"{nom} : {etats.get(suite) or suite}")
    prets = [f for f in fichiers if not f["erreur"]]
    st.subheader("Filtres")
    dossiers = st.multiselect("Dossier", sorted({f["dossier"] for f in prets}), placeholder="Tous")
    types = st.multiselect("Type", sorted({f["type"] for f in prets}), placeholder="Tous")
    st.caption(f"{len(prets)} fichiers prêts, {len(fichiers) - len(prets)} non indexés")

st.title("Recherche documentaire")
recherche, controle = st.tabs(["Recherche", "Contrôle des fichiers"])

with recherche:
    if not prets:
        st.info("Ajoutez un premier fichier dans la colonne de gauche pour commencer.")
    else:
        question = st.text_input("Que cherchez-vous ?", key="question",
                                 placeholder="Une question, un code, une référence…")
        if not question.strip():
            st.write("Par exemple :")
            for e in EXEMPLES:
                st.button(e, on_click=lambda e=e: st.session_state.update(question=e))
        else:
            moteur = charger_moteur(0)
            with st.spinner("Recherche…"):
                rep = moteur.chercher(question, dossiers, types)
            if rep["codes_absents"]:
                st.warning("Absent des fichiers trouvés : " + ", ".join(rep["codes_absents"]))
            n = len(rep["resultats"])
            if not n:
                st.info("Aucun fichier pertinent. Essayez un autre terme ou retirez les filtres.")
            else:
                st.write(f"{n} fichier{'s' if n > 1 else ''} à consulter sur {len(prets)}")
            for i, r in enumerate(rep["resultats"], 1):
                carte(i, r, question)

with controle:
    if any(f["sans_vision"] for f in fichiers):
        st.warning("Croquis et photos non décrits : lancez Ollama avec le modèle "
                   f"{vision.MODELE_VISION}, puis rechargez la page.")
    st.write("Ce que le système a lu dans chaque fichier. Un texte mal lu ne peut pas être retrouvé.")
    pct = lambda v: "-" if v is None else str(round(v * 100))
    st.dataframe([{"Fichier": f["nom"], "Lecture": f["methode"] or "-",
                   "Confiance OCR moyenne (%)": pct(f["conf_moy"]), "Confiance OCR minimale (%)": pct(f["conf_min"]),
                   "État": f["erreur"] or "prêt"} for f in fichiers], hide_index=True, width="stretch")
    if prets:
        choix = st.selectbox("Voir le texte extrait de", [f["nom"] for f in prets])
        st.text(next(f["texte"] for f in prets if f["nom"] == choix))
