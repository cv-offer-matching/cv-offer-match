"""Evaluation orchestration for the Michaelozon synthetic dataset."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict

from cv_match.services.datasets import DatasetService
from cv_match.services.documents import OfferDocument, ResumeDocument
from cv_match.services.metrics import evaluate_rankings
from cv_match.services.ranking import MatchEngine

STANDARD_KS = (5, 10, 20)
RULE_THRESHOLD = 0.60
MAX_RULE_POSITIVES_PER_QUERY = 10
ROLE_FAMILY_MAP = {
    "financial analyst": "finance",
    "fp&a analyst": "finance",
    "junior accountant": "finance",
    "data analyst": "data",
    "bi analyst": "data",
    "business analyst": "data",
    "marketing manager": "marketing",
    "performance marketer": "marketing",
    "content marketer": "marketing",
    "product manager": "product",
    "associate product manager": "product",
    "technical product manager": "product",
    "software engineer": "engineering",
    "backend engineer": "engineering",
    "full stack engineer": "engineering",
    "account executive": "sales",
    "sales representative": "sales",
    "business development manager": "sales",
    "customer success associate": "support",
    "customer support specialist": "support",
    "technical support specialist": "support",
    "project manager": "operations",
    "operations manager": "operations",
    "program coordinator": "operations",
}


def role_family(title: str | None) -> str:
    normalized = " ".join((title or "").strip().lower().split())
    if normalized in ROLE_FAMILY_MAP:
        return ROLE_FAMILY_MAP[normalized]
    for role, family in ROLE_FAMILY_MAP.items():
        if role in normalized or normalized in role:
            return family
    return "other"


class EvaluationService:
    def __init__(self, datasets: DatasetService, engine: MatchEngine) -> None:
        self.datasets = datasets
        self.engine = engine

    @staticmethod
    def _required_skill_map(
        offers: list[OfferDocument], skills
    ) -> dict[str, set[str]]:
        return {
            offer.id: {
                skills.canonicalize(skill).lower()
                for skill in offer.must_have_skills
            }
            for offer in offers
        }

    @staticmethod
    def _rule_positive_ids(
        resume: ResumeDocument,
        offers: list[OfferDocument],
        required_by_offer: dict[str, set[str]],
        skills,
    ) -> set[str]:
        resume_skills = {
            skills.canonicalize(skill).lower() for skill in resume.skills
        }
        positives: set[str] = set()
        for offer in offers:
            required = required_by_offer.get(offer.id, set())
            if not required:
                continue
            coverage = len(resume_skills & required) / len(required)
            if coverage + 1e-9 >= RULE_THRESHOLD:
                positives.add(offer.id)
        return positives

    @staticmethod
    def _stable_offer_order(
        resume_id: str, offers: list[OfferDocument]
    ) -> list[OfferDocument]:
        return sorted(
            offers,
            key=lambda offer: hashlib.sha256(
                f"{resume_id}|{offer.id}".encode("utf-8")
            ).digest(),
        )

    def _role_family_pool(
        self,
        resume: ResumeDocument,
        known_relevant_ids: set[str],
        offers: list[OfferDocument],
        required_by_offer: dict[str, set[str]],
        max_offers: int,
    ) -> list[OfferDocument]:
        family = role_family(resume.title)
        family_offers = [offer for offer in offers if role_family(offer.title) == family]
        other_offers = [offer for offer in offers if role_family(offer.title) != family]
        if not family_offers:
            family_offers = list(offers)

        resume_skills = {
            self.engine.skills.canonicalize(skill).lower() for skill in resume.skills
        }

        def is_rule_positive(offer: OfferDocument) -> bool:
            required = required_by_offer.get(offer.id, set())
            if not required:
                return False
            coverage = len(resume_skills & required) / len(required)
            return coverage + 1e-9 >= RULE_THRESHOLD

        matched_known = [
            offer for offer in offers if offer.id in known_relevant_ids
        ]
        family_positives = [offer for offer in family_offers if is_rule_positive(offer)]
        family_negatives = [offer for offer in family_offers if not is_rule_positive(offer)]
        other_negatives = [offer for offer in other_offers if not is_rule_positive(offer)]

        # Balanced synthetic evaluation pool: cap positives per query so recall
        # has a clear ceiling, then fill with below-threshold distractors.
        positive_ids: set[str] = set()
        selected_positives: list[OfferDocument] = []
        for offer in [
            *self._stable_offer_order(resume.id, matched_known),
            *self._stable_offer_order(resume.id, family_positives),
        ]:
            if offer.id in positive_ids:
                continue
            if offer.id not in known_relevant_ids and not is_rule_positive(offer):
                continue
            positive_ids.add(offer.id)
            selected_positives.append(offer)
            if len(selected_positives) >= MAX_RULE_POSITIVES_PER_QUERY:
                break

        target_negatives = max(0, max_offers - len(selected_positives))
        selected_negative_ids: set[str] = set()
        selected_negatives: list[OfferDocument] = []
        for offer in [
            *self._stable_offer_order(resume.id, family_negatives),
            *self._stable_offer_order(resume.id, other_negatives),
        ]:
            if offer.id in selected_negative_ids or offer.id in positive_ids:
                continue
            selected_negative_ids.add(offer.id)
            selected_negatives.append(offer)
            if len(selected_negatives) >= target_negatives:
                break

        selected = [*selected_positives, *selected_negatives]
        return sorted(selected, key=lambda offer: offer.id)

    def _build_candidate_pools(
        self,
        data,
        *,
        pool_strategy: str,
        max_offers_per_resume: int,
        seed: int,
    ) -> tuple[list[tuple[ResumeDocument, set[str], set[str], list[OfferDocument]]], dict]:
        offers_sorted = sorted(data.offers, key=lambda offer: offer.id)
        offer_ids = {offer.id for offer in offers_sorted}
        required_by_offer = self._required_skill_map(offers_sorted, self.engine.skills)
        effective_max_offers = max_offers_per_resume if max_offers_per_resume > 0 else 100
        queries: list[tuple[ResumeDocument, set[str], set[str], list[OfferDocument]]] = []
        pool_payload: dict[str, list[str]] = {}
        rule_positive_total = 0
        sampled_positive_total = 0
        pool_total = 0
        pool_sizes: list[int] = []

        for resume in data.resumes:
            known_matches = set(data.relevance.get(resume.id, set())) & offer_ids
            if pool_strategy == "global":
                pool = offers_sorted
            else:
                pool = self._role_family_pool(
                    resume,
                    known_matches,
                    offers_sorted,
                    required_by_offer,
                    effective_max_offers,
                )
            pool_ids = {offer.id for offer in pool}
            rule_positives = self._rule_positive_ids(
                resume, pool, required_by_offer, self.engine.skills
            )
            known_matches &= pool_ids
            if not rule_positives and not known_matches:
                continue
            queries.append((resume, known_matches, rule_positives, pool))
            pool_payload[resume.id] = [offer.id for offer in pool]
            pool_total += len(pool)
            rule_positive_total += len(rule_positives)
            sampled_positive_total += len(known_matches)
            pool_sizes.append(len(pool))

        fingerprint = hashlib.sha256(
            json.dumps(pool_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        metadata = {
            "strategy": pool_strategy,
            "max_offers_per_resume": (
                effective_max_offers if pool_strategy != "global" else None
            ),
            "max_rule_positives_per_query": (
                MAX_RULE_POSITIVES_PER_QUERY if pool_strategy != "global" else None
            ),
            "seed": seed,
            "queries": len(queries),
            "source_offer_count": len(offers_sorted),
            "mean_pool_size": round(pool_total / len(pool_sizes), 4) if pool_sizes else 0.0,
            "min_pool_size": min(pool_sizes) if pool_sizes else 0,
            "max_pool_size": max(pool_sizes) if pool_sizes else 0,
            "rule_threshold": RULE_THRESHOLD,
            "label_status_totals": {
                "rule_positive": rule_positive_total,
                "rule_negative": pool_total - rule_positive_total,
                "sampled_match_positive": sampled_positive_total,
                "confirmed_negative": 0,
            },
            "fingerprint": fingerprint,
        }
        return queries, metadata

    @staticmethod
    def _summarize_samples(
        samples_by_resume: dict[str, tuple[set[str], list[str]]],
        ks: tuple[int, ...],
        requested_k: int,
    ) -> tuple[dict, dict[str, dict]]:
        by_k: dict[str, dict] = {}
        for metric_k in ks:
            metric_samples = [
                (relevant, ranked_ids[:metric_k])
                for relevant, ranked_ids in samples_by_resume.values()
            ]
            by_k[str(metric_k)] = evaluate_rankings(metric_samples, metric_k)
        requested = by_k[str(requested_k)]
        summary = {
            "precision_at_5": by_k.get("5", {}).get("precision_at_k"),
            "recall_at_5": by_k.get("5", {}).get("recall_at_k"),
            "precision_at_10": by_k.get("10", {}).get("precision_at_k"),
            "recall_at_10": by_k.get("10", {}).get("recall_at_k"),
            "mrr_at_10": by_k.get("10", {}).get("mrr"),
            "ndcg_at_10": by_k.get("10", {}).get("ndcg_at_k"),
            "recall_at_20": by_k.get("20", {}).get("recall_at_k"),
            "precision_at_k": requested["precision_at_k"],
            "recall_at_k": requested["recall_at_k"],
            "mrr": requested["mrr"],
            "ndcg_at_k": requested["ndcg_at_k"],
        }
        return summary, by_k

    def evaluate(
        self,
        dataset: str,
        methods: list[str],
        k: int,
        sample_size: int,
        seed: int,
        pool_strategy: str = "role_family",
        max_offers_per_resume: int = 0,
    ) -> dict:
        if pool_strategy not in {"role_family", "global"}:
            raise ValueError(f"Unknown evaluation pool strategy: {pool_strategy}")

        data = self.datasets.load(dataset, sample_size=sample_size, seed=seed)
        queries, pool_metadata = self._build_candidate_pools(
            data,
            pool_strategy=pool_strategy,
            max_offers_per_resume=max_offers_per_resume,
            seed=seed,
        )
        ks = tuple(sorted({*STANDARD_KS, k}))
        top_k = max(ks)

        methods_metrics: dict[str, dict] = {}
        methods_by_k: dict[str, dict[str, dict]] = {}
        sampled_match_metrics: dict[str, dict] = {}
        per_industry: dict[str, dict] = defaultdict(dict)
        random_samples: dict[str, tuple[set[str], list[str]]] = {}

        for resume, _known, rule_relevant, pool in queries:
            shuffled = sorted(
                pool,
                key=lambda offer: hashlib.sha256(
                    f"{seed}|{resume.id}|{offer.id}".encode("utf-8")
                ).digest(),
            )
            random_samples[resume.id] = (
                rule_relevant,
                [offer.id for offer in shuffled],
            )

        for method in methods:
            rule_samples: dict[str, tuple[set[str], list[str]]] = {}
            known_samples: dict[str, tuple[set[str], list[str]]] = {}
            for resume, known_matches, rule_relevant, pool in queries:
                ranked = self.engine.rank(
                    resume,
                    pool,
                    method=method,
                    top_k=top_k,
                    include_explanation=False,
                )
                ranked_ids = [item.offer_id for item in ranked]
                rule_samples[resume.id] = (rule_relevant, ranked_ids)
                if known_matches:
                    known_samples[resume.id] = (known_matches, ranked_ids)

            summary, by_k = self._summarize_samples(rule_samples, ks, k)
            methods_metrics[method] = summary
            methods_by_k[method] = by_k
            if known_samples:
                sampled_summary, _ = self._summarize_samples(known_samples, ks, k)
                sampled_match_metrics[method] = sampled_summary

            industry_buckets: dict[str, list[tuple[set[str], list[str]]]] = defaultdict(list)
            industry_counts: dict[str, int] = defaultdict(int)
            for resume, _known, rule_relevant, _pool in queries:
                industry = resume.industry or "unknown"
                industry_buckets[industry].append(
                    (rule_relevant, rule_samples[resume.id][1][:k])
                )
                industry_counts[industry] += 1
            for industry, samples in sorted(industry_buckets.items()):
                metrics = evaluate_rankings(samples, k)
                metrics["queries"] = industry_counts[industry]
                metrics["relevant_pairs"] = sum(len(relevant) for relevant, _ in samples)
                per_industry[industry][method] = metrics

        random_summary, random_by_k = self._summarize_samples(random_samples, ks, k)

        return {
            "dataset": data.name,
            "dataset_display_name": DatasetService.display_name(data.name),
            "evaluation_type": "relevance_ranking",
            "evaluation_mode": pool_strategy,
            "pool_strategy": pool_strategy,
            "supports_ranking_evaluation": True,
            "relevance_metrics_supported": True,
            "label_scheme": "reconstructed_source_rule",
            "k": k,
            "ks": list(ks),
            "sample_size": len(data.resumes),
            "queries_evaluated": len(queries),
            "offers": len(data.offers),
            "candidate_pool": pool_metadata,
            "methods": methods_metrics,
            "methods_by_k": methods_by_k,
            "sampled_match_metrics": sampled_match_metrics,
            "baselines": {
                "random": {
                    **random_summary,
                    "methods_by_k": random_by_k,
                }
            },
            "per_industry": {key: dict(value) for key, value in sorted(per_industry.items())},
            "label_handling": {
                "relevant": (
                    "reconstructed source rule: offers whose must-have skill coverage "
                    "is >= 0.60 for the resume within the candidate pool"
                ),
                "sampled_matches": (
                    "matches.relevant_resume_ids is a 30-per-job sample of rule-"
                    "eligible pairs, reported separately in sampled_match_metrics"
                ),
                "confirmed_negative": "none: the dataset provides no human negative labels",
                "rule_negative": (
                    "offers below the 0.60 rule threshold are used as synthetic non-"
                    "relevant candidates for ranking metrics; they are not human-"
                    "confirmed negatives"
                ),
                "unjudged": (
                    "human relevance is unjudged for all pairs; the synthetic rule "
                    "oracle is reported explicitly and is not claimed to be human truth"
                ),
            },
            "note": (
                f"{data.note or ''} Primary metrics use the reconstructed Michaelozon "
                f"must-have coverage rule (>= {RULE_THRESHOLD:.2f}) over "
                f"'{pool_strategy}' candidate pools (mean "
                f"{pool_metadata['mean_pool_size']:.1f} offers/resume). Labels are "
                "synthetic rule labels, not human judgments."
            ).strip(),
        }
