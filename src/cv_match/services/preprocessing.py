"""Configurable text preprocessing for English and French documents.

The pipeline deliberately returns every intermediate representation so the
result can be inspected and explained in the UI and in tests.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

from bs4 import BeautifulSoup
from nltk.stem.snowball import SnowballStemmer

URL_RE = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)

# A tokenizer that keeps technology names such as C++, C#, .NET, Node.js and
# scikit-learn in one piece. Punctuation is still emitted as its own token.
TOKEN_RE = re.compile(
    r"__[a-z_]+__"
    r"|\d+(?:[./:]\d+)+"
    r"|\d+(?:[.,]\d+)?"
    r"|\.net\b"
    r"|[a-z][a-z0-9]*(?:[+#]{1,2}|(?:[.-][a-z0-9]+)*)"
    r"|[^\w\s]",
    re.IGNORECASE,
)

EMOJI_MARKERS = {
    "😡": "__anger__",
    "😍": "__enthusiasm__",
    "😢": "__sadness__",
    "🙃": "__ambiguous__",
    "🔥": "__hot__",
}

NEGATIONS = {
    "en": {"no", "not", "never", "none", "nobody", "nothing", "neither", "nor", "without"},
    "fr": {"ne", "n", "pas", "plus", "jamais", "personne", "aucun", "aucune", "ni", "non", "sans"},
}

STOPWORDS = {
    "en": {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "for",
        "from",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "ours",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "too",
        "us",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
    },
    "fr": {
        "je",
        "le",
        "la",
        "les",
        "de",
        "du",
        "des",
        "un",
        "une",
        "ce",
        "cette",
        "ces",
        "est",
        "sont",
        "et",
        "avec",
        "ma",
        "mon",
        "mes",
        "au",
        "aux",
        "en",
        "dans",
        "pour",
        "par",
        "sur",
        "que",
        "qui",
        "quoi",
        "dont",
        "où",
    },
}

STEM_SAFE_RE = re.compile(r"^[a-z]+$")


@dataclass(slots=True)
class PreprocessResult:
    original: str
    cleaned: str
    tokens: list[str] = field(default_factory=list)
    filtered: list[str] = field(default_factory=list)
    stems: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class Preprocessor:
    """Pure, reusable text preprocessing service."""

    def __init__(self, default_language: str = "en") -> None:
        self.default_language = default_language
        self._stemmers = {
            "en": SnowballStemmer("english"),
            "fr": SnowballStemmer("french"),
        }

    def extract_html(self, text: str) -> str:
        return BeautifulSoup(text, "html.parser").get_text(" ", strip=True)

    def find_urls(self, text: str) -> list[str]:
        return [match.group().rstrip(".,;!?)") for match in URL_RE.finditer(text)]

    def replace_urls(self, text: str) -> str:
        def repl(match: re.Match[str]) -> str:
            raw = match.group()
            url = raw.rstrip(".,;!?)")
            trailing = raw[len(url) :]
            return f" __url__ {trailing}"

        return URL_RE.sub(repl, text)

    def normalize(self, text: str, lowercase: bool = True) -> str:
        text = unicodedata.normalize("NFC", text)
        text = text.replace("’", "'").replace("`", "'")
        text = " ".join(text.split())
        return text.lower() if lowercase else text

    def mark_signals(self, text: str) -> str:
        for emoji, marker in EMOJI_MARKERS.items():
            text = text.replace(emoji, f" {marker} ")
        text = re.sub(r"!{2,}", " __intensity__ ", text)
        return " ".join(text.split())

    def tokenize(self, text: str) -> list[str]:
        return TOKEN_RE.findall(text)

    def filter_tokens(self, tokens: list[str], language: str) -> list[str]:
        stopwords = STOPWORDS.get(language, STOPWORDS["en"])
        negations = NEGATIONS.get(language, NEGATIONS["en"])
        kept: list[str] = []
        for token in tokens:
            lowered = token.lower()
            if lowered in stopwords and lowered not in negations:
                continue
            kept.append(token)
        return kept

    def stem_tokens(self, tokens: list[str], language: str) -> list[str]:
        stemmer = self._stemmers.get(language, self._stemmers["en"])
        negations = NEGATIONS.get(language, NEGATIONS["en"])
        result: list[str] = []
        for token in tokens:
            lowered = token.lower()
            if STEM_SAFE_RE.match(lowered) and lowered not in negations:
                result.append(stemmer.stem(lowered))
            else:
                result.append(token)
        return result

    def process(
        self,
        text: str,
        language: str | None = None,
        *,
        lowercase: bool = True,
        remove_stopwords: bool = True,
        stem: bool = True,
        remove_html: bool = True,
        replace_urls: bool = True,
    ) -> PreprocessResult:
        language = (language or self.default_language).lower()
        if language not in self._stemmers:
            language = "en"

        warnings: list[str] = []
        original = text
        working = text

        if remove_html:
            working = self.extract_html(working)
        urls = self.find_urls(working)
        if replace_urls and urls:
            working = self.replace_urls(working)

        working = self.normalize(working, lowercase=lowercase)
        working = self.mark_signals(working)
        tokens = self.tokenize(working)
        filtered = self.filter_tokens(tokens, language) if remove_stopwords else list(tokens)
        stems = self.stem_tokens(filtered, language) if stem else list(filtered)

        if not working.strip():
            warnings.append("Text is empty after preprocessing.")
        if re.search(r"[<>]{1,}", original) and not remove_html:
            warnings.append("HTML tags were preserved because remove_html=false.")

        return PreprocessResult(
            original=original,
            cleaned=working,
            tokens=tokens,
            filtered=filtered,
            stems=stems,
            urls=urls,
            warnings=warnings,
        )

    def clean_for_matching(self, text: str, language: str | None = None) -> str:
        """Return normalized text suitable for TF-IDF and storage."""
        result = self.process(
            text,
            language=language,
            lowercase=True,
            remove_stopwords=False,
            stem=False,
            remove_html=True,
            replace_urls=True,
        )
        return result.cleaned
