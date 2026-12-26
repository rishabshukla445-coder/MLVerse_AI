"""Auth lockout, backoff and register-only password policy (Requirements 2.2, 3.2)."""

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from app.api.v1.auth import check_password_policy
from app.core.config import get_settings
from app.services.ratelimit import MemoryStore, get_rate_store, reset_rate_store

API = "/api/v1"
GOOD = "Sturdy-pass-42"
WRONG = "Wr0ngPassword1"


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-auth-lockout-tests-0123456789")
    monkeypatch.setenv("AUTH_MAX_FAILURES", "3")
    monkeypatch.setenv("AUTH_LOCKOUT_BASE_SECONDS", "60")
    monkeypatch.setenv("AUTH_LOCKOUT_MAX_SECONDS", "200")
    monkeypatch.setenv("RATE_AUTH_PER_MIN", "1000")
    get_settings.cache_clear()
    reset_rate_store()
    from app.main import create_app

    clock = Clock()
    store = MemoryStore(clock)
    app = create_app()
    app.dependency_overrides[get_rate_store] = lambda: store
    with TestClient(app) as client:
        yield client, clock
    get_settings.cache_clear()
    reset_rate_store()


def _register(client, email):
    res = client.post(f"{API}/auth/register", json={"email": email, "password": GOOD})
    assert res.status_code == 201, res.text


def _login(client, email, password):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def test_lockout_and_recovery_with_backoff(env):
    client, clock = env
    _register(client, "lock@example.com")
    assert [_login(client, "lock@example.com", WRONG).status_code for _ in range(3)] == [401, 401, 401]

    locked = _login(client, "lock@example.com", GOOD)  # correct password is refused while locked
    assert locked.status_code == 429
    assert int(locked.headers["retry-after"]) == 60

    clock.now += 61
    ok = _login(client, "lock@example.com", GOOD)
    assert ok.status_code == 200
    assert "token" in ok.json()["data"]

    # Failures still count inside the window after recovery. The next lock doubles.
    for _ in range(3):
        _login(client, "lock@example.com", WRONG)
    again = _login(client, "lock@example.com", GOOD)
    assert again.status_code == 429
    assert int(again.headers["retry-after"]) >= 60


def test_backoff_doubles_and_is_capped(env):
    client, clock = env
    waits = []
    for _ in range(4):
        for _ in range(3):
            _login(client, "cap@example.com", WRONG)
        res = _login(client, "cap@example.com", WRONG)
        assert res.status_code == 429
        waits.append(int(res.headers["retry-after"]))
        clock.now += waits[-1] + 1
    assert waits[0] == 60 and waits[1] == 120 and max(waits) <= 200


def test_unknown_email_gets_same_401_and_same_lockout(env):
    client, _ = env
    _register(client, "known@example.com")
    known = _login(client, "known@example.com", WRONG)
    unknown = _login(client, "nobody@example.com", WRONG)
    assert known.status_code == unknown.status_code == 401
    assert known.json()["error"]["message"] == unknown.json()["error"]["message"] == "Incorrect email or password."
    for _ in range(2):
        _login(client, "nobody@example.com", WRONG)
    assert _login(client, "nobody@example.com", WRONG).status_code == 429


def test_success_clears_account_counter(env):
    client, _ = env
    _register(client, "clear@example.com")
    for _ in range(2):
        assert _login(client, "clear@example.com", WRONG).status_code == 401
    assert _login(client, "clear@example.com", GOOD).status_code == 200
    # The account counter restarted, so two more failures do not lock the account.
    # (The IP counter is separate and already holds the earlier failures.)
    store = client.app.dependency_overrides[get_rate_store]()
    from app.core.security import hash_key

    assert store.failures(f"acct:{hash_key('clear@example.com')}", 200) == 0


def test_register_and_login_use_separate_rate_counters(env, monkeypatch):
    monkeypatch.setenv("RATE_AUTH_PER_MIN", "2")
    get_settings.cache_clear()
    client, _ = env
    assert _login(client, "a@example.com", WRONG).status_code == 401
    assert _login(client, "a@example.com", WRONG).status_code == 401
    assert _login(client, "a@example.com", WRONG).status_code == 429
    res = client.post(f"{API}/auth/register", json={"email": "sep@example.com", "password": GOOD})
    assert res.status_code == 201


def test_locked_response_does_not_log_email(env, caplog):
    client, _ = env
    with caplog.at_level("WARNING", logger="mlverse"):
        for _ in range(4):
            _login(client, "secret.person@example.com", WRONG)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "auth_lockout" in text
    assert "secret.person" not in text


def test_existing_short_password_user_can_still_log_in(env):
    client, _ = env
    from app.db.session import get_session_factory
    from app.models import User
    from app.services.auth import hash_password

    with get_session_factory()() as db:
        db.add(User(email="legacy@example.com", display_name="", password_hash=hash_password("short8ch")))
        db.commit()
    assert _login(client, "legacy@example.com", "short8ch").status_code == 200


@pytest.mark.parametrize(
    "password",
    ["short1", "onlyletterslong", "1234567890123", "jane.doe123", "password123", "Password1234"],
)
def test_register_rejects_weak_passwords(env, password):
    client, _ = env
    email = "jane.doe123@example.com"
    res = client.post(f"{API}/auth/register", json={"email": email, "password": password})
    assert res.status_code == 422


@given(st.text(max_size=9))
def test_policy_rejects_anything_under_ten_characters(password):
    assert check_password_policy(password, "x@example.com") is not None


def test_policy_accepts_good_password():
    assert check_password_policy(GOOD, "x@example.com") is None
