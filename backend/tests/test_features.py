import io

import joblib


def _sample(client, key):
    return client.post(f"/api/v1/datasets/samples/{key}").json()["data"]


def test_register_login_me_and_duplicate(client):
    body = {"email": "Learner@Example.com", "password": "correct-horse-battery1", "display_name": "Lea"}
    res = client.post("/api/v1/auth/register", json=body)
    assert res.status_code == 201, res.text
    token = res.json()["data"]["token"]
    assert res.json()["data"]["user"]["email"] == "learner@example.com"
    assert "password" not in res.text

    assert client.post("/api/v1/auth/register", json=body).status_code == 409
    assert client.post("/api/v1/auth/login", json={**body, "password": "wrong-password-1"}).status_code == 401
    login = client.post("/api/v1/auth/login", json=body)
    assert login.status_code == 200

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["data"]["display_name"] == "Lea"
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_register_validation(client):
    assert client.post("/api/v1/auth/register", json={"email": "bad", "password": "longenough1"}).status_code == 422
    assert client.post("/api/v1/auth/register", json={"email": "a@b.co", "password": "short"}).status_code == 422


def test_progress_sync_merges(client):
    creds = {"email": "sync@example.com", "password": "another-long-pass1"}
    token = client.post("/api/v1/auth/register", json=creds).json()["data"]["token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/me/progress").status_code == 401
    r1 = client.put("/api/v1/me/progress", headers=h, json={"completed": ["k-means"], "quiz": {"k-means": {"best": 3, "total": 5}}})
    assert r1.status_code == 200
    r2 = client.put("/api/v1/me/progress", headers=h, json={"completed": ["decision-tree", "unknown-slug"], "quiz": {"k-means": {"best": 2, "total": 5}}})
    data = r2.json()["data"]
    assert data["completed"] == ["decision-tree", "k-means"]
    assert data["quiz"]["k-means"]["best"] == 3


def test_hyperparameter_search_and_model_download(client):
    ds = _sample(client, "iris")
    feats = ["sepal length", "sepal width", "petal length", "petal width"]
    res = client.post("/api/v1/experiments/search", json={
        "dataset_id": ds["id"], "task": "classification", "algorithm": "knn", "features": feats,
        "target": "species", "method": "grid", "cv": 3,
    })
    assert res.status_code == 200, res.text
    out = res.json()["data"]
    assert out["n_candidates"] == 6
    scores = [c["mean_score"] for c in out["candidates"]]
    assert scores == sorted(scores, reverse=True)
    assert out["best_params"] == out["candidates"][0]["params"]
    exp = out["experiment"]
    assert exp["params"]["n_neighbors"] == out["best_params"]["n_neighbors"]

    dl = client.get(f"/api/v1/experiments/{exp['id']}/model")
    assert dl.status_code == 200
    assert "attachment" in dl.headers["content-disposition"]
    model = joblib.load(io.BytesIO(dl.content))
    import pandas as pd

    pred = model.predict(pd.DataFrame([{"sepal length": 5.0, "sepal width": 3.4, "petal length": 1.5, "petal width": 0.2}]))
    assert pred[0] == "setosa"


def test_search_regression_and_errors(client):
    ds = _sample(client, "diabetes")
    feats = [c["name"] for c in ds["columns"] if c["name"] != "progression"]
    ok = client.post("/api/v1/experiments/search", json={
        "dataset_id": ds["id"], "task": "regression", "algorithm": "ridge", "features": feats,
        "target": "progression", "method": "random", "n_iter": 4})
    assert ok.status_code == 200, ok.text
    assert ok.json()["data"]["direction"] == "lower"
    none = client.post("/api/v1/experiments/search", json={
        "dataset_id": ds["id"], "task": "regression", "algorithm": "linear_regression", "features": feats, "target": "progression"})
    assert none.status_code == 422
    assert client.get("/api/v1/experiments/missing/model").status_code == 404


def test_clustering_search_picks_k(client):
    ds = _sample(client, "iris")
    res = client.post("/api/v1/experiments/search", json={
        "dataset_id": ds["id"], "task": "clustering", "algorithm": "kmeans",
        "features": ["sepal length", "sepal width", "petal length", "petal width"], "method": "grid"})
    assert res.status_code == 200, res.text
    assert res.json()["data"]["best_params"]["n_clusters"] == 2


def test_quiz_endpoint(client):
    items = client.get("/api/v1/quiz").json()["data"]
    assert items
    assert all(len(i["options"]) == 4 and 0 <= i["answer"] < 4 for i in items)