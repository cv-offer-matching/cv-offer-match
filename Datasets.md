# Dataset — Michaelozon candidate matching synthetic

The project uses `michaelozon/candidate-matching-synthetic` as its only dataset.

- Source: https://huggingface.co/datasets/michaelozon/candidate-matching-synthetic
- Local bundled Parquet files: `src/cv_match/data/michaelozon/`
  - `resumes.parquet` — 10,000 synthetic CVs
  - `jobs.parquet` — 2,500 synthetic offers
  - `matches.parquet` — 2,500 match records with `relevant_resume_ids`
- Fields used for evaluation:
  - CV: `resume_id`, `role`, `skills`, `summary`, `experience_bullets`,
    `years_experience`, `seniority`, `industry`
  - Offers: `job_id`, `job_title`, `description`, `must_have_skills`,
    `nice_to_have_skills`, `seniority`, `industry`
  - Labels: `matches.relevant_resume_ids`, interpreted as rule-generated
    positive relevance labels.
- The normal SQLite demo corpus is seeded from a deterministic Michaelozon
  subset (24 CVs, up to 300 offers, seed 42).
- Evaluation uses role-family candidate pools and reconstructs the source
  must-have coverage rule (>= 0.60) as synthetic relevance labels, with the
  sampled `matches` relation reported separately. Metrics include Precision@5,
  Recall@5/10/20, MRR@10, NDCG@10, random baseline and per-industry breakdowns.
  Labels are synthetic and rule-based, not human annotations; rule negatives
  are not human-confirmed negatives.
- `batuhanmtl/job_resume_fit` and the former hand-made bundled evaluation set
  are not used.
