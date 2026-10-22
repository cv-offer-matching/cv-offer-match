import json, re, unicodedata
import pandas as pd
from bs4 import BeautifulSoup
from nltk.stem.snowball import SnowballStemmer

stemmer_fr = SnowballStemmer("french")
STOP_NAIFS = {"je","le","la","les","de","du","des","un","une","ce","cette","ces","est","sont","et","avec","ma","mon","ne","n","pas","plus","jamais","personne"}
NEGATIONS = {"ne","n","pas","plus","jamais","personne","aucun","aucune","ni","non","sans"}
STOP_ADAPTES = STOP_NAIFS - NEGATIONS

def harmoniser_espaces(texte):
    return " ".join(texte.split())

def normaliser(texte, minuscules=True):
    texte = unicodedata.normalize("NFC", texte)
    texte = texte.replace("’", "'").replace("`", "'")
    texte = " ".join(texte.split())
    if minuscules:
        texte = texte.lower()
    return texte

def extraire_texte_html(texte):
    return BeautifulSoup(texte, "html.parser").get_text(" ", strip=True)

REGEX_URL = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)
def lister_urls(texte):
    return [m.group().rstrip(".,;!?)") for m in REGEX_URL.finditer(texte)]
def remplacer_urls(texte):
    def remplacement(match):
        brut = match.group()
        url = brut.rstrip(".,;!?)")
        fin = brut[len(url):]
        return " __url__ " + fin
    return REGEX_URL.sub(remplacement, texte)

EMOJIS = {"😡":"__colere__","😍":"__enthousiasme__","😢":"__tristesse__","🙃":"__emoji_ambigu__"}
def marquer_indices(texte):
    for emoji, marqueur in EMOJIS.items():
        texte = texte.replace(emoji, f" {marqueur} ")
    texte = re.sub(r"!{2,}", " __intensite__ ", texte)
    return " ".join(texte.split())

REGEX_TOKENS = re.compile(r"__[a-z_]+__|\d+(?:[/:]\d+)+|\d+(?:[,.]\d+)?|[^\W\d_]+|[^\w\s]", re.UNICODE)
def tokeniser(texte):
    return REGEX_TOKENS.findall(texte)

def filtrer(tokens, stopwords):
    return [t for t in tokens if t not in stopwords]

def stemmer_tokens(tokens):
    resultat = []
    for t in tokens:
        if t.isalpha() and t not in NEGATIONS:
            resultat.append(stemmer_fr.stem(t))
        else:
            resultat.append(t)
    return resultat

def preparer_message(message, stopwords=None):
    original = message["texte"]
    extrait = extraire_texte_html(original)
    urls = lister_urls(extrait)
    nettoye = remplacer_urls(extrait)
    nettoye = normaliser(nettoye, minuscules=True)
    nettoye = marquer_indices(nettoye)
    tokens = tokeniser(nettoye)
    filtres = tokens.copy() if stopwords is None else filtrer(tokens, stopwords)
    stems = stemmer_tokens(filtres)
    return {"id": message["id"], "original": original, "urls": urls,
            "nettoye": nettoye, "tokens": tokens, "filtres": filtres, "stems": stems}

df = pd.read_parquet("/tmp/resumes.parquet")
messages = []
for i, row in df.head(5).iterrows():
    messages.append({"id": row["resume_id"], "texte": f"<p>{row['summary']} Skills: {', '.join(row['skills'])}.</p>"})

traces = [preparer_message(m, STOP_ADAPTES) for m in messages]
for t in traces:
    print(t["id"], "|", t["nettoye"])
    print("Stems :", t["stems"])
    print()

with open(f"{BASE}/messages_prepares_cv.json" if False else "messages_prepares_cv.json", "w", encoding="utf-8") as f:
    json.dump(traces, f, ensure_ascii=False, indent=2)
print("Exporté : messages_prepares_cv.json")
