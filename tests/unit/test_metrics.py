from cv_match.services.metrics import evaluate_rankings, ndcg_at_k, recall_at_k, reciprocal_rank


def test_recall_and_mrr():
    relevant = {"a", "b"}
    ranked = ["x", "a", "b"]
    assert recall_at_k(relevant, ranked, 2) == 0.5
    assert recall_at_k(relevant, ranked, 3) == 1.0
    assert reciprocal_rank(relevant, ranked) == 0.5


def test_ndcg_is_one_for_perfect_ranking():
    relevant = {"a", "b"}
    assert ndcg_at_k(relevant, ["a", "b"], 2) == 1.0
    assert ndcg_at_k(relevant, ["x", "y"], 2) == 0.0


def test_aggregate_metrics_skip_empty_relevance():
    metrics = evaluate_rankings([(set(), ["a"]), ({"a"}, ["a"])], 5)
    assert metrics["recall_at_k"] == 1.0
    assert metrics["mrr"] == 1.0
