"""Dataset loading for evaluation and demo seeding (Michaelozon dataset)."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

from cv_match.services.documents import OfferDocument, ResumeDocument
from cv_match.services.preprocessing import Preprocessor

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MICHAELOZON_DIR = DATA_DIR / "michaelozon"
SYNTHETIC_BASE = (
    "https://huggingface.co/datasets/michaelozon/candidate-matching-synthetic/resolve/main"
)
SYNTHETIC_DATASET = "michaelozon/candidate-matching-synthetic"
SYNTHETIC_ALIASES = {SYNTHETIC_DATASET, "michaelozon", "synthetic"}
DATASET_DISPLAY_NAMES = {
    SYNTHETIC_DATASET: "Michaelozon synthetic dataset — 10,000 CVs, 2,500 offers",
}
RANKING_METRICS = ("recall_at_k", "precision_at_k", "mrr", "ndcg_at_k")


class DatasetUnavailableError(RuntimeError):
    pass


@dataclass(slots=True)
class EvalDataset:
    name: str
    resumes: list[ResumeDocument]
    offers: list[OfferDocument]
    relevance: dict[str, set[str]] = field(default_factory=dict)
    note: str | None = None


def _canonical_dataset_name(name: str) -> str:
    if name in SYNTHETIC_ALIASES:
        return SYNTHETIC_DATASET
    return name


def _synthetic_local_files() -> tuple[Path, Path, Path] | None:
    paths = (
        MICHAELOZON_DIR / "resumes.parquet",
        MICHAELOZON_DIR / "jobs.parquet",
        MICHAELOZON_DIR / "matches.parquet",
    )
    return paths if all(path.exists() and path.is_file() for path in paths) else None


class DatasetService:
    def __init__(self, preprocessor: Preprocessor) -> None:
        self.preprocessor = preprocessor

    @staticmethod
    def canonical_name(name: str) -> str:
        return _canonical_dataset_name(name)

    @staticmethod
    def display_name(name: str) -> str:
        return DATASET_DISPLAY_NAMES.get(_canonical_dataset_name(name), name)

    def load(self, name: str, sample_size: int = 200, seed: int = 42) -> EvalDataset:
        canonical = _canonical_dataset_name(name)
        if canonical == SYNTHETIC_DATASET:
            return self._synthetic(sample_size=sample_size, seed=seed)
        raise ValueError(
            f"Unknown evaluation dataset: {name}. Use {SYNTHETIC_DATASET!r}."
        )

    def list_datasets(self) -> list[dict]:
        local_synthetic = _synthetic_local_files() is not None
        synthetic_loaded = local_synthetic or (
            self._has_module("pandas") and self._has_module("pyarrow")
        )
        return [
            {
                "name": SYNTHETIC_DATASET,
                "display_name": DATASET_DISPLAY_NAMES[SYNTHETIC_DATASET],
                "resumes": 10_000,
                "offers": 2_500,
                "match_records": 2_500,
                "pairs": 75_000,
                "loaded": synthetic_loaded,
                "note": (
                    "Michaelozon synthetic CV/offer dataset with rule-generated "
                    "positive labels from the matches split. Sampled per evaluation "
                    "request (default 200 resumes, up to 300 candidate offers)."
                    if local_synthetic
                    else "Requires pandas and pyarrow; downloaded from Hugging Face."
                ),
                "supports_ranking_evaluation": True,
                "supports_current_run_evaluation": False,
                "relevance_labels": True,
                "label_scheme": "synthetic_rule_based",
                "evaluation_types": ["relevance_ranking"],
                "supported_metrics": list(RANKING_METRICS),
                "unsupported_metrics": [],
            }
        ]

    @staticmethod
    def _has_module(name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    def _synthetic(self, sample_size: int, seed: int) -> EvalDataset:
        try:
            import pandas as pd
        except ImportError as exc:
            raise DatasetUnavailableError(
                "pandas is required for the synthetic dataset. Install the "
                "'datasets' extra: pip install -e '.[datasets]'."
            ) from exc

        local_files = _synthetic_local_files()
        try:
            if local_files is not None:
                resumes_path, jobs_path, matches_path = local_files
                resumes_df = pd.read_parquet(resumes_path)
                jobs_df = pd.read_parquet(jobs_path)
                matches_df = pd.read_parquet(matches_path)
            else:
                resumes_df = pd.read_parquet(
                    f"{SYNTHETIC_BASE}/resumes/train-00000-of-00001.parquet"
                )
                jobs_df = pd.read_parquet(
                    f"{SYNTHETIC_BASE}/jobs/train-00000-of-00001.parquet"
                )
                matches_df = pd.read_parquet(
                    f"{SYNTHETIC_BASE}/matches/train-00000-of-00001.parquet"
                )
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
            SYNTHETIC_DATASET,
            resumes,
            offers,
            relevance,
            note=f"{len(resumes)} resumes, {len(offers)} candidate offers.",
        )
