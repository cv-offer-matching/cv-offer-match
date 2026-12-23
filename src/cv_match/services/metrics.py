"""Ranking metrics used by the evaluation runs."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable


def recall_at_k(relevant: set[str], ranked: list[str], k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(ranked[:k]) & relevant) / len(relevant)


def precision_at_k(relevant: set[str], ranked: list[str], k: int) -> float:
    if k <= 0:
        return 0.0
    return len(set(ranked[:k]) & relevant) / k


def reciprocal_rank(relevant: set[str], ranked: list[str]) -> float:
    for index, item in enumerate(ranked, start=1):
        if item in relevant:
            return 1.0 / index
    return 0.0


def ndcg_at_k(relevant: set[str], ranked: list[str], k: int) -> float:
    dcg = 0.0
    for index, item in enumerate(ranked[:k], start=1):
        if item in relevant:
            dcg += 1.0 / math.log2(index + 1)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(index + 1) for index in range(1, ideal_hits + 1))
    return dcg / idcg if idcg else 0.0


def evaluate_rankings(
    samples: Iterable[tuple[set[str], list[str]]],
    k: int,
) -> dict[str, float]:
    totals = {"precision_at_k": 0.0, "recall_at_k": 0.0, "mrr": 0.0, "ndcg_at_k": 0.0}
    count = 0
    for relevant, ranked in samples:
        if not relevant:
            continue
        count += 1
        totals["precision_at_k"] += precision_at_k(relevant, ranked, k)
        totals["recall_at_k"] += recall_at_k(relevant, ranked, k)
        totals["mrr"] += reciprocal_rank(relevant, ranked)
        totals["ndcg_at_k"] += ndcg_at_k(relevant, ranked, k)
    if not count:
        return {key: 0.0 for key in totals}
    return {key: round(value / count, 6) for key, value in totals.items()}


def run_method(
    queries: Iterable[tuple[set[str], Callable[[], list[str]]]],
    k: int,
) -> dict[str, float]:
    """Run a lazy ranking callable for each query and aggregate metrics."""
    samples = [(relevant, rank()) for relevant, rank in queries]
    return evaluate_rankings(samples, k)
