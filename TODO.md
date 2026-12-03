# Project Plan, TODO List, and API Specification

**Project:** CV–Offer Match (NLP semantic matching between a résumé and job offers)
**Team:** 2 members — **Member A (NLP/Data)** and **Member B (API/Platform)**
**Status:** planning document for moving from exploratory notebooks to a working
service.

> **Implementation status (2026-12-03):** the MVP described here is implemented
> under `src/cv_match/` (FastAPI, SQLite, TF-IDF, embeddings with fallback,
> hybrid ranking, explanations, evaluation, UI, Docker, 32 passing tests). This
> file is kept as the original plan and checklist; the current behavior and
> compliance evidence are documented in [`README.md`](README.md) and
> [`docs/CAHIER_DES_CHARGES.md`](docs/CAHIER_DES_CHARGES.md).

This document divides the project into ordered steps, gives each step a concrete
deliverable and acceptance criteria, assigns work between the two members, and
specifies the REST API that the backend must expose.

---

## 1. Target architecture

```text
                    ┌──────────────────────────────┐
                    │        Web UI / Client       │
                    │  upload CV, browse offers,   │
                    │  view ranked results         │
                    └──────────────┬───────────────┘
                                   │ HTTP/JSON
                    ┌──────────────▼───────────────┐
                    │        FastAPI backend       │
                    │  routers → services → NLP    │
                    │  validation, errors, OpenAPI │
                    └───────┬──────────────┬───────┘
                            │              │
              ┌─────────────▼───┐   ┌──────▼─────────────┐
              │  SQLite / files │   │   NLP core         │
              │  resumes, jobs, │   │  preprocessing     │
              │  runs, results  │   │  skills, TF-IDF,   │
              └─────────────────┘   │  embeddings, rank  │
                                    └────────────────────┘
```

**Stack**

| Concern | Choice |
|---|---|
| API | FastAPI + Pydantic v2 + Uvicorn |
| Persistence | SQLite + SQLAlchemy 2.x |
| Files | Local `data/uploads/` directory |
| CV parsing | `pypdf` (PDF), `python-docx` (DOCX), plain text |
| Lexical matching | scikit-learn `TfidfVectorizer` + cosine similarity |
| Semantic matching | `sentence-transformers/all-MiniLM-L6-v2` |
| Skills | Curated taxonomy + normalization + fuzzy matching |
| Evaluation | Recall@K, MRR, NDCG, plus a small human-annotated set |
| Frontend (optional) | Streamlit or a minimal React/Vite app |
| Tests | pytest + `fastapi.testclient` / httpx |
| Docs | OpenAPI at `/docs`, README, this plan |

**Repository target layout**

```text
cv-offer-match/
├── README.md
├── TODO.md                      # this file
├── pyproject.toml               # or requirements.txt
├── .env.example
├── src/
│   └── cv_match/
│       ├── __init__.py
│       ├── main.py              # FastAPI app factory
│       ├── config.py            # settings, paths, model names
│       ├── db.py                # engine, session, base
│       ├── models.py            # SQLAlchemy tables
│       ├── schemas.py           # Pydantic request/response models
│       ├── api/
│       │   ├── deps.py
│       │   └── routes/
│       │       ├── health.py
│       │       ├── resumes.py
│       │       ├── offers.py
│       │       ├── matching.py
│       │       ├── skills.py
│       │       └── evaluation.py
│       ├── services/
│       │   ├── parsing.py       # PDF/DOCX/TXT extraction
│       │   ├── preprocessing.py # English pipeline
│       │   ├── skills.py        # extraction + normalization
│       │   ├── lexical.py       # TF-IDF baseline
│       │   ├── semantic.py      # embeddings
│       │   ├── ranking.py       # hybrid score + ordering
│       │   ├── explanations.py  # shared/missing skills + evidence
│       │   └── evaluation.py    # metrics and runs
│       └── data/
│           ├── skills.json      # skill taxonomy
│           └── synonyms.json    # skill aliases
├── tests/
│   ├── unit/
│   └── api/
├── notebooks/                   # moved/renamed exploratory notebooks
├── data/
│   ├── uploads/
│   └── app.db
└── Media/
```

