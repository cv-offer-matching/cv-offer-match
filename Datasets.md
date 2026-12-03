# Datasets — Fiche pratique (CV & Offers matching)

> **Note d'implémentation (2026-12-03) :** le dataset synthétique
> `michaelozon/candidate-matching-synthetic` est la source principale pour
> l'évaluation et la démonstration. `job_resume_fit` reste une référence pour le
> langage réel, mais ses scores ne sont pas utilisés comme vérité terrain. Le
> projet fournit aussi un petit corpus de démonstration embarqué
> (`src/cv_match/data/sample_*.json`) pour fonctionner hors ligne.

## 1. `job_resume_fit`

| Item | Information |
|---|---|
| **URL** | https://huggingface.co/datasets/batuhanmtl/job_resume_fit (miroir : https://huggingface.co/datasets/aswindhanasekar/job_resume_fit, Kaggle : https://www.kaggle.com/datasets/batuhanmutlu/job-resume-fit-dataset) |
| **Name** | Job-Resume Fit Dataset |
| **Version** | Pas de version sémantique explicite ; utiliser la révision courante et noter le commit hash ou la date de téléchargement. |
| **Language** | English. |
| **Format** | CSV, ~30.5 MB. |
| **Size** | 2,385 paires CV–offre. |
| **Number of job offers** | 23 catégories de métiers documentées ; vérifier le nombre exact d'offres uniques avant citation. |
| **License** | Apache 2.0. |
| **Data type** | CV réels issus d'un corpus Kaggle, appariés à des offres et résultats de matching de compétences. |

### Useful fields

| Field | Use in your project |
|---|---|
| Resume text / extracted resume skills | Entrée CV pour extraction, normalisation et matching. |
| Job description | Entrée offre pour extraction des exigences. |
| Required skills | Exigences dures de l'offre. |
| AI-matched skills | Compétences considérées présentes dans les deux documents. |
| `ai_match_score` | Signal de matching sémantique/IA. |
| `skill_string_match_score` | Chevauchement lexical exact entre CV et offre. |
| `fuzzy_match_score` | Gère les variantes (« ML » vs « machine learning »). |

### Best use

Construire un système de matching de compétences explicable : extraire les compétences du CV et de l'offre, les comparer par méthodes exacte, floue et sémantique, puis sortir les compétences matchées, manquantes et un score de compatibilité.

## 2. `michaelozon/candidate-matching-synthetic`

| Item | Information |
|---|---|
| **URL** | https://huggingface.co/datasets/michaelozon/candidate-matching-synthetic |
| **Name** | Candidate Matching Synthetic Dataset |
| **Version** | Pas de numéro de version explicite ; noter le commit hash ou la date. |
| **Language** | English. |
| **Format** | Parquet. |
| **Size** | 10 000 CVs, 2 500 offres, 75 000 paires CV–offre. |
| **Number of job offers** | 2 500 offres. |
| **License** | MIT. |
| **Data type** | CV et offres entièrement synthétiques générés par LLM. |
| **Coverage** | 24 rôles, 10 industries, niveaux junior/mid/senior. |

### Useful fields

| Field | Use in your project |
|---|---|
| `resume_id` | Identifiant unique du candidat. |
| `role` | Rôle du candidat. |
| `seniority` | Niveau junior/mid/senior. |
| `years_experience` | Expérience numérique. |
| `industry` | Secteur. |
| `education` | Niveau d'études. |
| `skills` | Compétences du candidat. |
| `summary` | Profil court pour embeddings sémantiques. |
| `experience_bullets` | Texte d'expérience pour représentations riches. |
| Champs côté offre : titre, description, compétences requises/souhaitées | Exigences de l'offre et matching sémantique. |
| Ground truth des CV pertinents | Label supervisé pour entraînement/évaluation. |

### Best use

Entraîner et évaluer un modèle de pertinence/ranking CV–offre. Combiner embeddings sémantiques et features structurées (overlap de compétences, alignement de séniorité, écart d'expérience, secteur), puis évaluer avec Recall@K, MRR et NDCG.

## Choix pour le projet

| Objectif | Dataset | Justification |
|---|---|---|
| Matching de compétences explicable | `job_resume_fit` | CV réels, compétences matchées/manquantes explicites, scores transparents. |
| Ranking à grande échelle | `michaelozon/candidate-matching-synthetic` | 75 000 paires labellisées, champs structurés. |
| Comparaison de méthodes | `job_resume_fit` | Supporte directement string, fuzzy et sémantique. |
| Entraînement supervisé | `michaelozon/candidate-matching-synthetic` | Plus de paires et ground truth clair. |
| Robustesse sur langage réel | `job_resume_fit` | CV réels plutôt que synthétiques. |

Pour le projet TALN : utiliser `job_resume_fit` comme dataset principal pour le matching de compétences explicable, et `michaelozon/candidate-matching-synthetic` comme dataset secondaire pour l'échelle et le ranking supervisé.
