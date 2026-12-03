"""Dataset loading for evaluation and demo seeding."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from cv_match.services.documents import OfferDocument, ResumeDocument
from cv_match.services.preprocessing import Preprocessor

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

SYNTHETIC_BASE = (
    "https://huggingface.co/datasets/michaelozon/candidate-matching-synthetic/resolve/main"
)
JOB_RESUME_FIT = "batuhanmtl/job_resume_fit"


class DatasetUnavailableError(RuntimeError):
    pass


@dataclass(slots=True)
class EvalDataset:
    name: str
    resumes: list[ResumeDocument]
    offers: list[OfferDocument]
    relevance: dict[str, set[str]] = field(default_factory=dict)
    note: str | None = None


class DatasetService:
    def __init__(self, preprocessor: Preprocessor) -> None:
        self.preprocessor = preprocessor

    def load(self, name: str, sample_size: int = 200, seed: int = 42) -> EvalDataset:
        if name in {"bundled", "sample", "demo"}:
            return self._bundled()
        if name == "michaelozon/candidate-matching-synthetic":
            return self._synthetic(sample_size=sample_size, seed=seed)
        if name == JOB_RESUME_FIT:
            raise DatasetUnavailableError(
                "job_resume_fit has no verified human relevance labels, so it is "
                "not used for ranking evaluation. Use the bundled set or the "
                "synthetic dataset."
            )
        raise ValueError(f"Unknown evaluation dataset: {name}")

    def list_datasets(self) -> list[dict]:
        return [
            {
                "name": "bundled",
                "resumes": 8,
                "offers": 12,
                "pairs": 13,
                "loaded": True,
                "note": "Small hand-checked demo set; used by default.",
            },
            {
                "name": "michaelozon/candidate-matching-synthetic",
                "resumes": 10_000,
                "offers": 2_500,
                "match_records": 2_500,
                "pairs": 75_000,
                "loaded": self._has_module("pandas") and self._has_module("pyarrow"),
                "note": "Requires pandas and pyarrow; downloaded from Hugging Face.",
            },
            {
                "name": JOB_RESUME_FIT,
                "pairs": 2_385,
                "loaded": self._has_module("datasets"),
                "note": "Real CVs, but no verified human relevance labels for ranking evaluation.",
            },
        ]

    @staticmethod
    def _has_module(name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    def _bundled(self) -> EvalDataset:
        resumes_raw = json.loads((DATA_DIR / "sample_resumes.json").read_text(encoding="utf-8"))
        offers_raw = json.loads((DATA_DIR / "sample_offers.json").read_text(encoding="utf-8"))
        relevance_raw = json.loads((DATA_DIR / "eval_relevance.json").read_text(encoding="utf-8"))[
            "relevance"
        ]

        resumes = [
            ResumeDocument(
                id=item["id"],
                text=item["text"],
                cleaned_text=self.preprocessor.clean_for_matching(item["text"]),
                skills=list(item.get("skills", [])),
                years_experience=item.get("years_experience"),
                seniority=item.get("seniority"),
                industry=item.get("industry"),
                title=item.get("candidate_name"),
            )
            for item in resumes_raw
        ]
        offers = [
            OfferDocument(
                id=item["id"],
                title=item["title"],
                text=item["description"],
                cleaned_text=self.preprocessor.clean_for_matching(item["description"]),
                must_have_skills=list(item.get("must_have_skills", [])),
                nice_to_have_skills=list(item.get("nice_to_have_skills", [])),
                seniority=item.get("seniority"),
                min_years_experience=item.get("min_years_experience"),
                industry=item.get("industry"),
                location=item.get("location"),
            )
            for item in offers_raw
        ]
        relevance = {
            resume_id: {offer_id for offer_id in offer_ids if any(o.id == offer_id for o in offers)}
            for resume_id, offer_ids in relevance_raw.items()
        }
        return EvalDataset("bundled", resumes, offers, relevance)

    def _synthetic(self, sample_size: int, seed: int) -> EvalDataset:
        try:
            import pandas as pd
        except ImportError as exc:
            raise DatasetUnavailableError(
                "pandas is required for the synthetic dataset. Install the "
                "'datasets' extra: pip install -e '.[datasets]'."
            ) from exc
        try:
            resumes_df = pd.read_parquet(f"{SYNTHETIC_BASE}/resumes/train-00000-of-00001.parquet")
            jobs_df = pd.read_parquet(f"{SYNTHETIC_BASE}/jobs/train-00000-of-00001.parquet")
            matches_df = pd.read_parquet(f"{SYNTHETIC_BASE}/matches/train-00000-of-00001.parquet")
        except Exception as exc:
            raise DatasetUnavailableError(
                "Could not download the synthetic dataset. Check network access and "
                "install pyarrow: pip install -e '.[datasets]'."
            ) from exc

        rng = random.Random(seed)
        resume_rows = resumes_df.sample(
            n=min(sample_size, len(resumes_df)), random_state=seed
        ).to_dict("records")

        jobs_by_resume: dict[str, set[str]] = {}
        for row in matches_df.to_dict("records"):
            job_id = row["job_id"]
            for resume_id in set(row["relevant_resume_ids"]):
                jobs_by_resume.setdefault(resume_id, set()).add(job_id)

        job_ids = set(jobs_df["job_id"])
        selected_offer_ids: set[str] = set()
        for resume in resume_rows:
            selected_offer_ids.update(jobs_by_resume.get(resume["resume_id"], set()))
        remaining = list(job_ids - selected_offer_ids)
        rng.shuffle(remaining)
        selected_offer_ids.update(remaining[: max(0, 300 - len(selected_offer_ids))])

        jobs_by_id = {
            row["job_id"]: row
            for row in jobs_df[jobs_df["job_id"].isin(selected_offer_ids)].to_dict("records")
        }
        offers = [
            OfferDocument(
                id=row["job_id"],
                title=row["job_title"],
                text=row["description"],
                cleaned_text=self.preprocessor.clean_for_matching(
                    f"{row['job_title']} {row['description']} {' '.join(row['must_have_skills'])}"
                ),
                must_have_skills=list(row["must_have_skills"]),
                nice_to_have_skills=list(row["nice_to_have_skills"]),
                seniority=row.get("seniority"),
                industry=row.get("industry"),
            )
            for row in jobs_by_id.values()
        ]

        resumes = [
            ResumeDocument(
                id=row["resume_id"],
                text=(
                    f"{row['summary']} Skills: {', '.join(row['skills'])}. "
                    f"Experience: {' '.join(row['experience_bullets'])}"
                ),
                cleaned_text=self.preprocessor.clean_for_matching(
                    f"{row['summary']} {' '.join(row['skills'])} "
                    f"{' '.join(row['experience_bullets'])}"
                ),
                skills=list(row["skills"]),
                years_experience=int(row["years_experience"]),
                seniority=row.get("seniority"),
                industry=row.get("industry"),
                title=row.get("role"),
            )
            for row in resume_rows
        ]

        relevance: dict[str, set[str]] = {}
        for resume in resumes:
            relevant = {
                job_id
                for job_id in jobs_by_resume.get(resume.id, set())
                if job_id in selected_offer_ids
            }
            if relevant:
                relevance[resume.id] = relevant

        return EvalDataset(
            "michaelozon/candidate-matching-synthetic",
            resumes,
            offers,
            relevance,
            note=f"{len(resumes)} resumes, {len(offers)} candidate offers.",
        )