---

## 2. Work split between the two members

| Area | Member A — NLP/Data | Member B — API/Platform |
|---|---|---|
| Data | Load both datasets, validate, build pair tables | Persistence schema, import scripts, file storage |
| Preprocessing | English pipeline, normalization, language config | `/preprocess` endpoint, request validation |
| Skills | Taxonomy, extraction, normalization, gap detection | Skill endpoints, taxonomy storage |
| Matching | TF-IDF, embeddings, hybrid scoring, explanation logic | Match/rank endpoints, orchestration, persistence |
| Evaluation | Metrics, annotation protocol, error analysis | Evaluation endpoints, background runs, reporting |
| Quality | Unit tests for NLP functions | API tests, integration tests, CI |
| Delivery | Model notes, README NLP sections | OpenAPI, Docker, demo UI, deployment |

**Shared responsibilities:** API contracts (`schemas.py`), code review, the
human-annotated evaluation subset, end-to-end integration, and the final
presentation.

**Rule:** Member A exposes Python service functions with typed inputs/outputs;
Member B only calls those functions from routers. Neither member edits the
other's layer without review. This keeps the NLP core testable without HTTP and
the API testable with mocked NLP services.

---

## 3. Ordered steps and TODO list

Legend: `[ ]` todo, `[~]` in progress, `[x]` done. Owner tags: `[A]`, `[B]`,
`[A+B]`.

### Step 0 — Foundations and contracts

**Goal:** make the repository reproducible and freeze the interfaces before
writing features.

- [ ] `[B]` Create `pyproject.toml` (or `requirements.txt`) with pinned
      dependencies.
- [ ] `[B]` Add `.env.example` (`DATABASE_URL`, `UPLOAD_DIR`, `EMBEDDING_MODEL`,
      `MAX_UPLOAD_MB`, `CORS_ORIGINS`).
- [ ] `[B]` Create the `src/cv_match/` package skeleton and FastAPI app factory.
- [ ] `[B]` Add `GET /api/v1/health` returning app version and model readiness.
- [ ] `[A+B]` Define Pydantic contracts for `Resume`, `Offer`, `MatchRequest`,
      `MatchResult`, `Skill`, `EvaluationRun`, and the error envelope.
- [ ] `[B]` Add pytest, Ruff/Black, and a minimal CI job (lint + tests).
- [ ] `[A+B]` Move/rename notebooks into `notebooks/` and remove scratch files
      (`test.txt`, Word lock file) from the repo.

**Acceptance:** `uvicorn cv_match.main:app` starts; `/docs` and `/health` work;
`pytest` runs; contracts are committed and reviewed.

**Depends on:** nothing.

---

### Step 1 — Data layer

**Goal:** load both datasets reproducibly and expose validated tables to the
rest of the system.

- [ ] `[A]` Implement `services/datasets.py` with loaders for:
      - `batuhanmtl/job_resume_fit` via `datasets`;
      - synthetic `resumes`, `jobs`, `matches` Parquet files.
- [ ] `[A]` Add dataset validation: shapes, dtypes, missing values, duplicate
      IDs, empty texts, score ranges.
- [ ] `[A]` Build the labeled pair table: explode `relevant_resume_ids`, sample
      negatives with a fixed seed, compute `skill_overlap`.
- [ ] `[A]` Document the label-generation caveats (rule-based positives, random
      negatives, possible collisions).
- [ ] `[B]` Design and migrate SQLite tables:
      `resumes`, `offers`, `match_runs`, `match_results`, `evaluation_runs`.
- [ ] `[B]` Add a one-shot import command for synthetic offers/résumés so the
      demo has a populated corpus.
- [ ] `[B]` Store uploaded files under `data/uploads/{resume_id}/` and persist
      extracted text in the database.

**Acceptance:** a clean checkout can download both datasets, print the same
shapes reported in the README, and seed the local database with the synthetic
corpus.

**Depends on:** Step 0.

---

