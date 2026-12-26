from app.core.config import Settings


def test_health(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["data"]["status"] == "ok"
    assert body["request_id"]
    assert res.headers["X-Request-ID"] == body["request_id"]


def test_request_id_is_echoed(client):
    res = client.get("/api/v1/health", headers={"X-Request-ID": "abc123"})
    assert res.json()["request_id"] == "abc123"


def test_health_does_not_leak_environment(client):
    assert "environment" not in client.get("/api/v1/health").json()["data"]


def test_ready_reports_database_and_tutor_flag(client):
    res = client.get("/api/v1/ready")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["database"] == "ok"
    assert data["ai_tutor_enabled"] is False


def test_ready_never_exposes_secret(client):
    assert "gsk_" not in client.get("/api/v1/ready").text


def test_syllabus_has_all_six_sections(client):
    res = client.get("/api/v1/syllabus")
    assert res.status_code == 200
    sections = res.json()["data"]["sections"]
    assert [s["slug"] for s in sections] == [
        "machine-learning",
        "deep-learning",
        "nlp",
        "transformers",
        "generative-ai",
        "agentic-ai",
    ]
    ml = sections[0]
    assert ml["lesson_count"] > 0
    assert ml["lesson_count"] == sum(m["lesson_count"] for m in ml["modules"])


def test_unknown_route_returns_structured_error(client):
    res = client.get("/api/v1/nope")
    assert res.status_code == 404
    body = res.json()
    assert body["error"]["code"] == "not_found"
    assert body["request_id"]


def test_database_url_normalization():
    s = Settings(database_url="postgres://u:p@host/db")
    assert s.database_url == "postgresql+psycopg://u:p@host/db"
    assert Settings(database_url="").is_sqlite


def test_groq_key_is_optional():
    assert Settings(groq_api_key="").ai_tutor_enabled is False
