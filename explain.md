# How the CV–Offer Matching System Works

## The short version

When a user uploads a CV, the system does **two separate things**:

1. **Upload phase** — turn the PDF/DOCX/TXT into a clean, structured candidate document: text, skills, years of experience, seniority, warnings, and a database record.
2. **Matching phase** — when the UI asks for matches, compare that candidate document against every job offer and produce a ranked list with a 0–1 relevance score and an explanation.

The upload itself does **not** calculate scores. The UI uploads the CV, then calls the matching endpoint.

---

# 1. Upload phase: `POST /api/v1/resumes`

The browser sends a `multipart/form-data` request containing the file. Under the hood:

### Step 1 — Request validation

- FastAPI receives the upload.
- The filename is reduced to its basename, so paths like `../../something.pdf` cannot escape the upload directory.
- The file is rejected if:
  - it is empty → `422`
  - it is larger than the configured limit (10 MB by default) → `413`
  - the extension is not `.pdf`, `.docx`, `.txt`, or `.md` → `415`

### Step 2 — File to plain text

The parser chooses the right reader:

| File type | Technology            | What happens                                                                       |
| --------- | --------------------- | ---------------------------------------------------------------------------------- |
| PDF       | `pypdf`               | Reads each page and extracts text. Encrypted or unreadable pages produce warnings. |
| DOCX      | `python-docx`         | Reads paragraphs and table cells.                                                  |
| TXT / MD  | Python UTF-8 decoding | Invalid characters are replaced and a warning is added.                            |

The extracted text is cleaned of null bytes. If no readable text remains, the API returns `422`.

The parser then tries to infer two metadata fields:

- **Years of experience** — regexes such as `5 years of experience` or `experience: 5 years`; the maximum plausible value is kept.
- **Seniority** — keyword detection (`senior`, `lead`, `principal`, `staff`, `mid`, `junior`, `intern`), with a fallback based on years:
  - ≥ 6 years → `senior`
  - ≥ 2 years → `mid`
  - otherwise → `junior`

### Step 3 — Text preprocessing

The CV text goes through `Preprocessor.process()`:

- HTML is stripped with BeautifulSoup.
- URLs are detected and replaced with `__url__`.
- Unicode is normalized to NFC.
- Curly apostrophes are normalized.
- Whitespace is collapsed.
- Text is lowercased.
- Emoji and repeated `!!` are converted into signal tokens such as `__enthusiasm__` or `__intensity__`.
- A technology-aware regex tokenizer keeps names like `C++`, `C#`, `.NET`, `Node.js`, `scikit-learn`, and version numbers in one piece.
- Stopwords are removed for English or French.
- Negations such as `not`, `never`, `pas`, `jamais` are deliberately preserved.
- Snowball stemming is applied to alphabetic tokens for English or French.

The system keeps two representations:

- `cleaned` text — normalized text stored for matching.
- analysis fields — tokens, filtered tokens, stems, URLs, warnings, used for inspection and the `/preprocess` endpoint.

### Step 4 — Skill extraction

The CV is scanned against a **183-skill taxonomy** stored in `skills.json`.

- Each skill has a canonical name and aliases.
- Matching uses a longest-first regex with word boundaries, so `machine learning` wins over `learning` and `power bi` wins over `bi`.
- Fuzzy matching uses Python’s `SequenceMatcher` with a default threshold of `0.88`.
- Results are deduplicated and canonicalized.

Example: `sklearn`, `scikit learn`, and `scikit-learn` all become `scikit-learn`.

### Step 5 — Persistence

The candidate is written to SQLite through SQLAlchemy:

- `raw_text`
- `cleaned_text`
- `skills` as JSON
- `warnings` as JSON
- `years_experience`
- `seniority`
- `industry` (currently left empty for CVs)
- `created_at`
- generated ID such as `r_...`

The original file is stored at:

```text
data/uploads/<resume_id>/<filename>
```

The API returns the candidate record, including the detected skills and metadata.

---

# 2. Matching phase: `POST /api/v1/match` or `/match/rank`

The demo UI uploads the CV, then calls `POST /api/v1/match/rank`.

### Step 1 — Load candidate and offers

- The resume is loaded from SQLite.
- All offers are loaded, or only the selected `offer_ids`.
- For `/match/rank`, SQL filters can be applied first:
  - location
  - seniority
  - industry

The ORM rows are converted into lightweight domain objects:

- `ResumeDocument`
- `OfferDocument`

### Step 2 — Prepare offer text

Each offer has:

- title
- description
- must-have skills
- nice-to-have skills
- seniority
- minimum years of experience
- industry
- location

The offer’s cleaned text is built from:

```text
title + description + must-have skills
```

If must-have skills are not supplied when the offer is created, they are extracted automatically from the description.

### Step 3 — Compute three families of signals

#### A. TF-IDF lexical score