### Step 2 — Preprocessing (English, configurable)

**Goal:** replace the current French-configured prototype with a correct,
tested English pipeline.

- [ ] `[A]` Port the functions from `test_preprocessing_dataset.py` into
      `services/preprocessing.py`.
- [ ] `[A]` Switch to English stop words and `SnowballStemmer("english")`, or
      make language a parameter (`fr` / `en`) with English as default.
- [ ] `[A]` Preserve negation, numbers, dates, durations, and technical symbols
      (`C++`, `C#`, `.NET`).
- [ ] `[A]` Keep the trace object: `original`, `cleaned`, `tokens`, `filtered`,
      `stems`, `urls`, `warnings`.
- [ ] `[A]` Add unit tests for HTML, URLs, emojis, Unicode, numbers, negation,
      and technology names.
- [ ] `[B]` Expose `POST /api/v1/preprocess` with language and options.
- [ ] `[B]` Add a max text length and reject empty input.

**Acceptance:** English résumé text is cleaned correctly; `Python`, `C++`,
`C#`, and `.NET` remain identifiable; negation words survive filtering; tests
cover all listed cases.

**Depends on:** Step 0. Can run in parallel with Step 1.

---

### Step 3 — Skill extraction and normalization

**Goal:** turn raw text into a canonical skill list, then compare CV and offer
skills.

- [ ] `[A]` Build `data/skills.json` from the union of both datasets' skill
      fields plus a curated technology/business list.
- [ ] `[A]` Build `data/synonyms.json` (e.g. `ML` ↔ `machine learning`,
      `JS` ↔ `JavaScript`, `PowerBI` ↔ `Power BI`).
- [ ] `[A]` Implement extraction: exact match, alias match, fuzzy match with a
      configurable threshold.
- [ ] `[A]` Implement `shared_skills(resume, offer)` and
      `missing_skills(resume, offer)` using `must_have_skills` when available.
- [ ] `[A]` Distinguish must-have vs nice-to-have requirements.
- [ ] `[A]` Add precision/recall checks on a small hand-labeled skill sample.
- [ ] `[B]` Expose skill endpoints and persist the taxonomy/version used.

**Acceptance:** for a CV containing `Python, SQL, Power BI` and an offer
requiring `Python, SQL, dbt`, the output is
`shared=[Python, SQL]`, `missing=[dbt]`.

**Depends on:** Steps 1–2.

---

### Step 4 — Lexical baseline (TF-IDF)

**Goal:** deliver the first end-to-end matching method and a reference score.

- [ ] `[A]` Implement `services/lexical.py`:
      - fit TF-IDF on the offer corpus;
      - transform CV and offers;
      - cosine similarity;
      - return score plus top contributing terms.
- [ ] `[A]` Support n-grams (1–2) and configurable stop-word handling.
- [ ] `[A]` Persist or cache the vectorizer between runs.
- [ ] `[B]` Wire the method into the matching service behind a `method="tfidf"`
      switch.
- [ ] `[B]` Add API tests with a fixed tiny corpus.

**Acceptance:** a CV and a nearly identical offer score close to 1.0; unrelated
text scores near 0; top terms are returned; results are deterministic.

**Depends on:** Steps 2–3.

---

### Step 5 — Semantic matching (embeddings)

**Goal:** compare meaning rather than exact words, and compare against TF-IDF.

- [ ] `[A]` Load `all-MiniLM-L6-v2` once at startup (lazy singleton).
- [ ] `[A]` Embed CV and offer representations (summary/description, skills,
      experience bullets).
- [ ] `[A]` Compute cosine similarity and support batching.
- [ ] `[A]` Add a hybrid score: weighted combination of semantic, lexical, and
      structured features (skill overlap, seniority, experience gap, industry).
- [ ] `[A]` Make weights configurable and document the defaults.
- [ ] `[B]` Expose `method="embedding"` and `method="hybrid"` in the API.
- [ ] `[B]` Add model readiness/loading state to `/health` and `/methods`.
- [ ] `[A]` Record latency and memory use for a realistic batch size.

