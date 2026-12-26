import io

GUEST_A = {"X-Client-Id": "guest-a-000000000000001"}
GUEST_B = {"X-Client-Id": "guest-b-000000000000002"}


def _train_iris(client, headers):
    ds = client.post("/api/v1/datasets/samples/iris", headers=headers).json()["data"]
    res = client.post("/api/v1/experiments", headers=headers, json={
        "dataset_id": ds["id"], "task": "classification", "algorithm": "knn",
        "features": ["petal length", "petal width"], "target": "species",
    })
    assert res.status_code == 200, res.text
    return ds, res.json()["data"]


def test_requests_without_client_id_are_rejected(client):
    res = client.get("/api/v1/experiments", headers={"X-Client-Id": "bad"})
    assert res.status_code == 400


def test_experiments_are_private_to_each_browser(client):
    ds_a, exp_a = _train_iris(client, GUEST_A)
    ids_b = [e["id"] for e in client.get("/api/v1/experiments", headers=GUEST_B).json()["data"]]
    assert exp_a["id"] not in ids_b
    for method, path, body in [
        ("get", f"/api/v1/experiments/{exp_a['id']}", None),
        ("post", f"/api/v1/experiments/{exp_a['id']}/predict", {"values": {}}),
        ("get", f"/api/v1/experiments/{exp_a['id']}/model", None),
        ("get", f"/api/v1/datasets/{ds_a['id']}", None),
    ]:
        res = getattr(client, method)(path, headers=GUEST_B, **({"json": body} if body else {}))
        assert res.status_code == 404, (path, res.status_code)
    res = client.post("/api/v1/experiments", headers=GUEST_B, json={
        "dataset_id": ds_a["id"], "task": "classification", "algorithm": "knn",
        "features": ["petal length"], "target": "species"})
    assert res.status_code == 404
    assert client.post("/api/v1/compare", headers=GUEST_B, json={"experiment_ids": [exp_a["id"], exp_a["id"]]}).status_code == 404
    assert client.delete(f"/api/v1/experiments/{exp_a['id']}", headers=GUEST_B).status_code == 404
    assert exp_a["id"] in [e["id"] for e in client.get("/api/v1/experiments", headers=GUEST_A).json()["data"]]


def test_same_sample_loaded_twice_is_comparable(client):
    _, e1 = _train_iris(client, GUEST_A)
    _, e2 = _train_iris(client, GUEST_A)
    assert e1["dataset_id"] != e2["dataset_id"]
    assert e1["dataset_key"] == e2["dataset_key"] == "sample:iris"
    cmp = client.post("/api/v1/compare", headers=GUEST_A, json={"experiment_ids": [e1["id"], e2["id"]]}).json()["data"]
    assert cmp["compatible"] is True, cmp["problems"]


def test_same_csv_uploaded_twice_is_comparable_and_different_csv_is_not(client):
    rows = "x,y,label\n" + "\n".join(f"{i},{i * 2 % 7},{'a' if i % 2 else 'b'}" for i in range(40))
    other = rows + "\n41,3,a"
    exps = []
    for content in (rows, rows, other):
        ds = client.post("/api/v1/datasets", headers=GUEST_A, files={"file": ("d.csv", io.BytesIO(content.encode()), "text/csv")}).json()["data"]
        exps.append(client.post("/api/v1/experiments", headers=GUEST_A, json={
            "dataset_id": ds["id"], "task": "classification", "algorithm": "naive_bayes",
            "features": ["x", "y"], "target": "label"}).json()["data"])
    ok = client.post("/api/v1/compare", headers=GUEST_A, json={"experiment_ids": [exps[0]["id"], exps[1]["id"]]}).json()["data"]
    assert ok["compatible"] is True
    bad = client.post("/api/v1/compare", headers=GUEST_A, json={"experiment_ids": [exps[0]["id"], exps[2]["id"]]}).json()["data"]
    assert "The experiments use different datasets." in bad["problems"]


def test_delete_single_and_bulk(client):
    _, e1 = _train_iris(client, GUEST_B)
    _, e2 = _train_iris(client, GUEST_B)
    _, e3 = _train_iris(client, GUEST_B)
    assert client.delete(f"/api/v1/experiments/{e1['id']}", headers=GUEST_B).json()["data"]["deleted"] == 1
    assert client.delete(f"/api/v1/experiments/{e1['id']}", headers=GUEST_B).status_code == 404
    res = client.post("/api/v1/experiments/delete", headers=GUEST_B, json={"experiment_ids": [e2["id"], e3["id"], "not-mine"]})
    assert res.json()["data"]["deleted"] == 2
    left = [e["id"] for e in client.get("/api/v1/experiments", headers=GUEST_B).json()["data"]]
    assert not {e1["id"], e2["id"], e3["id"]} & set(left)


def test_guest_work_moves_to_account_on_sign_in(client):
    guest = {"X-Client-Id": "guest-c-000000000000003"}
    _, exp = _train_iris(client, guest)
    token = client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "long-password-1"}).json()["data"]["token"]
    signed_in = {**guest, "Authorization": f"Bearer {token}"}
    assert exp["id"] in [e["id"] for e in client.get("/api/v1/experiments", headers=signed_in).json()["data"]]
    # After moving, the bare guest ID no longer sees it, but the account does from any browser
    assert exp["id"] not in [e["id"] for e in client.get("/api/v1/experiments", headers=guest).json()["data"]]
    other_browser = {"X-Client-Id": "guest-d-000000000000004", "Authorization": f"Bearer {token}"}
    assert exp["id"] in [e["id"] for e in client.get("/api/v1/experiments", headers=other_browser).json()["data"]]


def test_invalid_token_is_rejected(client):
    res = client.get("/api/v1/experiments", headers={**GUEST_A, "Authorization": "Bearer nonsense"})
    assert res.status_code == 401