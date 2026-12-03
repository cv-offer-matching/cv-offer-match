from cv_match.services.preprocessing import Preprocessor


def test_html_urls_and_whitespace_are_cleaned():
    pre = Preprocessor()
    result = pre.process("<p>Hello   <b>World</b></p> https://example.com/a.")
    assert "hello world" in result.cleaned
    assert "__url__" in result.cleaned
    assert result.urls == ["https://example.com/a"]
    assert "<p>" not in result.cleaned


def test_technology_names_survive_tokenization():
    pre = Preprocessor()
    result = pre.process("Python, C++, C#, .NET, Node.js and scikit-learn.")
    tokens = result.tokens
    for expected in ("python", "c++", "c#", ".net", "node.js", "scikit-learn"):
        assert expected in tokens


def test_negation_is_preserved_by_stopword_filter():
    pre = Preprocessor()
    result = pre.process("This role does not require experience with Python.")
    assert "not" in result.filtered
    assert "this" not in result.filtered


def test_numbers_and_dates_are_preserved():
    pre = Preprocessor()
    result = pre.process("5 years of experience, available on 12/2026 at 10:30.")
    assert "5" in result.tokens
    assert "12/2026" in result.tokens
    assert "10:30" in result.tokens


def test_french_pipeline_can_be_selected():
    pre = Preprocessor()
    result = pre.process("Je ne veux pas ce poste.", language="fr")
    assert "pas" in result.filtered
    assert "veux" in result.stems


def test_emoji_and_intensity_markers_are_preserved():
    pre = Preprocessor()
    result = pre.process("Great opportunity 😍 !!!")
    assert "__enthusiasm__" in result.tokens
    assert "__intensity__" in result.tokens
