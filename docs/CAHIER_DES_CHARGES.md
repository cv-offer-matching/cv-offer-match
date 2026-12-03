# Compliance with the cahier des charges

This document maps the requirements in `Modele_Compte_Rendu_Equipe.docx` to the
implementation and to executable evidence.

## 1. Functional requirements

| Requirement (cahier des charges) | Implementation | Evidence |
|---|---|---|
| Accept a CV as PDF, DOCX, or text | `POST /api/v1/resumes` (PDF/DOCX/TXT/MD) and `POST /api/v1/resumes/text` | `services/parsing.py`, `api/routes/resumes.py`, `tests/api/test_api.py::test_resume_upload_txt_and_docx` |
| Accept one or more job offers as text | `POST /api/v1/offers`, bulk `POST /api/v1/offers/import` | `api/routes/offers.py`, `tests/api/test_api.py::test_offer_crud_and_import` |
| Rank offers by relevance to a CV | `POST /api/v1/match/rank` | `services/ranking.py`, `tests/api/test_api.py::test_match_rank_persists_run_and_explains` |
| Produce a similarity/fit score | `score` plus `components` in every match result | `services/ranking.py` |
| List skills shared by the CV and the offer | `shared_skills` in match results | `services/skills.py`, `services/ranking.py` |
| List required skills missing from the CV | `missing_skills` in match results | `services/skills.py`, `services/ranking.py` |
| Explain the result | `explanation.summary`, `explanation.evidence`, `explanation.top_terms` | `services/explanations.py`, API test above |
| Keep the original text and a preprocessed version | `Resume.raw_text` + `cleaned_text`; `POST /api/v1/preprocess` returns all traces | `services/preprocessing.py`, `tests/unit/test_preprocessing.py` |
| TF-IDF baseline | `method="tfidf"` | `services/lexical.py`, `tests/unit/test_lexical.py` |
| Semantic embeddings compared with TF-IDF | `method="embedding"` and `method="hybrid"`, `POST /api/v1/match/compare` | `services/semantic.py`, `tests/api/test_api.py::test_match_selected_offers_and_compare` |
| Evaluation with ranking metrics | `POST /api/v1/evaluation/runs`, Recall@K, MRR, NDCG@K | `services/metrics.py`, `services/evaluation.py`, `tests/unit/test_metrics.py` |
| Demonstration interface | Built-in single-page UI at `/` | `src/cv_match/static/` |
| Keep human labels, dataset scores, and model scores separate | Evaluation uses explicit relevance sets; dataset scores are not treated as ground truth | `data/eval_relevance.json`, `services/datasets.py` |

## 2. Preprocessing decisions

| Decision from the report | Status |
|---|---|
| Lowercase while keeping the original | Implemented (`original` + `cleaned`) |
| Preserve numbers, dates, and durations | Implemented and tested (`12/2026`, `10:30`, `5 years`) |
| Preserve useful technical symbols | Implemented and tested (`C++`, `C#`, `.NET`, `Node.js`, `scikit-learn`) |
| Preserve negation | Implemented and tested (`not` survives stop-word filtering) |
| Clean HTML, URLs, repeated whitespace | Implemented and tested |
| Do not apply stop-word removal blindly to embeddings | Embeddings receive the cleaned text, not the stop-word-filtered tokens |
| Language correctness | English is the default, French is selectable; the original French-only prototype mismatch is fixed |

## 3. Data requirements

| Dataset requirement | Implementation |
|---|---|
| Primary corpus `michaelozon/candidate-matching-synthetic` | Loader in `services/datasets.py`, evaluation option `dataset="michaelozon/candidate-matching-synthetic"` |
| Secondary corpus `batuhanmtl/job_resume_fit` | Documented in `Datasets.md`; metadata exposed by `GET /api/v1/evaluation/datasets` |
| Reproducible demo without network | Bundled sample corpus in `src/cv_match/data/sample_*.json`, seeded at startup |
| No mixing of datasets without justification | Bundled demo and synthetic evaluation are separate; `job_resume_fit` is not used for ranking evaluation because it lacks verified human relevance labels |

## 4. Architecture and quality requirements

| Requirement | Evidence |
|---|---|
| Modular and clean architecture | Routers → services → models; composition root in `container.py`; no NLP logic in HTTP handlers |
| Reproducible install | `pyproject.toml`, `requirements.txt`, `.env.example`, `Dockerfile`, `docker-compose.yml`, `Makefile`; `make install` works offline with system packages |
| API documentation | OpenAPI at `/docs`, tags and schemas in `schemas.py` |
| Error handling | Standard error envelope in `errors.py`, tested in `test_not_found_errors_use_envelope` and `test_validation_error_uses_envelope` |
| Persistence | SQLite via SQLAlchemy; resumes, offers, match runs/results, evaluation runs |
| Tests | 32 unit/API tests, all passing |
| Linting | Ruff configuration in `pyproject.toml`, `ruff check src tests` passes |

## 5. Known gaps and honest limitations

1. **Human annotations are not yet collected.** The bundled relevance set is a
   small hand-checked demo set, not a scientifically validated benchmark.
2. **The neural embedding model is optional.** If
   `sentence-transformers` is not installed or the model cannot be downloaded,
   the API uses a deterministic hashing fallback and reports
   `embedding: fallback` in `/health` and `/methods`. This keeps the demo
   functional offline but should not be presented as a neural model.
3. **`job_resume_fit` is not used for evaluation.** Its scores are
   dataset-generated, not human relevance labels, so using them as ground truth
   would compare one automated method with another.
4. **Synthetic positives are rule-generated.** The synthetic dataset's relevant
   pairs come from a skill-overlap rule, so strong metrics partly reflect that
   rule. Human evaluation remains necessary.
5. **The UI is a demo, not a production product.** There is no authentication,
   multi-user isolation, or rate limiting.
6. **PDF extraction depends on the source file.** Scanned/image-only PDFs need
   OCR, which is not included.
7. **Optional search preferences are partial.** Location, seniority, and
   industry filters are implemented; contract type is not, because the report
   lists it as optional.
8. **Section-level CV structure is not preserved.** The preprocessing pipeline
   keeps the full text and tokens, but does not split experience, education,
   and skills into separate fields.

## 6. Verification commands

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests
.venv/bin/python -m cv_match.cli seed
.venv/bin/python -m uvicorn cv_match.main:app --port 8000
```

Then open <http://127.0.0.1:8000/> for the demo and
<http://127.0.0.1:8000/docs> for the OpenAPI contract.