**Acceptance:** the same pair can be scored by `tfidf`, `embedding`, and
`hybrid`; the API returns component scores; the semantic model is loaded only
once per process.

**Depends on:** Steps 2–4.

---

### Step 6 — Ranking and explanations

**Goal:** produce the user-facing output: ranked offers with reasons.

- [ ] `[A]` Implement ranking over a candidate set with `top_k` and stable
      tie-breaking.
- [ ] `[A]` Implement explanation payload:
      - shared skills;
      - missing must-have skills;
      - top lexical terms;
      - representative CV/offer evidence spans.
- [ ] `[A]` Define the explanation template and keep it deterministic.
- [ ] `[B]` Persist each run and its results (`match_runs`, `match_results`).
- [ ] `[B]` Expose `/match`, `/match/rank`, and `/match/compare`.
- [ ] `[B]` Add pagination and filtering to list endpoints.

**Acceptance:** one call returns a ranked list with score, components, shared
skills, missing skills, and a short explanation; a stored run can be fetched
later by ID.

**Depends on:** Steps 3–5.

---

### Step 7 — API completion and hardening

**Goal:** make the API complete, consistent, and safe to demo.

- [ ] `[B]` Implement all endpoints from Section 4 with consistent status codes.
- [ ] `[B]` Add request IDs, structured logging, and a standard error envelope.
- [ ] `[B]` Enforce upload limits (size, extension, MIME type) and sanitize
      filenames.
- [ ] `[B]` Add CORS for the demo frontend.
- [ ] `[B]` Add pagination (`limit`, `offset`) and deterministic ordering.
- [ ] `[B]` Add OpenAPI examples and tags so `/docs` is usable.
- [ ] `[B]` Add API tests: happy path, validation error, not found, upload
      rejection, empty corpus.
- [ ] `[A+B]` Run an end-to-end test: upload CV → list offers → rank → inspect
      explanation.

**Acceptance:** the OpenAPI schema is complete; every endpoint has at least one
test; invalid input returns a documented error; no stack trace leaks to clients.

**Depends on:** Steps 0–6.

---

### Step 8 — Evaluation and annotation

**Goal:** measure quality honestly and separate human labels from dataset scores.

- [ ] `[A+B]` Define an annotation grid: relevant / partially relevant / not
      relevant, with justification fields.
- [ ] `[A+B]` Annotate the same 50–100 pairs independently, then discuss
      disagreements and record the adjudicated label.
- [ ] `[A]` Implement Recall@K, MRR, and NDCG.
- [ ] `[A]` Compare TF-IDF, embeddings, and hybrid on the same pairs.
- [ ] `[A]` Produce an error analysis: false positives, generic-word matches,
      missing-skill cases, seniority mismatches.
- [ ] `[B]` Implement evaluation runs with background execution and status
      polling.
- [ ] `[B]` Store metrics, config, dataset version, and timestamps.
- [ ] `[A+B]` Write the results section with tables and limitations.

**Acceptance:** one reproducible command produces metrics for all three methods
on the same evaluation set; human labels and dataset-provided scores are stored
separately.

**Depends on:** Steps 4–7.

---

### Step 9 — Demo interface (optional but recommended)

**Goal:** show the user flow without exposing internals.

- [ ] `[B]` Build a minimal UI: CV upload, offer list, method selector, ranked
      results, shared/missing skills, explanation panel.
- [ ] `[B]` Show loading and error states; display the method and score scale.
- [ ] `[A]` Validate that displayed explanations match the API payload.
- [ ] `[A+B]` Test the demo on 3–5 realistic CVs and offers.

**Acceptance:** a user can upload a CV, rank the seeded offers, and understand
why the top offer was chosen in under two minutes.

**Depends on:** Step 7.

---

### Step 10 — Documentation, packaging, delivery

**Goal:** make the project reproducible and presentable.

- [ ] `[B]` Add Dockerfile and `docker compose` for API + UI.
- [ ] `[B]` Update README with setup, API examples, and screenshots.
- [ ] `[A]` Document preprocessing, skill rules, scoring weights, and
      evaluation protocol.
