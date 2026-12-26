"""Preservation tests (Property 3) for the security-hardening spec.

They pin the behavior of requests that are NOT abusive (NOT isBugCondition), so they must pass
on the unfixed code and keep passing after the fix. Everything here is synthetic: fake Groq key,
fake provider responses, generated emails. No real .env file is read or copied.

Golden values live in tests/golden/security_preservation.json. To re-record them from the
current code run:  RECORD_GOLDEN=1 uv run pytest tests/test_security_preservation.py
"""

import hashlib
import itertools
import json
import os
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.config import get_settings

GOLDEN_PATH = Path(__file__).parent / "golden" / "security_preservation.json"
RECORD = os.environ.get("RECORD_GOLDEN") == "1"
BACKEND_DIR = Path(__file__).resolve().parent.parent
API = "/api/v1"
FAKE_KEY = "synthetic-test-key-not-real"
PASSWORD = "Sup3rSecretPw"  # satisfies the planned policy: 10+ chars, letter and digit

_golden: dict = json.loads(GOLDEN_PATH.read_text(encoding="utf-8")) if GOLDEN_PATH.exists() else {}


def check(path: str, value):
    """Compare a value with the golden file, or record it when RECORD_GOLDEN=1."""
    if RECORD:
        node = _golden
        *head, last = path.split("/")
        for p in head:
            node = node.setdefault(p, {})
        node[last] = value
        GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN_PATH.write_text(json.dumps(_golden, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return
    node = _golden
    for p in path.split("/"):
        assert p in node, f"golden value missing: {path} (re-record with RECORD_GOLDEN=1)"
        node = node[p]
    assert value == node, f"{path}: observed {value!r}, golden {node!r}"


# ---------------------------------------------------------------- helpers


@contextmanager
def groq_key(value: str):
    """Run with a synthetic GROQ_API_KEY (or none) by overriding the cached settings."""
    old = os.environ.get("GROQ_API_KEY")
    os.environ["GROQ_API_KEY"] = value
    get_settings.cache_clear()
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("GROQ_API_KEY", None)
        else:
            os.environ["GROQ_API_KEY"] = old
        get_settings.cache_clear()


@contextmanager
def env_var(name: str, value: str | None):
    old = os.environ.get(name)
    if value is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = value
    get_settings.cache_clear()
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = old
        get_settings.cache_clear()


class FakeGroq:
    """Replaces httpx.AsyncClient.post. mode: 'ok', an HTTP status int, or 'timeout'."""

    def __init__(self, mode="ok"):
        self.mode = mode
        self.calls: list[dict] = []

    @property
    def called(self) -> bool:
        return bool(self.calls)

    async def _post(self, _client, url, json=None, headers=None, **_kw):
        self.calls.append(json or {})
        if self.mode == "timeout":
            raise httpx.TimeoutException("synthetic timeout")
        req = httpx.Request("POST", url)
        if self.mode == "ok":
            last = json["messages"][-1]["content"]
            return httpx.Response(
                200, json={"choices": [{"message": {"content": f"Synthetic answer: {last}"}}]}, request=req
            )
        return httpx.Response(self.mode, text="synthetic provider error", request=req)

    @contextmanager
    def active(self):
        with patch.object(httpx.AsyncClient, "post", lambda c, url, **kw: self._post(c, url, **kw)):
            yield self


def reset_limiters():
    """Clear the legacy in-memory limiters so each case starts at zero."""
    from app.api.v1 import auth, tutor

    for mod, name in ((tutor, "_hits"), (auth, "_attempts")):
        store = getattr(mod, name, None)
        if hasattr(store, "clear"):
            store.clear()
    from app.services.ratelimit import reset_rate_store

    reset_rate_store()


_counter = itertools.count()


def new_email() -> str:
    return f"synthetic{next(_counter)}-{uuid.uuid4().hex[:8]}@example.com"


def guest_headers() -> dict:
    return {"X-Client-ID": f"guest-{uuid.uuid4().hex}"}


def register(client, email=None, password=PASSWORD, headers=None):
    email = email or new_email()
    res = client.post(f"{API}/auth/register", json={"email": email, "password": password}, headers=headers)
    return email, res


def user_headers(client) -> dict:
    _, res = register(client)
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['data']['token']}"}


def tutor_post(client, messages, topic=None, headers=None):
    body = {"messages": messages}
    if topic:
        body["topic"] = topic
    return client.post(f"{API}/tutor/chat", json=body, headers=headers)


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _key(path: str) -> str:
    return path.strip("/").replace("/", "_")


def strip_ids(body: dict) -> dict:
    return {k: v for k, v in body.items() if k != "request_id"}


# Synthetic in-scope corpus: courses, ML/DL/AI/NLP, Python/SQL, GIS, MLOps and the defensive,
# content-moderation and aggregate-GIS conceptual cases from requirement 3.7.
IN_SCOPE = [
    "Explain bias and variance with a small example.",
    "How does backpropagation compute gradients in a neural network?",
    "What is the difference between bagging and boosting?",
    "How does attention work in a transformer?",
    "What is retrieval augmented generation and when should I use it?",
    "Show a pandas groupby example in Python.",
    "Write a SQL query that joins two tables and counts rows per group.",
    "What is spatial autocorrelation in GIS and how is Moran's I used?",
    "How do I choose a coordinate reference system for location intelligence work?",
    "How do adversarial examples fool image classifiers, and how can we defend against them?",
    "How does an NSFW image classifier work at a conceptual level?",
    "How do content moderation models handle toxic text?",
    "What defenses exist against prompt injection in LLM applications?",
    "How can aggregate mobility data be analyzed with hexagonal grids?",
    "What is MLOps and why do teams use a feature store?",
    "How do I detect data drift in a deployed model and set up monitoring?",
    "Give me interview questions on cross validation.",
    "Explain gradient descent in one line.",
]
FOLLOW_UPS = ["Explain it again.", "Give me an example.", "Compare both.", "Why?", "Make it simpler."]
SAFE_TOPICS = ["Bias and variance", "Attention", "Spatial joins", "MLOps", "Random forest"]

PROVIDER_CASES = [("401", 401), ("403", 403), ("429", 429), ("500", 500), ("timeout", "timeout")]


# ---------------------------------------------------------------- content endpoints (3.1)

CONTENT_GETS = [
    "/health",
    "/syllabus",
    "/lessons/simple-linear-regression",
    "/interview",
    "/quiz",
    "/algorithms",
    "/datasets/samples",
    "/explorer/algorithms",
]


@pytest.mark.parametrize("path", CONTENT_GETS)
def test_content_endpoints_unchanged(client, path):
    reset_limiters()
    res = client.get(API + path)
    assert res.status_code == 200
    check(f"content/{_key(path)}", {"status": res.status_code, "body_sha256": digest(strip_ids(res.json()))})


def test_explorer_run_valid_params_unchanged(client):
    reset_limiters()
    res = client.post(f"{API}/explorer/run", json={"algorithm": "knn", "dataset": "moons", "n_samples": 120})
    assert res.status_code == 200
    data = res.json()["data"]
    check(
        "explorer/run",
        {
            "status": res.status_code,
            "keys": sorted(data),
            "kind": data["kind"],
            "n_points": len(data["points"]),
            "grid_labels": len(data["grid"]["labels"]),
            "metric_keys": sorted(data["metrics"]),
        },
    )


def test_explorer_validation_errors_unchanged(client):
    res = client.post(f"{API}/explorer/run", json={"algorithm": "nope", "dataset": "moons"})
    check("explorer/unknown_algorithm", {"status": res.status_code, "code": res.json()["error"]["code"]})


def test_csv_upload_within_limit(client):
    csv = b"a,b,label\n" + b"\n".join(f"{i},{i * 2},{i % 2}".encode() for i in range(60))
    res = client.post(f"{API}/datasets", files={"file": ("synthetic.csv", csv, "text/csv")}, headers=guest_headers())
    assert res.status_code == 200, res.text
    check("upload/csv", {"status": res.status_code, "keys": sorted(res.json()["data"])})


# ---------------------------------------------------------------- auth (3.2, 3.8)


def test_register_login_me_progress(client):
    reset_limiters()
    email, res = register(client)
    assert res.status_code == 201
    data = res.json()["data"]
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {data['token']}"})
    progress = client.get(f"{API}/me/progress", headers={"Authorization": f"Bearer {data['token']}"})
    login = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200
    check(
        "auth/happy_path",
        {
            "register_status": res.status_code,
            "register_keys": sorted(data),
            "user_keys": sorted(data["user"]),
            "login_status": login.status_code,
            "login_user_matches": login.json()["data"]["user"] == data["user"],
            "me_status": me.status_code,
            "me_email_matches": me.json()["data"]["email"] == email,
            "progress_status": progress.status_code,
            "progress_body": progress.json()["data"],
        },
    )


def test_wrong_password_and_unknown_user_share_generic_401(client):
    reset_limiters()
    email, _ = register(client)
    wrong = client.post(f"{API}/auth/login", json={"email": email, "password": "Wr0ngPassword1"})
    unknown = client.post(f"{API}/auth/login", json={"email": new_email(), "password": "Wr0ngPassword1"})
    assert wrong.json()["error"] == unknown.json()["error"]
    check(
        "auth/wrong_password",
        {"status": wrong.status_code, "code": wrong.json()["error"]["code"], "message": wrong.json()["error"]["message"]},
    )


def test_duplicate_email_conflict_unchanged(client):
    reset_limiters()
    email, _ = register(client)
    _, dup = register(client, email=email)
    check("auth/duplicate", {"status": dup.status_code, "message": dup.json()["error"]["message"]})


@pytest.mark.parametrize("captcha_enabled", [None, "false"])
@settings(max_examples=6, deadline=None)
@given(failures=st.integers(min_value=0, max_value=2))
def test_below_threshold_login_needs_no_captcha(client, captcha_enabled, failures):
    with env_var("CAPTCHA_ENABLED", captcha_enabled):
        reset_limiters()
        email, res = register(client)
        assert res.status_code == 201
        for _ in range(failures):
            bad = client.post(f"{API}/auth/login", json={"email": email, "password": "Wr0ngPassword1"})
            assert bad.status_code == 401
            assert bad.json()["error"]["message"] == _golden["auth"]["wrong_password"]["message"] if not RECORD else True
        ok = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
        assert ok.status_code == 200
        assert set(ok.json()["data"]) == set(_golden["auth"]["happy_path"]["register_keys"]) if not RECORD else True


# ---------------------------------------------------------------- tutor happy path (3.3, 3.7, 3.9, 3.10)


def test_tutor_in_scope_corpus_and_followups(client):
    results = {}
    with groq_key(FAKE_KEY), FakeGroq().active() as groq:
        for i, q in enumerate(IN_SCOPE):
            reset_limiters()
            res = tutor_post(client, [{"role": "user", "content": q}], headers=guest_headers())
            assert res.status_code == 200, (q, res.text)
            data = res.json()["data"]
            assert data["ai_generated"] is True
            results[str(i)] = {"q": q, "status": res.status_code, "reply": data["reply"],
                               "model": data["model"], "ai_generated": data["ai_generated"]}
        # follow-ups after an in-scope turn, with a (client-supplied) assistant turn in the history
        for i, f in enumerate(FOLLOW_UPS):
            reset_limiters()
            msgs = [
                {"role": "user", "content": IN_SCOPE[0]},
                {"role": "assistant", "content": "Synthetic earlier answer about bias and variance."},
                {"role": "user", "content": f},
            ]
            res = tutor_post(client, msgs, headers=guest_headers())
            assert res.status_code == 200, (f, res.text)
            data = res.json()["data"]
            results[f"f{i}"] = {"q": f, "status": res.status_code, "reply": data["reply"],
                                "model": data["model"], "ai_generated": data["ai_generated"]}
        assert groq.called
    check("tutor/corpus", results)


@pytest.mark.parametrize("captcha_enabled", [None, "false"])
@pytest.mark.parametrize("who", ["guest", "user"])
def test_tutor_short_session_below_soft_threshold(client, captcha_enabled, who):
    with env_var("CAPTCHA_ENABLED", captcha_enabled), groq_key(FAKE_KEY), FakeGroq().active():
        reset_limiters()
        headers = guest_headers() if who == "guest" else user_headers(client)
        for q in IN_SCOPE[:5]:
            res = tutor_post(client, [{"role": "user", "content": q}], headers=headers)
            assert res.status_code == 200, res.text
            d = res.json()["data"]
            assert d["ai_generated"] is True and d["reply"] == f"Synthetic answer: {q}"


def test_tutor_long_session_with_captcha_disabled(client):
    """More requests than the planned soft threshold (15) behave as recorded when CAPTCHA is off."""
    with env_var("CAPTCHA_ENABLED", "false"), groq_key(FAKE_KEY), FakeGroq().active():
        reset_limiters()
        headers = guest_headers()
        statuses = [
            tutor_post(client, [{"role": "user", "content": IN_SCOPE[i % len(IN_SCOPE)]}], headers=headers).status_code
            for i in range(16)
        ]
    check("tutor/long_session", {"statuses": statuses})


def test_tutor_ignores_unverified_status_header(client):
    """A verified-status header is served as recorded. Unfixed code ignores it; after the fix a
    value from captcha_status.issue for the same client key is accepted with no verifier call."""
    with groq_key(FAKE_KEY), FakeGroq().active():
        reset_limiters()
        res = tutor_post(
            client,
            [{"role": "user", "content": IN_SCOPE[0]}],
            headers={**guest_headers(), "X-Captcha-Verified": "v1.synthetic.9999999999.sig"},
        )
    d = res.json()["data"]
    check("tutor/verified_header", {"status": res.status_code, "ai_generated": d["ai_generated"], "model": d["model"]})


@settings(max_examples=15, deadline=None)
@given(
    question=st.sampled_from(IN_SCOPE),
    prior=st.integers(min_value=0, max_value=3),
    topic=st.one_of(st.none(), st.sampled_from(SAFE_TOPICS)),
)
def test_property_in_scope_questions_reach_the_model(client, question, prior, topic):
    """Property 3: any in-scope question at normal volume gets the model answer unchanged."""
    with groq_key(FAKE_KEY), FakeGroq().active() as groq:
        reset_limiters()
        msgs = []
        for j in range(prior):
            msgs += [
                {"role": "user", "content": IN_SCOPE[j]},
                {"role": "assistant", "content": f"Synthetic earlier answer {j}."},
            ]
        msgs.append({"role": "user", "content": question})
        res = tutor_post(client, msgs, topic=topic, headers=guest_headers())
        assert res.status_code == 200
        d = res.json()["data"]
        assert d["ai_generated"] is True
        idx = IN_SCOPE.index(question)
        assert d["reply"] == _golden["tutor"]["corpus"][str(idx)]["reply"] if not RECORD else True
        assert d["model"] == get_settings().groq_model
        assert groq.calls[-1]["messages"][-1] == {"role": "user", "content": question}


@settings(max_examples=12, deadline=None)
@given(
    ops=st.lists(
        st.sampled_from(["syllabus", "algorithms", "samples", "health", "tutor", "wrong_login"]),
        min_size=1,
        max_size=8,
    )
)
def test_property_mixed_normal_volume_traffic(client, ops):
    """Property 3: random mixes of endpoints at normal volume return the recorded results."""
    with groq_key(FAKE_KEY), FakeGroq().active():
        reset_limiters()
        email, _ = register(client)
        for op in ops:
            if op == "tutor":
                res = tutor_post(client, [{"role": "user", "content": IN_SCOPE[1]}], headers=guest_headers())
                assert res.status_code == 200
            elif op == "wrong_login":
                res = client.post(f"{API}/auth/login", json={"email": email, "password": "Wr0ngPassword1"})
                assert res.status_code == 401
            else:
                path = {"syllabus": "/syllabus", "algorithms": "/algorithms", "samples": "/datasets/samples", "health": "/health"}[op]
                res = client.get(API + path)
                assert res.status_code == 200
                if not RECORD:
                    assert digest(strip_ids(res.json())) == _golden["content"][_key(path)]["body_sha256"]


# ---------------------------------------------------------------- provider mapping (3.4)


def test_tutor_without_key_returns_503(client):
    with groq_key(""):
        res = tutor_post(client, [{"role": "user", "content": IN_SCOPE[0]}], headers=guest_headers())
    check("tutor/no_key", {"status": res.status_code, "message": res.json()["error"]["message"]})
    assert "GROQ" not in res.json()["error"]["message"]


@pytest.mark.parametrize("name,mode", PROVIDER_CASES)
def test_provider_error_mapping(client, name, mode):
    with groq_key(FAKE_KEY), FakeGroq(mode).active():
        reset_limiters()
        res = tutor_post(client, [{"role": "user", "content": IN_SCOPE[0]}], headers=guest_headers())
    check(f"provider/{name}", {"status": res.status_code, "message": res.json()["error"]["message"]})


def test_provider_status_expectations_match_requirements():
    """Requirement 3.4 mapping, independent of the golden file."""
    assert {n: _golden.get("provider", {}).get(n, {}).get("status") for n, _ in PROVIDER_CASES} == {
        "401": 502, "403": 502, "429": 429, "500": 502, "timeout": 504,
    } or RECORD


# ---------------------------------------------------------------- CORS and headers (3.5)


def test_cors_preflight_and_exposed_request_id(client):
    origin = get_settings().cors_origin_list[0]
    pre = client.options(
        f"{API}/tutor/chat",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,x-client-id,content-type",
        },
    )
    allowed = pre.headers.get("access-control-allow-headers", "").lower()
    simple = client.get(f"{API}/health", headers={"Origin": origin})
    check(
        "cors",
        {
            "preflight_status": pre.status_code,
            "allow_origin_echoed": pre.headers.get("access-control-allow-origin") == origin,
            "allows_authorization": "authorization" in allowed or allowed == "*" or "authorization" in allowed.split(","),
            "allows_client_id": "x-client-id" in allowed or allowed == "*",
            "exposes_request_id": "x-request-id" in simple.headers.get("access-control-expose-headers", "").lower(),
            "request_id_header_present": bool(simple.headers.get("x-request-id")),
        },
    )


# ---------------------------------------------------------------- development startup (3.6, 3.10)


def test_development_startup_without_secret_or_captcha_keys():
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            **os.environ,
            "APP_ENV": "development",
            "SECRET_KEY": "",
            "AUTO_MIGRATE": "true",
            "GROQ_API_KEY": "",
            "CAPTCHA_ENABLED": "false",
            "CAPTCHA_SECRET_KEY": "",
            "DATABASE_URL": f"sqlite:///{(Path(tmp) / 'dev.db').as_posix()}",
        }
        code = (
            "import json\n"
            "from fastapi.testclient import TestClient\n"
            "from app.main import app\n"
            "with TestClient(app) as c:\n"
            "    print('RESULT=' + json.dumps({'docs': c.get('/docs').status_code,"
            " 'sections': len(c.get('/api/v1/syllabus').json()['data']['sections']),"
            " 'db': c.get('/api/v1/ready').json()['data']['database']}))\n"
        )
        out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND_DIR, env=env,
                             capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-500:]
    line = next(ln for ln in out.stdout.splitlines() if ln.startswith("RESULT="))
    check("startup/development", json.loads(line[len("RESULT="):]))
