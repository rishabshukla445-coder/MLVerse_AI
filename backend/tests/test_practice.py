import io


def _sample(client, key):
    res = client.post(f"/api/v1/datasets/samples/{key}")
    assert res.status_code == 200, res.text
    return res.json()["data"]


def _train(client, body):
    return client.post("/api/v1/experiments", json=body)


def test_lesson_detail_has_real_content(client):
    res = client.get("/api/v1/lessons/simple-linear-regression")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["status"] == "published"
    assert data["content"]["math"]
    assert data["section_slug"] == "machine-learning"


def test_missing_content_file_yields_none():
    from app.services.content import has_content, load_content

    assert load_content("no-such-lesson") is None
    assert has_content("no-such-lesson") is False


def test_unknown_lesson_404(client):
    assert client.get("/api/v1/lessons/does-not-exist").status_code == 404


def test_lesson_slugs_are_unique(client):
    sections = client.get("/api/v1/syllabus").json()["data"]["sections"]
    slugs = [le["slug"] for s in sections for m in s["modules"] for le in m["lessons"]]
    assert len(slugs) == len(set(slugs))


def test_interview_questions_available(client):
    items = client.get("/api/v1/interview").json()["data"]
    assert len(items) >= 20
    assert {"beginner", "intermediate", "advanced"} <= {i["level"] for i in items}


def test_train_classification_returns_real_metrics(client):
    ds = _sample(client, "iris")
    res = _train(client, {
        "dataset_id": ds["id"], "task": "classification", "algorithm": "random_forest_classifier",
        "features": ["sepal length", "sepal width", "petal length", "petal width"],
        "target": "species", "params": {"n_estimators": 30},
    })
    assert res.status_code == 200, res.text
    exp = res.json()["data"]
    assert 0.8 <= exp["metrics"]["accuracy"] <= 1.0
    assert exp["metrics"]["roc_auc"] is not None
    cm = exp["details"]["confusion_matrix"]
    assert sum(map(sum, cm)) == exp["n_test"]

    pred = client.post(
        f"/api/v1/experiments/{exp['id']}/predict",
        json={"values": {"sepal length": 5.0, "sepal width": 3.4, "petal length": 1.5, "petal width": 0.2}},
    )
    assert pred.status_code == 200
    assert pred.json()["data"]["prediction"] == "setosa"


def test_train_regression_and_compare(client):
    ds = _sample(client, "diabetes")
    feats = [c["name"] for c in ds["columns"] if c["name"] != "progression"]
    ids = []
    for algo in ("linear_regression", "random_forest_regressor"):
        res = _train(client, {
            "dataset_id": ds["id"], "task": "regression", "algorithm": algo,
            "features": feats, "target": "progression", "params": {"n_estimators": 20},
        })
        assert res.status_code == 200, res.text
        m = res.json()["data"]["metrics"]
        assert m["rmse"] > 0 and m["mae"] > 0
        ids.append(res.json()["data"]["id"])
    cmp = client.post("/api/v1/compare", json={"experiment_ids": ids}).json()["data"]
    assert cmp["compatible"] is True
    assert set(cmp["best"]) == {"r2", "rmse", "mae"}


def test_compare_rejects_incompatible(client):
    a = _sample(client, "iris")
    b = _sample(client, "diabetes")
    e1 = _train(client, {
        "dataset_id": a["id"], "task": "classification", "algorithm": "knn",
        "features": ["petal length", "petal width"], "target": "species",
    }).json()["data"]["id"]
    e2 = _train(client, {
        "dataset_id": b["id"], "task": "regression", "algorithm": "linear_regression",
        "features": ["bmi", "bp"], "target": "progression",
    }).json()["data"]["id"]
    cmp = client.post("/api/v1/compare", json={"experiment_ids": [e1, e2]}).json()["data"]
    assert cmp["compatible"] is False and cmp["problems"]


def test_clustering(client):
    ds = _sample(client, "iris")
    res = _train(client, {
        "dataset_id": ds["id"], "task": "clustering", "algorithm": "kmeans",
        "features": ["sepal length", "sepal width", "petal length", "petal width"],
        "params": {"n_clusters": 3},
    })
    assert res.status_code == 200, res.text
    exp = res.json()["data"]
    assert -1 <= exp["metrics"]["silhouette"] <= 1
    assert sum(exp["details"]["cluster_sizes"].values()) == 150


def test_validation_errors(client):
    ds = _sample(client, "iris")
    base = {"dataset_id": ds["id"], "task": "classification", "algorithm": "knn",
            "features": ["petal length"], "target": "species"}
    assert _train(client, {**base, "target": "petal length", "features": ["petal length"]}).status_code == 422
    assert _train(client, {**base, "task": "regression", "algorithm": "knn"}).status_code == 422
    assert _train(client, {**base, "task": "regression", "algorithm": "linear_regression"}).status_code == 422
    assert _train(client, {**base, "params": {"n_neighbors": 999}}).status_code == 422
    assert _train(client, {**base, "dataset_id": "missing"}).status_code == 404


def test_csv_upload_with_missing_values(client):
    rows = ["a,b,label"] + [f"{i},{'' if i % 7 == 0 else i * 2},{'x' if i % 2 else 'y'}" for i in range(60)]
    res = client.post(
        "/api/v1/datasets", files={"file": ("t.csv", io.BytesIO("\n".join(rows).encode()), "text/csv")}
    )
    assert res.status_code == 200, res.text
    ds = res.json()["data"]
    assert ds["rows"] == 60
    assert next(c for c in ds["columns"] if c["name"] == "b")["missing"] > 0
    exp = _train(client, {
        "dataset_id": ds["id"], "task": "classification", "algorithm": "logistic_regression",
        "features": ["a", "b"], "target": "label",
    })
    assert exp.status_code == 200, exp.text


def test_rejects_non_csv_and_tiny_files(client):
    bad = client.post("/api/v1/datasets", files={"file": ("t.txt", io.BytesIO(b"a,b\n1,2"), "text/plain")})
    assert bad.status_code == 422
    tiny = client.post("/api/v1/datasets", files={"file": ("t.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")})
    assert tiny.status_code == 422


def test_tutor_without_key_returns_clear_error(client):
    res = client.post("/api/v1/tutor/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert res.status_code == 503
    assert "GROQ" not in res.json()["error"]["message"]

def test_tutor_accepts_long_assistant_history(client):
    long_reply = "word " * 3000  # ~15k characters, longer than a person can type
    res = client.post("/api/v1/tutor/chat", json={"messages": [
        {"role": "user", "content": "Explain bias and variance."},
        {"role": "assistant", "content": long_reply},
        {"role": "user", "content": "one line example please"},
    ]})
    assert res.status_code == 503  # passes validation; no key in tests


def test_tutor_still_limits_user_messages(client):
    res = client.post("/api/v1/tutor/chat", json={"messages": [{"role": "user", "content": "x" * 4001}]})
    assert res.status_code == 422
