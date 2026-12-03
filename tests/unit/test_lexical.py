from cv_match.services.lexical import LexicalMatcher


def test_identical_document_scores_above_unrelated_document():
    matcher = LexicalMatcher()
    result = matcher.score(
        "python sql data analyst",
        ["python sql data analyst", "registered nurse patient care"],
    )
    assert result.scores[0] > result.scores[1]
    assert result.scores[0] > 0.9


def test_empty_inputs_are_safe():
    matcher = LexicalMatcher()
    assert matcher.score("python", []).scores == []
    assert matcher.score("", ["python"]).scores == [0.0]


def test_technology_tokens_are_kept():
    matcher = LexicalMatcher()
    result = matcher.score("c++ c# .net", ["c++ c# .net"])
    assert result.scores[0] > 0.9
