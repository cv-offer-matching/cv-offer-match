"""Application service container (dependency composition root)."""

from __future__ import annotations

from dataclasses import dataclass

from cv_match.config import Settings
from cv_match.db import Database
from cv_match.services.datasets import DatasetService
from cv_match.services.evaluation import EvaluationService
from cv_match.services.lexical import LexicalMatcher
from cv_match.services.parsing import ResumeParser
from cv_match.services.preprocessing import Preprocessor
from cv_match.services.ranking import MatchEngine
from cv_match.services.semantic import SemanticMatcher
from cv_match.services.skills import SkillExtractor


@dataclass(slots=True)
class AppContainer:
    settings: Settings
    db: Database
    preprocessor: Preprocessor
    skills: SkillExtractor
    parser: ResumeParser
    lexical: LexicalMatcher
    semantic: SemanticMatcher
    engine: MatchEngine
    datasets: DatasetService
    evaluation: EvaluationService

    def model_versions(self) -> dict[str, str]:
        return {
            "tfidf": self.lexical.version,
            "embedding": self.semantic.version,
            "skills": self.skills.version,
        }


def build_container(settings: Settings) -> AppContainer:
    db = Database(settings.database_url)
    preprocessor = Preprocessor(default_language="en")
    skills = SkillExtractor(fuzzy_threshold=settings.skill_fuzzy_threshold)
    parser = ResumeParser()
    lexical = LexicalMatcher()
    semantic = SemanticMatcher(settings.embedding_model, enabled=settings.embedding_enabled)
    engine = MatchEngine(preprocessor, skills, lexical, semantic)
    datasets = DatasetService(preprocessor)
    evaluation = EvaluationService(datasets, engine)
    return AppContainer(
        settings=settings,
        db=db,
        preprocessor=preprocessor,
        skills=skills,
        parser=parser,
        lexical=lexical,
        semantic=semantic,
        engine=engine,
        datasets=datasets,
        evaluation=evaluation,
    )
