import pytest

from app.services import explorer


@pytest.mark.parametrize("spec", explorer.SPECS, ids=lambda s: s.id)
def test_every_explorer_algorithm_runs(client, spec):
    res = client.post("/api/v1/explorer/run", json={"algorithm": spec.id, "dataset": spec.datasets[0], "n_samples": 120})
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["kind"] == spec.kind
    assert data["points"]
    if spec.kind == "classification":
        assert len(data["grid"]["labels"]) == 3600
        assert 0 <= data["metrics"]["test_accuracy"] <= 1


def test_explorer_validation(client):
    bad = client.post("/api/v1/explorer/run", json={"algorithm": "knn", "dataset": "moons", "params": {"n_neighbors": 999}})
    assert bad.status_code == 422
    assert client.post("/api/v1/explorer/run", json={"algorithm": "kmeans", "dataset": "iris"}).status_code == 422
    assert client.post("/api/v1/explorer/run", json={"algorithm": "nope", "dataset": "moons"}).status_code == 404


def test_overfitting_is_visible(client):
    lo = client.post("/api/v1/explorer/run", json={"algorithm": "polynomial", "dataset": "sine", "params": {"degree": 3}, "noise": 0.4}).json()["data"]["metrics"]
    hi = client.post("/api/v1/explorer/run", json={"algorithm": "polynomial", "dataset": "sine", "params": {"degree": 15}, "noise": 0.4}).json()["data"]["metrics"]
    assert hi["train_rmse"] <= lo["train_rmse"] + 1e-6