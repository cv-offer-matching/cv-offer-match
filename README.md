# CV–Offer Match

An explainable NLP system that matches a résumé (CV) against job offers. It
scores relevance, lists shared and missing skills, and shows the textual
evidence behind each result. The project includes a modular FastAPI backend, a
TF-IDF baseline, an embedding-based method with an offline fallback, a hybrid
ranker, an evaluation harness, a SQLite store, tests, Docker packaging, and a
small built-in web UI.

> **Status:** working MVP. All 32 automated tests pass and Ruff reports no
> lint errors. The neural embedding model is optional; without it the API uses a
> deterministic hashing fallback and reports that state honestly.
>
> **Compliance matrix:** see
> [`docs/CAHIER_DES_CHARGES.md`](docs/CAHIER_DES_CHARGES.md) for the requirement
> mapping against the team report (`Modele_Compte_Rendu_Equipe.docx`).

---

## Table of contents

1. [Features](#features)
2. [Quick start](#quick-start)
3. [Demo UI](#demo-ui)
4. [Architecture](#architecture)
5. [Project tree](#project-tree)
6. [API](#api)
7. [Matching methods and scoring](#matching-methods-and-scoring)
8. [Datasets and demo corpus](#datasets-and-demo-corpus)
9. [Evaluation](#evaluation)
10. [Configuration](#configuration)
11. [Tests and quality](#tests-and-quality)
12. [Limitations](#limitations)
13. [Team and references](#team-and-references)

---

## Features

- **CV input:** PDF, DOCX, TXT/MD upload, or raw text.
- **Offer management:** create, list, search, update, delete, and bulk import
  offers from JSON/CSV.
- **Preprocessing:** HTML cleaning, URL replacement, Unicode normalization,
  emoji/intensity markers, English/French stop words, negation preservation,
  technology-aware tokenization (`C++`, `C#`, `.NET`, `Node.js`,
  `scikit-learn`), and stemming.
- **Skill analysis:** 183-skill taxonomy with aliases and fuzzy matching;
  shared skills, missing must-have skills, and nice-to-have skills.
- **Three matching methods:**
  - `tfidf` — lexical baseline;
  - `embedding` — sentence-transformers when available, hashing fallback
    otherwise;
  - `hybrid` — weighted text, skill, seniority, and experience score.
- **Ranking:** rank the whole corpus, a selected set of offers, or compare all
  methods on one pair.
- **Explanations:** summary, shared/missing skills, top terms, and evidence
  sentences from both documents.
- **Persistence:** resumes, offers, match runs/results, and evaluation runs.
- **Evaluation:** Precision@K, Recall@K, MRR, and NDCG@K on the Michaelozon
  synthetic dataset with balanced role-family candidate pools, reconstructed
  rule labels, a deterministic random baseline, and per-industry breakdowns.
- **Demo UI:** served at `/` with no frontend build step.
- **Operations:** OpenAPI docs, standard error envelope, health/method
  endpoints, Docker, Makefile, tests, and Ruff.

---

## Quick start

### Local (offline-friendly)

The project is designed to run without downloading packages. `make install`
creates a virtual environment with access to the system packages and installs
the project without build isolation:

```bash
make install
make dev
```

Equivalent manual commands:

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e . --no-build-isolation --no-deps
PYTHONPATH=src python -m uvicorn cv_match.main:app --reload --port 8000
```

If you have network access and want the full development toolchain:

```bash
make install-online
# or
pip install -e ".[dev]"
```

Optional extras:

```bash
# Real neural embeddings
pip install -e ".[semantic]"

# Loading the public Hugging Face datasets for evaluation
pip install -e ".[datasets]"
```

Run the API:

```bash
make dev
# or, with the environment already installed:
PYTHONPATH=src python -m uvicorn cv_match.main:app --reload --port 8000
```

> **Offline install note:** a plain `pip install -e ".[dev]"` asks pip to build
> in an isolated environment, which downloads `setuptools`. On a machine with no
> network this fails before the project is installed. Use
> `--no-build-isolation` (or `make install`) instead. `make dev` also falls back
> to the system Python and sets `PYTHONPATH=src`, so it works even if the
> editable install is unavailable.

Open:

- Demo UI: <http://127.0.0.1:8000/>
- OpenAPI docs: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/api/v1/health>

The database is created automatically and seeded with a deterministic
Michaelozon subset (24 résumés and 300 offers, seed 42) on first start
(`CV_MATCH_AUTO_SEED=true`). A seed-version marker automatically refreshes
legacy seeded rows while preserving user-created rows; interrupted evaluation
runs are marked failed on restart.

### Seed manually

```bash
python -m cv_match.cli seed
python -m cv_match.cli seed --force
```

### Docker

```bash
docker compose up --build
```

The API is exposed on <http://localhost:8000>. Data is stored in the
`cv_match_data` volume.

### Run the tests

```bash
make test
make lint
# or
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests
```

---

## Demo UI

The built-in page at `/` provides:

1. Paste or upload a CV.
2. Choose `hybrid`, `tfidf`, or `embedding`.
3. Rank all offers.
4. Inspect score components, shared/missing skills, and evidence.
5. Add offers to the corpus.
6. Choose the candidate-pool strategy, run an evaluation, and view Precision@5,
   Recall@K, MRR, NDCG@K, pool metadata, and random baseline.

It is intentionally dependency-free (plain HTML/CSS/JS) and calls the public
API only.

---

## Architecture

```mermaid
flowchart TD
    UI["Demo UI / HTTP client"] --> API["FastAPI routers<br/>/api/v1"]
    API --> SVC["Service layer"]
    SVC --> PRE["Preprocessing"]
    SVC --> SK["Skill extraction<br/>taxonomy + aliases"]
    SVC --> LEX["TF-IDF baseline"]
    SVC --> SEM["Embeddings<br/>sentence-transformers or fallback"]
    SVC --> RANK["Hybrid ranking<br/>+ explanations"]
    SVC --> EVAL["Evaluation<br/>Precision / Recall / MRR / NDCG"]
    API --> DB["SQLite + SQLAlchemy"]
    API --> FILES["Uploaded files<br/>data/uploads"]
    EVAL --> DS["Michaelozon synthetic dataset"]
```

### Layers

| Layer | Responsibility | Main files |
|---|---|---|
| HTTP | Validation, status codes, pagination, error envelope | `api/routes/*.py`, `errors.py`, `schemas.py` |
| Composition | Build and share services | `container.py`, `main.py`, `dependencies.py` |
| NLP services | Preprocess, extract skills, score, explain | `services/preprocessing.py`, `skills.py`, `lexical.py`, `semantic.py`, `ranking.py`, `explanations.py` |
| Data | ORM models, sessions, migrations via `create_all` | `models.py`, `db.py` |
| Evaluation | Dataset loading and metrics | `services/datasets.py`, `evaluation.py`, `metrics.py` |
| Demo | Static single-page client | `static/index.html`, `app.js`, `style.css` |

The HTTP layer contains no NLP logic. Routers call typed service functions, and
the `AppContainer` is the single composition root. This keeps the NLP core
testable without HTTP and the API testable with an isolated database.

### Request flow for a ranking call

```text
POST /api/v1/match/rank
  → validate RankRequest
  → load Resume and Offer rows
  → convert to ResumeDocument / OfferDocument
  → preprocess text (already stored cleaned)
  → TF-IDF and/or embeddings
  → compute skill overlap, seniority, experience, industry
  → weighted hybrid score
  → sort, take top_k
  → build explanations
  → persist MatchRun + MatchResults
  → return JSON
```

---

## Project tree

```text
cv-offer-match/
├── README.md
├── LICENSE
├── TODO.md                          # original step-by-step plan
├── Datasets.md                      # dataset fact sheets
├── docs/
│   └── CAHIER_DES_CHARGES.md        # requirement → implementation matrix
├── pyproject.toml                   # package, dependencies, pytest, ruff
├── requirements.txt
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── src/
│   └── cv_match/
│       ├── main.py                  # FastAPI app factory + lifespan
│       ├── config.py                # CV_MATCH_* settings
│       ├── container.py             # service composition root
│       ├── db.py                    # engine, sessions, SQLite pragmas
│       ├── models.py                # resumes, offers, runs, results
│       ├── schemas.py               # Pydantic contracts
│       ├── errors.py                # standard error envelope
│       ├── dependencies.py          # DB/container dependencies
│       ├── cli.py                   # seed / serve commands
│       ├── api/
│       │   ├── helpers.py
│       │   └── routes/
│       │       ├── health.py
│       │       ├── resumes.py
│       │       ├── offers.py
│       │       ├── matching.py
│       │       ├── skills.py
│       │       └── evaluation.py
│       ├── services/
│       │   ├── parsing.py           # PDF/DOCX/TXT extraction
│       │   ├── preprocessing.py     # trace-oriented text pipeline
│       │   ├── skills.py            # taxonomy, aliases, gaps
│       │   ├── lexical.py           # TF-IDF + cosine
│       │   ├── semantic.py          # embeddings + offline fallback
│       │   ├── ranking.py           # scoring + ranking
│       │   ├── explanations.py      # evidence and summaries
│       │   ├── datasets.py          # Michaelozon loader
│       │   ├── metrics.py           # Precision@K, Recall@K, MRR, NDCG@K
│       │   ├── evaluation.py        # balanced pools, rule labels, breakdowns
│       │   ├── seeding.py           # versioned Michaelozon subset seeding
│       │   └── documents.py         # internal dataclasses
│       ├── data/
│       │   ├── skills.json          # 183-skill taxonomy
│       │   └── michaelozon/         # bundled resumes/jobs/matches Parquet files
│       └── static/
│           ├── index.html
│           ├── app.js
│           └── style.css
├── tests/
│   ├── conftest.py
│   ├── api/test_api.py
│   └── unit/
│       ├── test_preprocessing.py
│       ├── test_skills.py
│       ├── test_lexical.py
│       ├── test_semantic.py
│       ├── test_metrics.py
│       └── test_seed_and_evaluation.py
├── data/
│   └── uploads/                     # runtime uploads (gitignored)
├── Media/
│   └── ponderation_chart.png        # dataset selection chart
├── cv_offer_match_job-resume-fit.ipynb
├── cv_offer_match_michaelozon_candidate-matching-synthetic.ipynb
├── Test_Preprocessing_CV.ipynb
├── test_preprocessing_dataset.py    # legacy prototype, kept for reference
├── messages_prepares_cv.json        # legacy preprocessing artifact
└── Modele_Compte_Rendu_Equipe.docx  # original team report
```

The notebooks and the legacy script document the exploration phase. The
production code lives under `src/cv_match/`.

---

## API

Base URL: `/api/v1`. Interactive docs: `/docs`.

### Endpoint summary

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness, version, model readiness |
| GET | `/methods` | Available matching methods and status |
| POST | `/resumes` | Upload and parse a CV (`multipart/form-data`) |
| POST | `/resumes/text` | Create a CV from raw text |
| GET | `/resumes` | List CVs (`limit`, `offset`) |
| GET | `/resumes/{resume_id}` | Get one CV |
| DELETE | `/resumes/{resume_id}` | Delete a CV and its upload |
| POST | `/offers` | Create an offer |
| POST | `/offers/import` | Bulk import offers (JSON body or JSON/CSV file) |
| GET | `/offers` | List/search offers (`q`, `limit`, `offset`) |
| GET | `/offers/{offer_id}` | Get one offer |
| PATCH | `/offers/{offer_id}` | Update an offer |
| DELETE | `/offers/{offer_id}` | Delete an offer |
| POST | `/match` | Score a CV against selected offers |
| POST | `/match/rank` | Rank the corpus for a CV, with optional filters |
| POST | `/match/compare` | Compare methods on one CV–offer pair |
| GET | `/match/runs/{run_id}` | Retrieve a stored match run |
| POST | `/preprocess` | Inspect the preprocessing trace |
| POST | `/skills/extract` | Extract and normalize skills |
| GET | `/skills/taxonomy` | List skills and aliases |
| POST | `/evaluation/runs` | Start an evaluation run |
| GET | `/evaluation/runs/{run_id}` | Get evaluation status/metrics |
| GET | `/evaluation/runs` | List evaluation runs |
| GET | `/evaluation/datasets` | Dataset metadata and availability |

### Examples

Create a CV from text:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/resumes/text \
  -H "Content-Type: application/json" \
  -d '{
    "candidate_name": "Jane Doe",
    "text": "Data Analyst with 3 years of experience. Python, SQL, Pandas, Power BI."
  }'
```

Upload a CV:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/resumes \
  -F "file=@cv.pdf" \
  -F "candidate_name=Jane Doe"
```

Rank offers:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/match/rank \
  -H "Content-Type: application/json" \
  -d '{
    "resume_id": "r_...",
    "method": "hybrid",
    "top_k": 10,
    "include_explanation": true,
    "filters": {"location": "Paris"}
  }'
```

Response shape:

```json
{
  "run_id": "mr_...",
  "resume_id": "r_...",
  "method": "hybrid",
  "total_candidates": 12,
  "results": [
    {
      "rank": 1,
      "offer_id": "o_sample_001",
      "offer_title": "Data Analyst",
      "score": 0.55,
      "components": {
        "tfidf": 0.16,
        "embedding": 0.25,
        "skill_overlap": 0.75,
        "seniority": 1.0,
        "experience": 1.0,
        "industry": null
      },
      "shared_skills": ["Python", "SQL", "Power BI", "Pandas"],
      "missing_skills": ["dbt"],
      "explanation": {
        "summary": "Matches on Python, SQL, Power BI, Pandas. Required skill(s) not found in the CV: dbt.",
        "evidence": [
          {"source": "resume", "text": "Python SQL Pandas Power BI."},
          {"source": "offer", "text": "You will write SQL queries..."}
        ],
        "top_terms": ["data", "analyst", "power", "pandas", "sql"]
      }
    }
  ],
  "created_at": "2026-12-03T10:15:00Z"
}
```

Error envelope:

```json
{
  "error": {
    "code": "RESUME_NOT_FOUND",
    "message": "Resume 'r_x' does not exist.",
    "details": {},
    "request_id": "req_..."
  }
}
```

Common codes: `VALIDATION_ERROR` (422), `NOT_FOUND` (404),
`UNSUPPORTED_FILE_TYPE` (415), `PAYLOAD_TOO_LARGE` (413),
`NO_OFFERS` (404), `INTERNAL_ERROR` (500).

---

## Matching methods and scoring

### TF-IDF baseline

`services/lexical.py` implements TF-IDF directly in Python, without
scikit-learn. It fits on the candidate offers plus the CV, uses unigrams and
bigrams with a technology-friendly token pattern, and returns cosine scores,
query terms, and the top overlapping terms per offer. The score is
deterministic and works fully offline.

### Embeddings

`services/semantic.py` lazily loads
`sentence-transformers/all-MiniLM-L6-v2` when available. If the package or
model is missing, it falls back to a pure-Python hashing vectorizer with
normalized vectors. The fallback is deterministic and keeps the API usable
offline; it is not claimed to be a neural model. `/health` and `/methods` expose
`embedding: ready | lazy | fallback`.

### Hybrid score

Default weights in `services/ranking.py`:

| Component | Weight | Meaning |
|---|---|---|
| `embedding` | 0.30 | Semantic text similarity |
| `tfidf` | 0.25 | Lexical text similarity |
| `skill_overlap` | 0.35 | Share of required skills present in the CV |
| `seniority` | 0.05 | Closeness of CV and offer seniority |
| `experience` | 0.05 | CV years vs. offer minimum |
| `industry` | 0.00 | Exact industry match (available but off by default) |

Components that cannot be computed (for example, an offer without a minimum
experience) are omitted and the remaining weights are renormalized. Results
include every component and are sorted by score, then offer ID for stable ties.

### Skill extraction

The taxonomy (`data/skills.json`) contains 183 canonical skills with aliases.
Matching is case-insensitive and boundary-aware, so `Java` does not match
`JavaScript`, and `C++`, `C#`, `.NET`, and `Node.js` are handled explicitly.
Fuzzy matching uses `difflib` with a configurable threshold (default `0.88`).

### Explanations

For each pair, the system produces:

- a deterministic summary of shared and missing skills;
- up to one evidence sentence from the CV and one from the offer, selected by
  keyword overlap;
- the top TF-IDF terms shared by the CV and the offer.

---

## Dataset: `michaelozon/candidate-matching-synthetic`

The project uses only the Michaelozon synthetic dataset.

- 10,000 synthetic résumés, 2,500 offers, 2,500 match records.
- 75,000 positive pairs after exploding `relevant_resume_ids`.
- 24 roles, 10 industries, junior/mid/senior levels.
- MIT license.
- Local Parquet files are bundled under `src/cv_match/data/michaelozon/`
  (`resumes.parquet`, `jobs.parquet`, `matches.parquet`) and used when present;
  otherwise the loader downloads them from Hugging Face.
- On startup, SQLite is seeded with a deterministic Michaelozon subset
  (24 résumés and 300 offers, seed 42) for the matching demo. A seed version
  marker triggers an automatic refresh of legacy seeded rows while preserving
  user-created rows; interrupted evaluation runs are marked failed on restart.
- Evaluation uses the reconstructed Michaelozon rule (must-have skill coverage
  >= 0.60) over **role-family candidate pools** by default. The original
  sampled `matches` relation is kept as a secondary `sampled_match_metrics`
  view, because it contains only a sample of rule-eligible pairs. These labels
  are **synthetic rule labels**, not human judgments.
- No `job_resume_fit` data or hand-made evaluation labels are used.

## Evaluation

Metrics are implemented in `services/metrics.py`:

- **Precision@K** — known rule-positive offers in top K divided by K.
- **Recall@K** — share of rule-positive offers found in top K.
- **MRR** — mean reciprocal rank of the first rule-positive offer.
- **NDCG@K** — binary-relevance ranking quality.
- **Random baseline** — deterministic random ordering on the same pools.
- **Per-industry breakdown** and per-method `methods_by_k` results.

Evaluation strategy:

- Default candidate pool: **`role_family`** — a balanced pool of up to 10
  rule-positive offers and up to 90 below-threshold distractors (100 offers/CV
  by default), preferring the CV's role family.
- Optional `pool_strategy: "global"` gives a global stress test over all selected
  offers.
- Primary labels reconstruct the source rule (`must_have` skill coverage >= 0.60)
  within the candidate pool, so unlisted rule-eligible offers are not wrongly
  treated as negatives. The sampled `matches` labels are reported separately.
- `max_offers_per_resume` (default 100) controls the balanced pool size.
- All methods use identical pools; pool fingerprint, pool sizes, rule-positive /
  rule-negative counts, sampled-match positives, and label handling are returned.
- Unjudged/human relevance remains distinct: rule negatives are synthetic
  proxies, never claimed as human-confirmed negatives.

Run an evaluation:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/evaluation/runs \
  -H "Content-Type: application/json" \
  -d '{
    "dataset": "michaelozon/candidate-matching-synthetic",
    "methods": ["tfidf", "embedding", "hybrid"],
    "k": 10,
    "sample_size": 200,
    "seed": 42,
    "pool_strategy": "role_family"
  }'
```

The endpoint returns `202` with a run ID; poll
`GET /api/v1/evaluation/runs/{run_id}` until `status` is `completed` or
`failed`. The UI Evaluation section lets you choose the dataset and strategy,
displays Precision@5 / Recall@K / MRR / NDCG@K with pool and random-baseline
information, and clears stale results when selection changes.

---

## Configuration

All settings use the `CV_MATCH_` prefix and can be provided through environment
variables or `.env` (see `.env.example`).

| Variable | Default | Purpose |
|---|---|---|
| `CV_MATCH_DATABASE_URL` | `sqlite:///data/app.db` | SQLAlchemy URL |
| `CV_MATCH_UPLOAD_DIR` | `data/uploads` | Upload storage |
| `CV_MATCH_MAX_UPLOAD_MB` | `10` | Upload size limit |
| `CV_MATCH_AUTO_SEED` | `true` | Seed demo data on empty DB |
| `CV_MATCH_EMBEDDING_ENABLED` | `true` | Try sentence-transformers |
| `CV_MATCH_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Model name |
| `CV_MATCH_SKILL_FUZZY_THRESHOLD` | `0.88` | Fuzzy skill threshold |
| `CV_MATCH_CORS_ORIGINS` | `*` | Comma-separated origins |

---

## Tests and quality

Current verification:

```text
36 passed
Ruff: All checks passed!
```

Coverage includes:

- preprocessing: HTML, URLs, technology names, negation, numbers/dates,
  emojis, French mode;
- skills: aliases, `C++` vs `C#`, shared/missing, fuzzy typo;
- lexical: identical vs unrelated, empty inputs, technology tokens;
- semantic: deterministic fallback and bounds;
- metrics: Precision@K, Recall@K, MRR, NDCG@K, random baseline, candidate pools;
- API: health, versioned seeded corpus, resume creation/upload, DOCX, unsupported file,
  offer CRUD/import, matching, ranking, run retrieval, comparison, filters,
  preprocessing, skill extraction, taxonomy, evaluation strategies/metrics,
  label semantics, error envelopes, cascade deletion;
- seed refresh: legacy seeded rows removed while custom rows survive, idempotency,
  and interrupted evaluation recovery.

Run:

```bash
make test
make lint
```

---

## Limitations

- Michaelozon evaluation uses a sampled subset (default 200 resumes) with
  balanced role-family candidate pools and reconstructed synthetic rule labels;
  no human relevance annotations are included, so these metrics measure alignment
  with the dataset rule rather than real recruiter/human judgment.
- The neural embedding model is optional; the fallback is lexical hashing, not
  a semantic model.
- Synthetic relevance labels are rule-generated; human annotation is still
  needed.
- The UI is a demo: no authentication, multi-user isolation, or rate limiting.
- Scanned PDFs require OCR, which is not included.
- Database migrations use `create_all`; a migration tool should be added before
  production deployment.
- The legacy notebooks and `test_preprocessing_dataset.py` remain for project
  history and are not part of the runtime.

---

## Team and references

- **Program:** 5IASD G2, Team 16
- **Members:** Alae Moussa Laachiri & Naoufal El Ouahabi
- **Repository:** <https://github.com/cv-offer-matching/cv-offer-match>
- **Original report:** [`Modele_Compte_Rendu_Equipe.docx`](Modele_Compte_Rendu_Equipe.docx)
- **Compliance matrix:** [`docs/CAHIER_DES_CHARGES.md`](docs/CAHIER_DES_CHARGES.md)

References:

- Candidate Matching Synthetic Dataset:
  <https://huggingface.co/datasets/michaelozon/candidate-matching-synthetic>
- Contextual CV–job matching paper:
  <https://aclanthology.org/2020.emnlp-main.679/>
- Dataset notes: [`Datasets.md`](Datasets.md)
