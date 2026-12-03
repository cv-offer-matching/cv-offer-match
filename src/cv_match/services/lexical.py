"""TF-IDF lexical baseline implemented without scikit-learn.

Keeping this service dependency-free means the project can run on an offline
machine that only has the Python standard library and the FastAPI stack.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

TOKEN_RE = re.compile(r"\.net\b|[a-zA-Z0-9][a-zA-Z0-9+#./-]*", re.IGNORECASE)


@dataclass(slots=True)
class LexicalResult:
    scores: list[float] = field(default_factory=list)
    top_terms: list[list[str]] = field(default_factory=list)
    query_terms: list[str] = field(default_factory=list)


class LexicalMatcher:
    """TF-IDF + cosine similarity over unigrams and bigrams."""

    name = "tfidf"
    version = "pure-python-tfidf-v1"

    def __init__(self, ngram_range: tuple[int, int] = (1, 2)) -> None:
        self.ngram_range = ngram_range

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return [token.lower() for token in TOKEN_RE.findall(text)]

    def _features(self, text: str) -> list[str]:
        tokens = self._tokenize(text)
        features = list(tokens)
        if self.ngram_range[1] >= 2:
            features.extend(
                f"{left} {right}" for left, right in zip(tokens, tokens[1:], strict=False)
            )
        return features

    def _fit(self, documents: list[str]) -> tuple[list[dict[str, float]], dict[str, float]]:
        feature_lists = [self._features(document) for document in documents]
        document_frequency: Counter[str] = Counter()
        for features in feature_lists:
            document_frequency.update(set(features))

        document_count = len(feature_lists)
        idf = {
            term: math.log((1 + document_count) / (1 + frequency)) + 1.0
            for term, frequency in document_frequency.items()
        }

        vectors: list[dict[str, float]] = []
        for features in feature_lists:
            counts = Counter(features)
            vector = {term: (1.0 + math.log(count)) * idf[term] for term, count in counts.items()}
            vectors.append(self._normalize(vector))
        return vectors, idf

    @staticmethod
    def _normalize(vector: dict[str, float]) -> dict[str, float]:
        norm = math.sqrt(sum(value * value for value in vector.values()))
        if norm == 0:
            return {}
        return {term: value / norm for term, value in vector.items()}

    @staticmethod
    def _dot(left: dict[str, float], right: dict[str, float]) -> float:
        if len(left) > len(right):
            left, right = right, left
        return sum(value * right.get(term, 0.0) for term, value in left.items())

    def score(self, query: str, documents: list[str]) -> LexicalResult:
        if not documents:
            return LexicalResult()
        if not query.strip():
            return LexicalResult(scores=[0.0] * len(documents), top_terms=[[] for _ in documents])

        vectors, _ = self._fit([*documents, query])
        doc_vectors = vectors[:-1]
        query_vector = vectors[-1]

        scores = [round(self._dot(vector, query_vector), 6) for vector in doc_vectors]
        query_terms = [
            term
            for term, _ in sorted(query_vector.items(), key=lambda item: (-item[1], item[0]))[:8]
        ]

        top_terms: list[list[str]] = []
        for vector in doc_vectors:
            shared = [
                (term, value * query_vector[term])
                for term, value in vector.items()
                if term in query_vector
            ]
            shared.sort(key=lambda item: (-item[1], item[0]))
            top_terms.append([term for term, _ in shared[:6]])

        return LexicalResult(scores=scores, top_terms=top_terms, query_terms=query_terms)