Implemented in pure Python, without scikit-learn.

- Tokens are unigrams and bigrams.
- The tokenizer preserves technology names.
- TF-IDF is fitted on the candidate offers plus the CV as the query.
- IDF smoothing:

```text
idf(t) = ln((1 + N) / (1 + df(t))) + 1
```

- Term frequency uses sublinear scaling:

```text
tf_weight = 1 + ln(count)
```

- Vectors are L2-normalized.
- The score is cosine similarity.
- The same pass also returns the top overlapping terms, used in the explanation.

#### B. Embedding / semantic score

If `sentence-transformers` and the model are available:

- Model: `sentence-transformers/all-MiniLM-L6-v2`
- Embeddings are encoded with normalization.
- Score is cosine similarity.

If the package/model is unavailable, which is common offline:

- A pure-Python hashing vectorizer is used.
- Unigrams and bigrams are hashed with CRC32 into 4096 dimensions.
- Counts are L2-normalized.
- Score is cosine similarity.

The fallback is deterministic and reported honestly as `embedding: fallback` in `/health` and `/methods`. It is **not** a neural embedding model.

#### C. Structured skill and metadata score

For hybrid mode:

- **Skill overlap**
  - Required skills are the offer’s must-have skills; if none exist, nice-to-have skills are used.
  - `skill_overlap = shared required skills / required skills`
- **Seniority**
  - Levels: intern/junior/entry = 0, mid/intermediate = 1, senior/lead/principal/staff = 2
  - `seniority = 1 - |CV level - offer level| / 2`
- **Experience**
  - `experience = min(1, CV years / offer minimum years)`
  - If the offer requires 0 years, score is `1.0`.
- **Industry**
  - `1.0` if exact match, `0.0` otherwise.
  - Default weight is `0.00`, so it currently has no effect unless weights are changed.

### Step 4 — Combine the signals

Default hybrid weights:

```text
embedding      0.30
tfidf          0.25
skill_overlap  0.35
seniority      0.05
experience     0.05
industry       0.00
```

The hybrid formula is:

```text
score =
  (0.30 * embedding
 + 0.25 * tfidf
 + 0.35 * skill_overlap
 + 0.05 * seniority
 + 0.05 * experience
 + 0.00 * industry)
 /
  sum of weights of components that are available
```

If a component is missing, it is dropped and the remaining weights are renormalized. This avoids punishing a candidate simply because, for example, the offer has no minimum-years value.

For the standalone methods:

- `method=tfidf` → final score is the TF-IDF score.
- `method=embedding` → final score is the embedding score.
- `method=hybrid` → final score is the weighted combination above.

### Step 5 — Rank and explain

Results are sorted by descending score. Ties are broken by `offer_id`.

For each offer, the API returns:

- `rank`
- `offer_id`
- `offer_title`
- `score`
- `components` — the individual TF-IDF, embedding, skill, seniority, and experience values
- `shared_skills`
- `missing_skills`
- `explanation`

The explanation is deterministic, not generated by an LLM:

- A summary is built from shared and missing skills.
- The best matching CV sentence is selected by keyword overlap with the offer.
- The best matching offer sentence is selected by keyword overlap with the CV.
- The top TF-IDF overlapping terms are included.

### Step 6 — Persist the run

The system stores:

- `MatchRun`: resume ID, method, top_k, weights, model versions, timestamp.
- `MatchResult`: one row per offer with rank, score, components, shared/missing skills, and explanation.

This means a previous ranking can be retrieved later with:

```text
GET /api/v1/match/runs/{run_id}
```

---

# 3. What the final score means

The score is a **relative ranking score between 0 and 1**, not a calibrated probability that the candidate will be hired.

It is best interpreted together with the component breakdown:

```text
tfidf           → how similar the wording is
embedding       → how similar the meaning is
skill_overlap   → how many required skills are present
seniority       → how close the seniority levels are
experience      → whether the candidate meets the minimum years
```

A high score with low `skill_overlap` means the CV reads similarly to the offer but may still be missing explicit required skills. That is exactly the kind of gap the explanation is designed to expose.

---

# 4. Evaluation process

Evaluation measures whether the ranking methods actually put relevant offers near the top.

### Datasets

**Bundled dataset** — used by default:

- 8 CVs
- 12 offers
- 13 hand-checked relevant CV–offer pairs
- Ground truth: a mapping `resume_id → set of relevant offer_ids`

**Optional synthetic dataset**:

- `michaelozon/candidate-matching-synthetic`
- 10,000 resumes, 2,500 offers, 2,500 match records, 75,000 pairs
- Requires pandas, pyarrow, and network access to Hugging Face

**`job_resume_fit`** is intentionally not used for ranking evaluation because it has no verified human relevance labels.

### Procedure

For each method (`tfidf`, `embedding`, `hybrid`):