- [ ] `[A+B]` Add a `Makefile` or task runner (`make dev`, `make test`,
      `make seed`, `make eval`).
- [ ] `[A+B]` Final review: remove secrets, scratch files, and dead notebooks.
- [ ] `[A+B]` Prepare the presentation/demo script.

**Acceptance:** a fresh machine can install, seed, test, and run the demo using
only the README.

**Depends on:** all previous steps.

---

## 4. API specification

### 4.1 Conventions

- **Base URL:** `/api/v1`
- **Content type:** `application/json` except upload/import endpoints
  (`multipart/form-data`).
- **IDs:** opaque strings (UUIDv4 or dataset IDs such as `R_000000`,
  `J_000000`).
- **Timestamps:** ISO 8601 UTC.
- **Pagination:** `?limit=20&offset=0`, response includes `total`.
- **Errors:** consistent envelope with an HTTP status code.
- **Docs:** interactive OpenAPI at `/docs`, schema at `/openapi.json`.

Error envelope:

```json
{
  "error": {
    "code": "RESUME_NOT_FOUND",
    "message": "Resume 'abc' does not exist.",
    "details": {},
    "request_id": "req_01H..."
  }
}
```

Common codes: `VALIDATION_ERROR` (422), `NOT_FOUND` (404), `CONFLICT` (409),
`UNSUPPORTED_FILE_TYPE` (415), `PAYLOAD_TOO_LARGE` (413),
`MODEL_NOT_READY` (503), `INTERNAL_ERROR` (500).

### 4.2 Endpoint summary

| # | Method | Path | Purpose | Owner | Step |
|---|---|---|---|---|---|
| 1 | GET | `/health` | Liveness, version, model readiness | B | 0 |
| 2 | GET | `/methods` | Available matching methods and status | B | 5 |
| 3 | POST | `/resumes` | Upload and parse a CV file | B | 1 |
| 4 | POST | `/resumes/text` | Create a CV from raw text | B | 1 |
| 5 | GET | `/resumes` | List CVs | B | 1 |
| 6 | GET | `/resumes/{resume_id}` | Get one CV with parsed text/skills | B | 1 |
| 7 | DELETE | `/resumes/{resume_id}` | Delete a CV and its upload | B | 7 |
| 8 | POST | `/offers` | Create an offer | B | 1 |
| 9 | POST | `/offers/import` | Bulk import offers (JSON/CSV) | B | 1 |
| 10 | GET | `/offers` | List/search offers | B | 1 |
| 11 | GET | `/offers/{offer_id}` | Get one offer | B | 1 |
| 12 | PATCH | `/offers/{offer_id}` | Update an offer | B | 7 |
| 13 | DELETE | `/offers/{offer_id}` | Delete an offer | B | 7 |
| 14 | POST | `/match` | Score a CV against selected offers | B | 6 |
| 15 | POST | `/match/rank` | Rank the whole corpus for a CV | B | 6 |
| 16 | POST | `/match/compare` | Compare methods on one CV–offer pair | B | 6 |
| 17 | GET | `/match/runs/{run_id}` | Retrieve a stored match run | B | 6 |
| 18 | POST | `/preprocess` | Inspect preprocessing output | B | 2 |
| 19 | POST | `/skills/extract` | Extract/normalize skills from text | B | 3 |
| 20 | GET | `/skills/taxonomy` | List the skill taxonomy/version | B | 3 |
| 21 | POST | `/evaluation/runs` | Start an evaluation run | B | 8 |
| 22 | GET | `/evaluation/runs/{run_id}` | Get run status/metrics | B | 8 |
| 23 | GET | `/evaluation/runs` | List evaluation runs | B | 8 |
| 24 | GET | `/evaluation/datasets` | Dataset stats and versions | B | 8 |

### 4.3 Endpoint details

#### 1. `GET /health`

```json
{
  "status": "ok",
  "version": "0.1.0",
  "models": {
    "tfidf": "ready",
    "embedding": "loading"
  },
  "database": "ok"
}
```

