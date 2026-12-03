"""Evaluation orchestration over bundled or public datasets."""

from __future__ import annotations

from cv_match.services.datasets import DatasetService
from cv_match.services.metrics import evaluate_rankings
from cv_match.services.ranking import MatchEngine


class EvaluationService:
    def __init__(self, datasets: DatasetService, engine: MatchEngine) -> None:
        self.datasets = datasets
        self.engine = engine

    def evaluate(
        self,
        dataset: str,
        methods: list[str],
        k: int,
        sample_size: int,
        seed: int,
    ) -> dict:
        data = self.datasets.load(dataset, sample_size=sample_size, seed=seed)
        metrics: dict[str, dict[str, float]] = {}

        for method in methods:
            samples: list[tuple[set[str], list[str]]] = []
            for resume in data.resumes:
                relevant = data.relevance.get(resume.id, set())
                if not relevant:
                    continue
                ranked = self.engine.rank(
                    resume,
                    data.offers,
                    method=method,
                    top_k=k,
                    include_explanation=False,
                )
                samples.append((relevant, [item.offer_id for item in ranked]))
            metrics[method] = evaluate_rankings(samples, k)

        return {
            "dataset": data.name,
            "k": k,
            "sample_size": len(data.resumes),
            "offers": len(data.offers),
            "methods": metrics,
            "note": data.note,
        }
