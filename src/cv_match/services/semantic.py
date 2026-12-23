"""Semantic similarity with sentence-transformers, plus an offline fallback.

The fallback is a pure-Python hashing vectorizer. It is deterministic, needs no
network, and keeps the application usable on an offline machine. It is not a
neural model and is reported as ``fallback`` by the health/methods endpoints.
"""

from __future__ import annotations

import importlib.util
import math
import re
import threading
import zlib
from collections import Counter

TOKEN_RE = re.compile(r"\.net\b|[a-zA-Z0-9][a-zA-Z0-9+#./-]*", re.IGNORECASE)


class SemanticMatcher:
    name = "embedding"

    def __init__(self, model_name: str, enabled: bool = True) -> None:
        self.model_name = model_name
        self.enabled = enabled
        self._model = None
        self._load_attempted = False
        self._load_error: str | None = None
        self._package_available = importlib.util.find_spec("sentence_transformers") is not None
        self._lock = threading.Lock()
        self._n_features = 2**12
        self._vector_cache: dict[str, object] = {}
        self._cache_limit = 8192

    @property
    def status(self) -> str:
        if not self.enabled or not self._package_available:
            return "fallback"
        if self._model is not None:
            return "ready"
        if self._load_error:
            return "fallback"
        return "lazy"

    @property
    def version(self) -> str:
        if self._model is not None:
            return self.model_name
        return "pure-python-hashing-fallback"

    def _ensure_model(self) -> None:
        if not self.enabled or not self._package_available or self._load_attempted:
            return
        with self._lock:
            if self._load_attempted:
                return
            self._load_attempted = True
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
            except Exception as exc:  # optional dependency or offline model cache
                self._load_error = str(exc)
                self._model = None

    def _fallback_features(self, text: str) -> list[str]:
        tokens = [token.lower() for token in TOKEN_RE.findall(text)]
        features = list(tokens)
        features.extend(f"{left} {right}" for left, right in zip(tokens, tokens[1:], strict=False))
        return features

    def _fallback_vector(self, text: str) -> dict[int, float]:
        cached = self._vector_cache.get(f"hash::{text}")
        if isinstance(cached, dict):
            return cached
        counts = Counter(self._fallback_features(text))
        vector: dict[int, float] = {}
        for feature, count in counts.items():
            index = zlib.crc32(feature.encode("utf-8")) % self._n_features
            vector[index] = vector.get(index, 0.0) + float(count)
        norm = math.sqrt(sum(value * value for value in vector.values()))
        if norm == 0:
            vector = {}
        else:
            vector = {index: value / norm for index, value in vector.items()}
        if len(self._vector_cache) >= self._cache_limit:
            self._vector_cache.clear()
        self._vector_cache[f"hash::{text}"] = vector
        return vector

    def _fallback_score(self, query: str, documents: list[str]) -> list[float]:
        query_vector = self._fallback_vector(query)
        scores: list[float] = []
        for document in documents:
            document_vector = self._fallback_vector(document)
            if len(query_vector) > len(document_vector):
                dot = sum(
                    value * document_vector.get(index, 0.0) for index, value in query_vector.items()
                )
            else:
                dot = sum(
                    value * query_vector.get(index, 0.0) for index, value in document_vector.items()
                )
            scores.append(round(max(0.0, min(1.0, dot)), 6))
        return scores

    def score(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        if not query.strip():
            return [0.0] * len(documents)

        self._ensure_model()
        if self._model is None:
            return self._fallback_score(query, documents)

        import numpy as np  # provided by sentence-transformers

        document_vectors: list[object] = []
        missing_documents: list[str] = []
        missing_positions: list[int] = []
        for index, document in enumerate(documents):
            cached = self._vector_cache.get(f"model::{document}")
            if cached is None:
                missing_documents.append(document)
                missing_positions.append(index)
                document_vectors.append(None)
            else:
                document_vectors.append(cached)

        if missing_documents:
            if len(self._vector_cache) + len(missing_documents) >= self._cache_limit:
                self._vector_cache.clear()
            encoded_documents = self._model.encode(
                missing_documents,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            encoded_documents = np.asarray(encoded_documents, dtype=float)
            for position, document, vector in zip(
                missing_positions, missing_documents, encoded_documents, strict=True
            ):
                vector = np.asarray(vector, dtype=float)
                self._vector_cache[f"model::{document}"] = vector
                document_vectors[position] = vector

        query_vector = self._vector_cache.get(f"model::{query}")
        if query_vector is None:
            encoded_query = self._model.encode(
                [query],
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            query_vector = np.asarray(encoded_query[0], dtype=float)
            self._vector_cache[f"model::{query}"] = query_vector

        matrix = np.vstack(document_vectors)
        scores = matrix @ query_vector
        return [round(float(max(0.0, min(1.0, value))), 6) for value in scores]