#### 2. `GET /methods`

```json
{
  "methods": [
    {"name": "tfidf", "status": "ready", "description": "Lexical baseline"},
    {"name": "embedding", "status": "ready", "description": "Semantic similarity"},
    {"name": "hybrid", "status": "ready", "description": "Weighted combination"}
  ]
}
```

#### 3. `POST /resumes`

`multipart/form-data`:

| Field | Type | Required | Notes |
|---|---|---|---|
| `file` | file | yes | `.pdf`, `.docx`, `.txt`; max 10 MB |
| `candidate_name` | string | no | Display label |

Response `201`:

```json
{
  "id": "r_8f14e45f",
  "candidate_name": "Jane Doe",
  "filename": "jane_doe_cv.pdf",
  "text": "Software engineer with 5 years...",
  "skills": ["Python", "SQL", "Docker"],
  "warnings": [],
  "created_at": "2026-12-03T10:15:00Z"
}
```

Errors: `415` unsupported type, `413` too large, `422` empty/unreadable text.

#### 4. `POST /resumes/text`

```json
{
  "candidate_name": "Jane Doe",
  "text": "Software engineer with 5 years of experience..."
}
```

Response `201` with the same shape as above.

#### 5. `GET /resumes?limit=20&offset=0`

```json
{
  "items": [
    {"id": "r_8f14e45f", "candidate_name": "Jane Doe", "created_at": "2026-12-03T10:15:00Z"}
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

#### 6. `GET /resumes/{resume_id}`

Returns the full résumé object, including `text` and extracted `skills`.

#### 8. `POST /offers`

```json
{
  "title": "Data Analyst",
  "description": "We are looking for a data analyst...",
  "company": "Acme",
  "location": "Paris",
  "must_have_skills": ["Python", "SQL", "dbt"],
  "nice_to_have_skills": ["Power BI"]
}
```

Response `201`:

```json
{
  "id": "o_2c4b7a11",
  "title": "Data Analyst",
  "description": "We are looking for a data analyst...",
  "company": "Acme",
  "location": "Paris",
  "must_have_skills": ["Python", "SQL", "dbt"],
  "nice_to_have_skills": ["Power BI"],
  "created_at": "2026-12-03T10:20:00Z"
}
```

#### 9. `POST /offers/import`

`multipart/form-data` with a JSON or CSV file, or `application/json` with an
array of offer objects. Response:

```json
{
  "imported": 2500,
  "skipped": 0,
  "errors": []
}
```

#### 10. `GET /offers?q=data&limit=20&offset=0`

Full-text filter on title/description; returns a paginated list.

#### 14. `POST /match`

Score a CV against an explicit set of offers.

```json
{
  "resume_id": "r_8f14e45f",
  "offer_ids": ["o_2c4b7a11", "o_91aa02cd"],
  "method": "hybrid",
  "top_k": 10,
  "include_explanation": true
}
```

Response `200`:

```json
{
  "run_id": "mr_55c1e0",
  "resume_id": "r_8f14e45f",
  "method": "hybrid",
  "results": [
    {
      "rank": 1,
      "offer_id": "o_2c4b7a11",
      "offer_title": "Data Analyst",
      "score": 0.82,
      "components": {
        "tfidf": 0.61,
        "embedding": 0.88,
        "skill_overlap": 0.75,
        "seniority": 1.0,
        "experience": 0.9
      },
      "shared_skills": ["Python", "SQL"],
      "missing_skills": ["dbt"],
      "explanation": {
        "summary": "Strong match on Python and SQL; dbt is required but not found in the CV.",
        "evidence": [
          {"source": "resume", "text": "Built dashboards with Python and SQL."},
          {"source": "offer", "text": "Requires Python, SQL, and dbt."}
        ]
      }
    }
  ]
}
```

Errors: `404` unknown résumé/offer, `422` invalid method or `top_k`,
`503` model not ready.

#### 15. `POST /match/rank`

Rank the whole stored offer corpus.

```json
{
  "resume_id": "r_8f14e45f",
  "method": "hybrid",
  "top_k": 10,
  "filters": {
    "location": "Paris",
    "seniority": "mid"
  }
}
```

Response: same shape as `/match`, with `total_candidates` added.

#### 16. `POST /match/compare`

```json
{
  "resume_id": "r_8f14e45f",
  "offer_id": "o_2c4b7a11",
  "methods": ["tfidf", "embedding", "hybrid"]
}
```

```json
{
  "resume_id": "r_8f14e45f",
  "offer_id": "o_2c4b7a11",
  "results": [
    {"method": "tfidf", "score": 0.61},
    {"method": "embedding", "score": 0.88},
    {"method": "hybrid", "score": 0.82}
  ]
}
```

#### 17. `GET /match/runs/{run_id}`

Returns the stored request, method, model versions, timestamp, and results.
`404` if the run does not exist.

#### 18. `POST /preprocess`

```json
{
  "text": "<p>Python, SQL & C++</p>",
  "language": "en",
  "options": {"lowercase": true, "remove_stopwords": true, "stem": true}
}
```

```json
{
  "original": "<p>Python, SQL & C++</p>",
  "cleaned": "python, sql & c++",
  "tokens": ["python", ",", "sql", "&", "c++"],
  "filtered": ["python", ",", "sql", "&", "c++"],
  "stems": ["python", ",", "sql", "&", "c++"],
  "urls": [],
  "warnings": []
}
```

#### 19. `POST /skills/extract`

```json
{"text": "Experience with Python, SQL, PowerBI and machine learning."}
```

```json
{
  "skills": [
    {"raw": "PowerBI", "canonical": "Power BI", "match": "alias", "confidence": 0.98},
    {"raw": "machine learning", "canonical": "Machine Learning", "match": "exact", "confidence": 1.0}
  ],
  "unknown_terms": []
}
```

#### 20. `GET /skills/taxonomy`

```json
{
  "version": "2026-12-01",
  "count": 420,
  "skills": ["Python", "SQL", "Power BI", "..."],
  "aliases": {"ML": "Machine Learning", "JS": "JavaScript"}
}
```

#### 21. `POST /evaluation/runs`

```json
{
  "dataset": "michaelozon/candidate-matching-synthetic",
  "methods": ["tfidf", "embedding", "hybrid"],
  "k": 10,
  "sample_size": 500,
  "seed": 42
}
```

Response `202`:

```json
{"run_id": "er_01H...", "status": "queued"}
```

#### 22. `GET /evaluation/runs/{run_id}`

```json
{
  "run_id": "er_01H...",
  "status": "completed",
  "dataset": "michaelozon/candidate-matching-synthetic",
  "sample_size": 500,
  "metrics": {
    "tfidf": {"recall_at_10": 0.42, "mrr": 0.31, "ndcg_at_10": 0.38},
    "embedding": {"recall_at_10": 0.67, "mrr": 0.54, "ndcg_at_10": 0.61},
    "hybrid": {"recall_at_10": 0.73, "mrr": 0.59, "ndcg_at_10": 0.68}
  },
  "started_at": "2026-12-03T10:30:00Z",
  "finished_at": "2026-12-03T10:32:10Z"
}
```

Status values: `queued`, `running`, `completed`, `failed`.

#### 23. `GET /evaluation/runs?limit=20&offset=0`

Paginated list of runs with status and key metrics.

#### 24. `GET /evaluation/datasets`

```json
{
  "datasets": [
    {
      "name": "michaelozon/candidate-matching-synthetic",
      "resumes": 10000,
      "offers": 2500,
      "match_records": 2500,
      "loaded": true
    },
    {
      "name": "batuhanmtl/job_resume_fit",
      "pairs": 2385,
      "loaded": false
    }
  ]
}
```

### 4.4 Data models (Pydantic outline)

```python
class Resume(BaseModel):
    id: str
    candidate_name: str | None
    filename: str | None
    text: str
    skills: list[str]
    warnings: list[str] = []
    created_at: datetime

