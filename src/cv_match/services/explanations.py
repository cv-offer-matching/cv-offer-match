"""Deterministic explanation generation for a CV–offer match."""

from __future__ import annotations

import re

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
WORD_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+#./-]{2,}")
STOP = {
    "the",
    "and",
    "for",
    "with",
    "you",
    "your",
    "our",
    "are",
    "will",
    "have",
    "has",
    "this",
    "that",
    "from",
    "they",
    "their",
    "who",
    "what",
    "when",
    "where",
    "which",
    "job",
    "role",
    "work",
    "team",
    "years",
    "experience",
}


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_RE.split(text) if part.strip()]


def _keywords(text: str) -> set[str]:
    return {word.lower() for word in WORD_RE.findall(text) if word.lower() not in STOP}


def _best_sentence(text: str, other_keywords: set[str]) -> str | None:
    sentences = _sentences(text)
    if not sentences:
        return None
    scored = []
    for sentence in sentences:
        words = _keywords(sentence)
        overlap = len(words & other_keywords)
        scored.append((overlap, len(words), sentence))
    scored.sort(key=lambda item: (item[0], -item[1]), reverse=True)
    best = scored[0][2]
    return best[:320] + ("…" if len(best) > 320 else "")


def build_explanation(
    resume_text: str,
    offer_text: str,
    shared_skills: list[str],
    missing_skills: list[str],
    top_terms: list[str] | None = None,
) -> dict:
    resume_keywords = _keywords(resume_text)
    offer_keywords = _keywords(offer_text)

    if shared_skills and missing_skills:
        summary = (
            f"Matches on {', '.join(shared_skills[:4])}. "
            f"Required skill(s) not found in the CV: {', '.join(missing_skills[:4])}."
        )
    elif shared_skills:
        summary = f"Matches on {', '.join(shared_skills[:5])}."
    elif missing_skills:
        summary = (
            f"No required skills were detected in the CV. Missing: {', '.join(missing_skills[:5])}."
        )
    else:
        summary = "No explicit skill overlap was detected; the score is based on text similarity."

    evidence = []
    resume_sentence = _best_sentence(resume_text, offer_keywords)
    offer_sentence = _best_sentence(offer_text, resume_keywords)
    if resume_sentence:
        evidence.append({"source": "resume", "text": resume_sentence})
    if offer_sentence:
        evidence.append({"source": "offer", "text": offer_sentence})

    return {
        "summary": summary,
        "evidence": evidence,
        "top_terms": (top_terms or [])[:8],
    }
