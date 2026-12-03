"""Skill taxonomy loading, extraction, canonicalization, and gap analysis."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(slots=True)
class SkillHit:
    raw: str
    canonical: str
    match: str
    confidence: float

    def to_dict(self) -> dict:
        return {
            "raw": self.raw,
            "canonical": self.canonical,
            "match": self.match,
            "confidence": round(self.confidence, 4),
        }


class SkillExtractor:
    def __init__(self, taxonomy_path: Path | None = None, fuzzy_threshold: float = 0.88) -> None:
        path = taxonomy_path or DATA_DIR / "skills.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.version: str = payload.get("version", "unknown")
        self.fuzzy_threshold = fuzzy_threshold
        self._canonical: list[str] = []
        self._alias_to_canonical: dict[str, str] = {}
        self._pattern: re.Pattern[str] | None = None
        self._build(payload.get("skills", []))

    def _build(self, skills: list[dict]) -> None:
        aliases: list[tuple[str, str]] = []
        for entry in skills:
            canonical = entry["canonical"].strip()
            self._canonical.append(canonical)
            self._alias_to_canonical[canonical.lower()] = canonical
            for alias in {canonical, *entry.get("aliases", [])}:
                alias = alias.strip()
                if not alias:
                    continue
                self._alias_to_canonical[alias.lower()] = canonical
                aliases.append((alias.lower(), canonical))

        # Longest first so "power bi" wins over "bi" and "machine learning"
        # wins over "learning".
        aliases.sort(key=lambda item: len(item[0]), reverse=True)
        alternatives = "|".join(re.escape(alias) for alias, _ in aliases)
        self._pattern = re.compile(
            rf"(?<![a-z0-9])(?:{alternatives})(?![a-z0-9])",
            re.IGNORECASE,
        )

    @property
    def canonical_skills(self) -> list[str]:
        return list(self._canonical)

    @property
    def aliases(self) -> dict[str, str]:
        return dict(self._alias_to_canonical)

    def canonicalize(self, value: str) -> str:
        cleaned = value.strip()
        return self._alias_to_canonical.get(cleaned.lower(), cleaned)

    def canonicalize_list(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for value in values:
            canonical = self.canonicalize(value)
            if canonical and canonical.lower() not in seen:
                seen.add(canonical.lower())
                result.append(canonical)
        return result

    def extract(self, text: str, fuzzy: bool = True) -> list[SkillHit]:
        if not text or not text.strip() or self._pattern is None:
            return []

        hits: dict[str, SkillHit] = {}
        for match in self._pattern.finditer(text):
            raw = match.group(0)
            canonical = self._alias_to_canonical[raw.lower()]
            confidence = 1.0 if raw.lower() == canonical.lower() else 0.98
            existing = hits.get(canonical)
            if existing is None or confidence > existing.confidence:
                hits[canonical] = SkillHit(raw, canonical, "alias", confidence)

        if fuzzy:
            self._add_fuzzy(text, hits)

        return sorted(hits.values(), key=lambda hit: hit.canonical.lower())

    def _add_fuzzy(self, text: str, hits: dict[str, SkillHit]) -> None:
        words = re.findall(r"[a-zA-Z][a-zA-Z0-9.+#-]{3,}", text)
        candidates = set(words)
        for index in range(len(words) - 1):
            candidates.add(f"{words[index]} {words[index + 1]}")

        unmatched = [
            canonical
            for canonical in self._canonical
            if canonical not in hits and len(canonical) >= 4
        ]
        for candidate in list(candidates)[:400]:
            candidate_lower = candidate.lower()
            if candidate_lower in self._alias_to_canonical:
                continue
            best: tuple[float, str] | None = None
            for canonical in unmatched:
                score = SequenceMatcher(None, candidate_lower, canonical.lower()).ratio()
                if best is None or score > best[0]:
                    best = (score, canonical)
            if best and best[0] >= self.fuzzy_threshold and best[1] not in hits:
                hits[best[1]] = SkillHit(candidate, best[1], "fuzzy", best[0])

    def shared_and_missing(
        self,
        resume_skills: list[str],
        must_have: list[str],
        nice_to_have: list[str] | None = None,
    ) -> tuple[list[str], list[str], list[str]]:
        resume = {self.canonicalize(skill).lower() for skill in resume_skills}
        must = self.canonicalize_list(must_have)
        nice = self.canonicalize_list(nice_to_have or [])

        shared_must = [skill for skill in must if skill.lower() in resume]
        missing_must = [skill for skill in must if skill.lower() not in resume]
        shared_nice = [skill for skill in nice if skill.lower() in resume]
        return shared_must + shared_nice, missing_must, shared_nice