class Offer(BaseModel):
    id: str
    title: str
    description: str
    company: str | None
    location: str | None
    must_have_skills: list[str] = []
    nice_to_have_skills: list[str] = []
    created_at: datetime

class MatchRequest(BaseModel):
    resume_id: str
    offer_ids: list[str] | None = None
    method: Literal["tfidf", "embedding", "hybrid"] = "hybrid"
    top_k: int = Field(default=10, ge=1, le=100)
    include_explanation: bool = True

class ScoreComponents(BaseModel):
    tfidf: float | None = None
    embedding: float | None = None
    skill_overlap: float | None = None
    seniority: float | None = None
    experience: float | None = None

class MatchResult(BaseModel):
    rank: int
    offer_id: str
    offer_title: str
    score: float
    components: ScoreComponents
    shared_skills: list[str]
    missing_skills: list[str]
    explanation: dict | None = None
```

### 4.5 Database schema

```text
resumes
  id PK, candidate_name, filename, raw_text, cleaned_text,
  skills JSON, warnings JSON, created_at

offers
  id PK, title, description, company, location,
  must_have_skills JSON, nice_to_have_skills JSON,
  cleaned_text, created_at, updated_at

match_runs
  id PK, resume_id FK, method, top_k, weights JSON,
  model_versions JSON, created_at

