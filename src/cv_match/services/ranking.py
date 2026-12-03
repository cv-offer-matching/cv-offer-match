"""Matching, hybrid scoring, ranking, and explanation orchestration."""

from __future__ import annotations

from dataclasses import dataclass

from cv_match.services.documents import OfferDocument, ResumeDocument
from cv_match.services.explanations import build_explanation
from cv_match.services.lexical import LexicalMatcher
from cv_match.services.preprocessing import Preprocessor
from cv_match.services.semantic import SemanticMatcher
from cv_match.services.skills import SkillExtractor

DEFAULT_WEIGHTS = {
    "embedding": 0.30,
    "tfidf": 0.25,
    "skill_overlap": 0.35,
    "seniority": 0.05,
    "experience": 0.05,
    "industry": 0.00,
}

SENIORITY_LEVELS = {
    "intern": 0,
    "junior": 0,
    "entry": 0,
    "mid": 1,
    "intermediate": 1,
    "senior": 2,
    "lead": 2,
    "principal": 2,
    "staff": 2,
}


@dataclass(slots=True)
class RankedMatch:
    rank: int
    offer_id: str
    offer_title: str
    score: float
    components: dict[str, float | None]
    shared_skills: list[str]
    missing_skills: list[str]
    explanation: dict | None

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "offer_id": self.offer_id,
            "offer_title": self.offer_title,
            "score": self.score,
            "components": self.components,
            "shared_skills": self.shared_skills,
            "missing_skills": self.missing_skills,
            "explanation": self.explanation,
        }


class MatchEngine:
    def __init__(
        self,
        preprocessor: Preprocessor,
        skills: SkillExtractor,
        lexical: LexicalMatcher,
        semantic: SemanticMatcher,
        weights: dict[str, float] | None = None,
    ) -> None:
        self.preprocessor = preprocessor
        self.skills = skills
        self.lexical = lexical
        self.semantic = semantic
        self.weights = dict(weights or DEFAULT_WEIGHTS)

    def rank(
        self,
        resume: ResumeDocument,
        offers: list[OfferDocument],
        method: str = "hybrid",
        top_k: int = 10,
        include_explanation: bool = True,
    ) -> list[RankedMatch]:
        if method not in {"tfidf", "embedding", "hybrid"}:
            raise ValueError(f"Unknown matching method: {method}")
        if not offers:
            return []

        documents = [offer.cleaned_text or offer.text for offer in offers]
        lexical_result = self.lexical.score(resume.cleaned_text or resume.text, documents)

        semantic_scores: list[float] | None = None
        if method in {"embedding", "hybrid"}:
            semantic_scores = self.semantic.score(resume.cleaned_text or resume.text, documents)

        ranked: list[RankedMatch] = []
        for index, offer in enumerate(offers):
            components = self._components(
                resume=resume,
                offer=offer,
                lexical_score=lexical_result.scores[index],
                semantic_score=semantic_scores[index] if semantic_scores else None,
                method=method,
            )
            score = self._final_score(components, method)
            shared, missing, _ = self.skills.shared_and_missing(
                resume.skills,
                offer.must_have_skills,
                offer.nice_to_have_skills,
            )
            explanation = None
            if include_explanation:
                explanation = build_explanation(
                    resume.text,
                    offer.text,
                    shared,
                    missing,
                    lexical_result.top_terms[index] if lexical_result.top_terms else [],
                )
            ranked.append(
                RankedMatch(
                    rank=0,
                    offer_id=offer.id,
                    offer_title=offer.title,
                    score=round(score, 6),
                    components={key: _round(value) for key, value in components.items()},
                    shared_skills=shared,
                    missing_skills=missing,
                    explanation=explanation,
                )
            )

        ranked.sort(key=lambda item: (-item.score, item.offer_id))
        for position, item in enumerate(ranked[:top_k], start=1):
            item.rank = position
        return ranked[:top_k]

    def compare(
        self,
        resume: ResumeDocument,
        offer: OfferDocument,
        methods: list[str],
    ) -> list[dict]:
        results = []
        for method in methods:
            ranked = self.rank(
                resume,
                [offer],
                method=method,
                top_k=1,
                include_explanation=False,
            )
            results.append({"method": method, "score": ranked[0].score if ranked else 0.0})
        return results

    def _components(
        self,
        resume: ResumeDocument,
        offer: OfferDocument,
        lexical_score: float,
        semantic_score: float | None,
        method: str,
    ) -> dict[str, float | None]:
        components: dict[str, float | None] = {
            "tfidf": None,
            "embedding": None,
            "skill_overlap": None,
            "seniority": None,
            "experience": None,
            "industry": None,
        }
        if method in {"tfidf", "hybrid"}:
            components["tfidf"] = lexical_score
        if method in {"embedding", "hybrid"}:
            components["embedding"] = semantic_score
        if method == "hybrid":
            components["skill_overlap"] = self._skill_overlap(resume, offer)
            components["seniority"] = self._seniority_score(resume.seniority, offer.seniority)
            components["experience"] = self._experience_score(
                resume.years_experience, offer.min_years_experience
            )
            components["industry"] = self._industry_score(resume.industry, offer.industry)
        return components

    def _final_score(self, components: dict[str, float | None], method: str) -> float:
        if method == "tfidf":
            return float(components["tfidf"] or 0.0)
        if method == "embedding":
            return float(components["embedding"] or 0.0)

        weighted = 0.0
        total_weight = 0.0
        for key, value in components.items():
            if value is None:
                continue
            weight = self.weights.get(key, 0.0)
            if weight <= 0:
                continue
            weighted += weight * value
            total_weight += weight
        return weighted / total_weight if total_weight else 0.0

    def _skill_overlap(self, resume: ResumeDocument, offer: OfferDocument) -> float | None:
        required = offer.must_have_skills or offer.nice_to_have_skills
        if not required:
            return None
        shared, _, _ = self.skills.shared_and_missing(
            resume.skills, offer.must_have_skills, offer.nice_to_have_skills
        )
        shared_required = {self.skills.canonicalize(skill).lower() for skill in shared}
        required_set = {self.skills.canonicalize(skill).lower() for skill in required}
        if not required_set:
            return None
        return len(shared_required & required_set) / len(required_set)

    @staticmethod
    def _seniority_score(resume: str | None, offer: str | None) -> float | None:
        if not resume or not offer:
            return None
        left = SENIORITY_LEVELS.get(resume.lower())
        right = SENIORITY_LEVELS.get(offer.lower())
        if left is None or right is None:
            return None
        return 1.0 - abs(left - right) / 2.0

    @staticmethod
    def _experience_score(resume_years: int | None, min_years: int | None) -> float | None:
        if resume_years is None or min_years is None:
            return None
        if min_years <= 0:
            return 1.0
        return min(1.0, max(0.0, resume_years / min_years))

    @staticmethod
    def _industry_score(resume: str | None, offer: str | None) -> float | None:
        if not resume or not offer:
            return None
        return 1.0 if resume.strip().lower() == offer.strip().lower() else 0.0


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 6)
