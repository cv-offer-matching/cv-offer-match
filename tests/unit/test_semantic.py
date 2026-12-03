from cv_match.services.semantic import SemanticMatcher


def test_fallback_is_deterministic_and_bounded():
    matcher = SemanticMatcher("unused-model", enabled=False)
    first = matcher.score("python sql", ["python sql", "marketing seo"])
    second = matcher.score("python sql", ["python sql", "marketing seo"])
    assert first == second
    assert first[0] > first[1]
    assert all(0.0 <= value <= 1.0 for value in first)
    assert matcher.status == "fallback"