1. For every resume that has at least one relevant offer:
   - Rank all offers with that method.
   - Keep the top `k`, default `k = 10`.
   - Disable explanations for speed.
2. Compare the predicted ranked list against the ground-truth relevant set.
3. Compute the metrics.
4. Average the metrics across all evaluated resumes.

### Metrics

**Recall@K**

```text
Recall@K = |top K ∩ relevant| / |relevant|
```

How much of the known relevant set appears in the top K.

**MRR — Mean Reciprocal Rank**

```text
MRR = 1 / rank of the first relevant result
```

If the first relevant offer is rank 1, MRR is `1.0`. If it is rank 4, MRR is `0.25`. If no relevant offer appears in the returned list, MRR is `0`.

**NDCG@K — Normalized Discounted Cumulative Gain**

Binary relevance version:

```text
DCG@K   = sum over positions i of 1 / log2(i + 1), only for relevant hits
IDCG@K  = same sum for the ideal ranking
NDCG@K  = DCG@K / IDCG@K
```

This rewards relevant offers appearing near the top, not just somewhere in the list.

### How evaluation is exposed

```text
POST /api/v1/evaluation/runs
GET  /api/v1/evaluation/runs
GET  /api/v1/evaluation/runs/{run_id}
GET  /api/v1/evaluation/datasets
```

The POST returns `202 Accepted` with a queued run. A FastAPI `BackgroundTask` executes it and updates:

- `queued`
- `running`
- `completed` or `failed`
- metrics JSON
- error message
- start/finish timestamps

The evaluation uses the **same `MatchEngine`** as production matching, so the metrics measure the real ranking logic.

### Current bundled results

| Method             | Recall@10 | MRR   | NDCG@10 |
| ------------------ | ---------:| -----:| -------:|
| TF-IDF             | 1.000     | 1.000 | 0.943   |
| Embedding fallback | 0.938     | 1.000 | 0.895   |
| Hybrid             | 0.938     | 1.000 | 0.926   |

These numbers come from a tiny curated demo set. They are useful for checking that the pipeline works, not for claiming state-of-the-art performance.

---

# 5. Techniques and technologies used

| Layer                     | Technology / technique                                               | Role                                                       |
| ------------------------- | -------------------------------------------------------------------- | ---------------------------------------------------------- |
| API                       | FastAPI, Starlette, Uvicorn                                          | REST API, async upload, OpenAPI docs                       |
| Validation                | Pydantic v2, pydantic-settings                                       | Request/response models, environment configuration         |
| Database                  | SQLAlchemy 2, SQLite                                                 | Resumes, offers, match runs, evaluation runs               |
| Storage                   | JSON columns + local filesystem                                      | Skills, warnings, components, explanations, uploaded files |
| PDF parsing               | `pypdf`                                                              | Text extraction from PDFs                                  |
| DOCX parsing              | `python-docx`                                                        | Paragraphs and table text                                  |
| HTML cleaning             | BeautifulSoup                                                        | Strip HTML from text                                       |
| Tokenization              | Custom regex                                                         | Preserve technical names and versions                      |
| Normalization             | Unicode NFC, lowercase, whitespace cleanup                           | Consistent text representation                             |
| Multilingual NLP          | English/French stopwords, negation lists, Snowball stemmers          | Preprocessing                                              |
| Lexical scoring           | Pure-Python TF-IDF, unigrams + bigrams, cosine similarity            | Wording similarity                                         |
| Semantic scoring          | SentenceTransformers `all-MiniLM-L6-v2`, optional                    | Meaning similarity                                         |
| Offline semantic fallback | CRC32 hashing vectorizer, 4096 dimensions                            | Deterministic no-network scoring                           |
| Skill extraction          | 183-skill taxonomy, aliases, regex, `SequenceMatcher` fuzzy matching | Structured skill detection                                 |
| Metadata inference        | Regex + keyword rules                                                | Years of experience, seniority                             |
| Ranking                   | Weighted hybrid scoring, component renormalization                   | Final relevance score                                      |
| Explainability            | Keyword overlap, best-sentence selection, top TF-IDF terms           | Human-readable reasons                                     |
| Evaluation                | Recall@K, MRR, NDCG@K                                                | Ranking quality measurement                                |
| Background jobs           | FastAPI `BackgroundTasks`                                            | Async evaluation runs                                      |
| Testing                   | pytest, httpx/TestClient                                             | API and unit tests                                         |
| Code quality              | Ruff                                                                 | Linting and formatting                                     |
| UI                        | HTML, CSS, JavaScript                                                | Upload, matching, evaluation demo                          |
| Deployment                | Docker, Docker Compose, Makefile, `.env`                             | Local/container operation                                  |

The system does **not** use an LLM, does not train a model, and does not require a vector database. It is a deterministic, explainable matching pipeline built from lexical similarity, optional sentence embeddings, a skill taxonomy, and rule-based metadata scoring.