match_results
  id PK, run_id FK, offer_id FK, rank, score,
  components JSON, shared_skills JSON,
  missing_skills JSON, explanation JSON

evaluation_runs
  id PK, dataset, methods JSON, k, sample_size, seed,
  status, metrics JSON, error, started_at, finished_at
```

Indexes: `match_results(run_id)`, `offers(created_at)`,
`evaluation_runs(status)`. Store skill lists as JSON for SQLite simplicity; a
normalized `skills` join table can come later if filtering requires it.

---

## 5. Suggested 6-week schedule

| Week | Member A (NLP/Data) | Member B (API/Platform) | Shared milestone |
|---|---|---|---|
| 1 | Dataset loaders, validation, pair table | Repo scaffold, DB schema, health endpoint, contracts | Contracts frozen; data reproducible |
| 2 | English preprocessing, tests, skill taxonomy | Upload/parsing, resume/offer endpoints, seed command | CV upload + offer CRUD works |
| 3 | TF-IDF baseline, top terms, skill gap logic | Match service wiring, `/match`, `/preprocess`, `/skills` | First end-to-end ranking |
| 4 | Embeddings, hybrid weights, latency checks | `/match/rank`, `/match/compare`, persistence, API tests | Three methods callable |
| 5 | Evaluation metrics, error analysis | Evaluation runs, background jobs, reporting | Metrics table for 3 methods |
| 6 | Annotation adjudication, results write-up | UI, Docker, CI, OpenAPI polish | Demo + final report |

Buffer: Week 6 can absorb slip; the optional UI is the first thing to cut.

---

## 6. Definition of done

A step is done only when:

- [ ] The code is merged and reviewed by the other member.
- [ ] Unit or API tests cover the new behavior.
- [ ] The endpoint appears in `/docs` with request/response examples.
- [ ] Errors use the standard envelope and documented status codes.
- [ ] No secrets, hard-coded absolute paths, or notebook-only logic remain.
- [ ] The README or this plan is updated if behavior or contracts changed.
- [ ] The feature is demoable from a clean checkout.

## 7. Main risks and mitigations

| Risk | Mitigation |
|---|---|
| Rule-generated synthetic labels inflate scores | Keep a human-annotated subset; report both dataset-label and human-label metrics. |
| French preprocessing on English data | Fix language configuration in Step 2 before any matching work. |
| Random negatives contain true positives | Deduplicate against positives, inspect samples, report label noise. |
| Skill extraction misses variants | Alias + fuzzy matching, threshold tuning, manual precision check. |
| Embedding model too slow/heavy | Lazy singleton, batching, cache embeddings, document hardware. |
| Scope creep into a full recruitment product | Keep candidate-side framing; cut the UI before cutting evaluation. |
| Two-member integration conflicts | Freeze Pydantic contracts early; A exposes typed services, B owns routers. |
