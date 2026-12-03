from __future__ import annotations

import io

from docx import Document


def create_resume(
    client,
    text: str = "Data Analyst with 3 years of experience. Python SQL Pandas Power BI.",
):
    response = client.post(
        "/api/v1/resumes/text",
        json={"candidate_name": "Test Candidate", "text": text},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_health_and_seeded_corpus(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    methods = client.get("/api/v1/methods").json()["methods"]
    assert {method["name"] for method in methods} == {"tfidf", "embedding", "hybrid"}

    offers = client.get("/api/v1/offers?limit=100").json()
    assert offers["total"] == 12
    assert any(offer["id"] == "o_sample_001" for offer in offers["items"])


def test_resume_creation_and_skill_extraction(client):
    resume = create_resume(client)
    assert resume["id"].startswith("r_")
    assert {"Python", "SQL", "Power BI"} <= set(resume["skills"])
    assert resume["years_experience"] == 3
    assert resume["seniority"] == "mid"

    fetched = client.get(f"/api/v1/resumes/{resume['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["text"] == resume["text"]

    listed = client.get("/api/v1/resumes").json()
    assert listed["total"] >= 1


def test_resume_upload_txt_and_docx(client):
    txt = client.post(
        "/api/v1/resumes",
        files={
            "file": (
                "cv.txt",
                b"Python SQL developer with 4 years of experience",
                "text/plain",
            )
        },
    )
    assert txt.status_code == 201
    assert "Python" in txt.json()["skills"]

    document = Document()
    document.add_paragraph(
        "Marketing Manager with 5 years of experience in SEO and content marketing."
    )
    buffer = io.BytesIO()
    document.save(buffer)
    docx = client.post(
        "/api/v1/resumes",
        files={
            "file": (
                "cv.docx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx.status_code == 201
    assert "SEO" in docx.json()["skills"]


def test_unsupported_upload_returns_envelope(client):
    response = client.post(
        "/api/v1/resumes",
        files={"file": ("cv.exe", b"not a resume", "application/octet-stream")},
    )
    assert response.status_code == 415
    body = response.json()
    assert body["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    assert body["error"]["request_id"].startswith("req_")


def test_invalid_pdf_returns_readable_error(client):
    response = client.post(
        "/api/v1/resumes",
        files={"file": ("cv.pdf", b"this is not a pdf", "application/pdf")},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNREADABLE_FILE"


def test_offer_crud_and_import(client):
    created = client.post(
        "/api/v1/offers",
        json={
            "title": "Data Engineer",
            "description": "Build pipelines with Python, SQL, Spark and Airflow.",
            "company": "Acme",
            "location": "Paris",
            "must_have_skills": ["Python", "SQL"],
            "seniority": "mid",
            "min_years_experience": 2,
        },
    )
    assert created.status_code == 201
    offer = created.json()
    assert set(offer["must_have_skills"]) == {"Python", "SQL"}

    fetched = client.get(f"/api/v1/offers/{offer['id']}")
    assert fetched.status_code == 200

    patched = client.patch(
        f"/api/v1/offers/{offer['id']}",
        json={"title": "Senior Data Engineer", "must_have_skills": ["Python", "Spark"]},
    )
    assert patched.status_code == 200
    assert patched.json()["title"] == "Senior Data Engineer"

    imported = client.post(
        "/api/v1/offers/import",
        json=[
            {
                "title": "BI Analyst",
                "description": "Power BI dashboards and SQL reporting.",
                "must_have_skills": ["Power BI", "SQL"],
            }
        ],
    )
    assert imported.status_code == 200
    assert imported.json()["imported"] == 1

    deleted = client.delete(f"/api/v1/offers/{offer['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/offers/{offer['id']}").status_code == 404


def test_match_rank_persists_run_and_explains(client):
    resume = create_resume(client)
    response = client.post(
        "/api/v1/match/rank",
        json={"resume_id": resume["id"], "method": "hybrid", "top_k": 3},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total_candidates"] == 12
    assert len(data["results"]) == 3
    top = data["results"][0]
    assert top["offer_id"] == "o_sample_001"
    assert top["components"]["skill_overlap"] == 0.75
    assert "Python" in top["shared_skills"]
    assert "dbt" in top["missing_skills"]
    assert top["explanation"]["summary"]
    assert top["explanation"]["evidence"]

    stored = client.get(f"/api/v1/match/runs/{data['run_id']}")
    assert stored.status_code == 200
    assert stored.json()["results"][0]["offer_id"] == "o_sample_001"


def test_match_selected_offers_and_compare(client):
    resume = create_resume(client)
    selected = client.post(
        "/api/v1/match",
        json={
            "resume_id": resume["id"],
            "offer_ids": ["o_sample_001", "o_sample_007"],
            "method": "tfidf",
            "top_k": 2,
            "include_explanation": False,
        },
    )
    assert selected.status_code == 200
    assert len(selected.json()["results"]) == 2
    assert selected.json()["results"][0]["explanation"] is None

    compared = client.post(
        "/api/v1/match/compare",
        json={
            "resume_id": resume["id"],
            "offer_id": "o_sample_001",
            "methods": ["tfidf", "embedding", "hybrid"],
        },
    )
    assert compared.status_code == 200
    assert len(compared.json()["results"]) == 3


def test_rank_filters(client):
    resume = create_resume(client)
    response = client.post(
        "/api/v1/match/rank",
        json={
            "resume_id": resume["id"],
            "method": "tfidf",
            "top_k": 5,
            "filters": {"industry": "Healthcare"},
        },
    )
    assert response.status_code == 200
    assert response.json()["total_candidates"] == 1


def test_preprocess_and_skill_endpoints(client):
    preprocessed = client.post(
        "/api/v1/preprocess",
        json={"text": "<p>Python, C++ and C#</p>", "language": "en"},
    )
    assert preprocessed.status_code == 200
    body = preprocessed.json()
    assert "c++" in body["tokens"]
    assert "c#" in body["tokens"]

    extracted = client.post(
        "/api/v1/skills/extract",
        json={"text": "Python, SQL, PowerBI, C++ and machine learning", "fuzzy": False},
    )
    assert extracted.status_code == 200
    canonical = {item["canonical"] for item in extracted.json()["skills"]}
    assert {"Python", "SQL", "Power BI", "C++", "Machine Learning"} <= canonical

    taxonomy = client.get("/api/v1/skills/taxonomy")
    assert taxonomy.status_code == 200
    assert taxonomy.json()["count"] > 100


def test_evaluation_run_completes(client):
    response = client.post(
        "/api/v1/evaluation/runs",
        json={
            "dataset": "bundled",
            "methods": ["tfidf", "embedding", "hybrid"],
            "k": 5,
            "sample_size": 200,
            "seed": 42,
        },
    )
    assert response.status_code == 202
    run_id = response.json()["id"]

    run = client.get(f"/api/v1/evaluation/runs/{run_id}").json()
    assert run["status"] == "completed"
    assert set(run["metrics"]["methods"]) == {"tfidf", "embedding", "hybrid"}
    assert 0.0 <= run["metrics"]["methods"]["hybrid"]["recall_at_k"] <= 1.0

    listed = client.get("/api/v1/evaluation/runs").json()
    assert listed["total"] >= 1

    datasets = client.get("/api/v1/evaluation/datasets").json()["datasets"]
    assert any(item["name"] == "bundled" and item["loaded"] for item in datasets)


def test_not_found_errors_use_envelope(client):
    response = client.get("/api/v1/resumes/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESUME_NOT_FOUND"

    response = client.post(
        "/api/v1/match/rank",
        json={"resume_id": "does-not-exist", "method": "hybrid"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESUME_NOT_FOUND"


def test_validation_error_uses_envelope(client):
    response = client.post("/api/v1/resumes/text", json={"text": ""})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_delete_resume_cascades_match_runs(client):
    resume = create_resume(client)
    run = client.post(
        "/api/v1/match/rank",
        json={"resume_id": resume["id"], "method": "tfidf", "top_k": 1},
    ).json()
    assert client.delete(f"/api/v1/resumes/{resume['id']}").status_code == 204
    assert client.get(f"/api/v1/match/runs/{run['run_id']}").status_code == 404
