from cv_match.services.skills import SkillExtractor


def test_alias_and_canonical_extraction():
    skills = SkillExtractor()
    hits = skills.extract("I use Python, SQL, PowerBI and machine learning.", fuzzy=False)
    canonical = {hit.canonical for hit in hits}
    assert {"Python", "SQL", "Power BI", "Machine Learning"} <= canonical


def test_cpp_and_csharp_are_distinct():
    skills = SkillExtractor()
    hits = skills.extract("C++ and C# with .NET.", fuzzy=False)
    canonical = {hit.canonical for hit in hits}
    assert "C++" in canonical
    assert "C#" in canonical
    assert ".NET" in canonical


def test_shared_and_missing_skills():
    skills = SkillExtractor()
    shared, missing, nice = skills.shared_and_missing(
        ["Python", "SQL", "Power BI"],
        ["Python", "SQL", "dbt"],
        ["Power BI"],
    )
    assert shared == ["Python", "SQL", "Power BI"]
    assert missing == ["dbt"]
    assert nice == ["Power BI"]


def test_unknown_skill_is_preserved_by_canonicalization():
    skills = SkillExtractor()
    assert skills.canonicalize("SomeVeryNewTool") == "SomeVeryNewTool"


def test_fuzzy_matching_handles_a_typo():
    skills = SkillExtractor(fuzzy_threshold=0.85)
    hits = skills.extract("Experienced with Pythn and Pandas.", fuzzy=True)
    canonical = {hit.canonical for hit in hits}
    assert "Python" in canonical
