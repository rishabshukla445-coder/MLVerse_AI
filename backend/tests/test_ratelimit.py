"""Rate-limit stores, the `rate_limit` dependency and migration 0003 (Requirements 2.1, 3.1)."""

import importlib.util
import logging
import threading
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hsettings
from hypothesis import strategies as st
from sqlalchemy import create_engine, inspect

from app.core.config import get_settings
from app.db.base import Base
from app.services.ratelimit import (
    DbStore,
    MemoryStore,
    get_rate_store,
    reset_rate_store,
)


class Clock:
    def __init__(self, now: float = 1_000_000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "rl.db"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(engine)
    engine.dispose()
    return path


def _engine(path):
    return create_engine(f"sqlite:///{path.as_posix()}", connect_args={"timeout": 30})


@pytest.fixture(params=["memory", "db"])
def store_factory(request, db_path):
    """Returns make(clock) -> store, for both backends."""

    def make(clock):
        if request.param == "memory":
            return MemoryStore(clock)
        return DbStore(_engine(db_path), clock)

    return make


# ------------------------------------------------------------------ store behavior


def test_hit_allows_up_to_limit_then_blocks(store_factory):
    clock = Clock()
    store = store_factory(clock)
    results = [store.hit("k", 60, 3)[0] for _ in range(5)]
    assert results == [True, True, True, False, False]


def test_window_expiry_restores_capacity(store_factory):
    clock = Clock()
    store = store_factory(clock)
    for _ in range(3):
        assert store.hit("k", 60, 3)[0]
    assert not store.hit("k", 60, 3)[0]
    clock.advance(59)
    assert not store.hit("k", 60, 3)[0]
    clock.advance(1)
    assert store.hit("k", 60, 3) == (True, 0)


def test_retry_after_is_accurate(store_factory):
    clock = Clock()
    store = store_factory(clock)
    for _ in range(2):
        store.hit("k", 60, 2)
    assert store.hit("k", 60, 2) == (False, 60)
    clock.advance(25)
    assert store.hit("k", 60, 2) == (False, 35)
    clock.advance(34.5)
    assert store.hit("k", 60, 2) == (False, 1)  # rounds up, never 0
    clock.advance(0.5)
    assert store.hit("k", 60, 2)[0]


def test_keys_are_independent(store_factory):
    store = store_factory(Clock())
    assert store.hit("a", 60, 1)[0]
    assert not store.hit("a", 60, 1)[0]
    assert store.hit("b", 60, 1)[0]


@pytest.mark.parametrize("backend", ["memory", "db"])
def test_concurrent_hits_are_counted_atomically(backend, db_path):
    clock = Clock()
    shared_memory = MemoryStore(clock)
    # Db: one store per thread (separate connections), like separate workers.
    allowed = []
    lock = threading.Lock()

    def worker():
        store = shared_memory if backend == "memory" else DbStore(_engine(db_path), clock)
        for _ in range(10):
            ok, _ = store.hit("shared", 60, 40)
            with lock:
                allowed.append(ok)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(allowed) == 80
    assert sum(allowed) == 40


def test_failure_counter_and_clear(store_factory):
    clock = Clock()
    store = store_factory(clock)
    assert [store.fail("acct", 600) for _ in range(3)] == [1, 2, 3]
    assert store.failures("acct", 600) == 3
    clock.advance(601)
    assert store.failures("acct", 600) == 0
    store.fail("acct", 600)
    store.clear("acct")
    assert store.failures("acct", 600) == 0


def test_lockout_backs_off_exponentially_and_expires(store_factory):
    clock = Clock()
    store = store_factory(clock)
    assert store.locked("acct") == 0
    assert store.lock("acct", 60, 200) == 60
    assert store.locked("acct") == 60
    clock.advance(20)
    assert store.locked("acct") == 40
    clock.advance(40)
    assert store.locked("acct") == 0
    assert store.lock("acct", 60, 200) == 120
    clock.advance(120)
    assert store.lock("acct", 60, 200) == 200  # capped
    assert store.lock("acct", 60, 200) == 200


def test_hits_and_failures_do_not_share_counters(store_factory):
    store = store_factory(Clock())
    store.hit("k", 60, 5)
    assert store.failures("k", 60) == 0
    store.fail("k", 60)
    store.fail("k", 60)
    assert store.hit("k", 60, 2)[0]  # one earlier hit plus this one; failures not counted
    assert not store.hit("k", 60, 2)[0]


@given(
    limit=st.integers(1, 6),
    steps=st.lists(st.tuples(st.integers(0, 2), st.floats(0, 70)), min_size=1, max_size=25),
)
@hsettings(max_examples=40, deadline=None)
def test_memory_and_db_agree_within_a_window(limit, steps, tmp_path_factory):
    """Parity under one clock. Steps stay inside one 100s window so sliding and fixed agree."""
    path = tmp_path_factory.mktemp("parity") / "p.db"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(engine)
    clock = Clock()
    mem, db = MemoryStore(clock), DbStore(engine, clock)
    start = clock.now
    for key_i, offset in sorted(steps, key=lambda s: s[1]):
        clock.now = start + offset
        # Allowed flag and Retry-After must both agree
        assert mem.hit(f"k{key_i}", 100, limit) == db.hit(f"k{key_i}", 100, limit)
    engine.dispose()


# ------------------------------------------------------------------ sharing and migration


def test_two_workers_share_one_database(db_path):
    clock = Clock()
    a, b = DbStore(_engine(db_path), clock), DbStore(_engine(db_path), clock)
    results = [a.hit("k", 60, 4)[0], b.hit("k", 60, 4)[0], a.hit("k", 60, 4)[0], b.hit("k", 60, 4)[0]]
    assert results == [True] * 4
    assert not a.hit("k", 60, 4)[0]
    assert not b.hit("k", 60, 4)[0]
    a.lock("acct", 60, 600)
    assert b.locked("acct") == 60


def test_state_survives_restart(db_path):
    clock = Clock()
    DbStore(_engine(db_path), clock).hit("k", 60, 1)
    assert not DbStore(_engine(db_path), clock).hit("k", 60, 1)[0]


def test_migration_0003_upgrade_and_downgrade(tmp_path):
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0003_rate_limits.py"
    spec = importlib.util.spec_from_file_location("migration_0003", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision == "0003" and module.down_revision == "0002"

    engine = create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
        insp = inspect(conn)
        assert {c["name"] for c in insp.get_columns("rate_counters")} == {"key", "window_start", "count"}
        assert {c["name"] for c in insp.get_columns("lockouts")} == {"key", "until", "strikes"}
        with Operations.context(MigrationContext.configure(conn)):
            module.downgrade()
        assert not {"rate_counters", "lockouts"} & set(inspect(conn).get_table_names())


# ------------------------------------------------------------------ the dependency


@pytest.fixture
def limited_app(monkeypatch):
    monkeypatch.setenv("RATE_EXPLORER_PER_MIN", "3")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-rate-limit-tests-0123456789")
    get_settings.cache_clear()
    reset_rate_store()
    from app.main import create_app

    app = create_app()
    yield app
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    reset_rate_store()


def _run(client, headers=None):
    return client.post("/api/v1/explorer/run", json={}, headers=headers or {})


def test_dependency_blocks_with_retry_after_and_safe_log(limited_app, caplog):
    with TestClient(limited_app) as client:
        statuses = [_run(client).status_code for _ in range(3)]
        assert 429 not in statuses
        with caplog.at_level(logging.WARNING, logger="mlverse"):
            res = _run(client)
        assert res.status_code == 429
        assert 1 <= int(res.headers["retry-after"]) <= 60
        assert res.json()["error"]["code"] == "http_error"
        record = next(r.getMessage() for r in caplog.records if "rate_limited" in r.getMessage())
        assert "endpoint=explorer" in record and "request_id=" in record
        assert "testclient" not in record and "127.0.0.1" not in record


def test_rotating_client_ids_does_not_evade_ip_limit(limited_app):
    with TestClient(limited_app) as client:
        statuses = [
            _run(client, {"X-Client-ID": f"guest-client-{i:010d}"}).status_code for i in range(6)
        ]
    assert statuses[:3].count(429) == 0
    assert 429 in statuses[3:]


def test_guest_owner_is_limited_across_ips(limited_app):
    """The owner key limits one guest ID even when the IP key has capacity."""
    from app.services.ratelimit import limit_keys

    class Req:
        def __init__(self, ip):
            self.headers = {"x-client-id": "guest-client-0000000001"}
            self.client = type("C", (), {"host": ip})()

    settings = get_settings()
    keys_a, keys_b = limit_keys(Req("10.0.0.1"), settings), limit_keys(Req("10.0.0.2"), settings)
    assert keys_a[0] != keys_b[0]
    assert keys_a[1] == keys_b[1] and keys_a[1].startswith("owner:")


def test_other_endpoints_without_limit_are_untouched(limited_app):
    with TestClient(limited_app) as client:
        assert all(client.get("/api/v1/health").status_code == 200 for _ in range(10))
        assert all(client.get("/api/v1/algorithms").status_code == 200 for _ in range(10))


def test_two_app_instances_share_one_database_limit(tmp_path, monkeypatch):
    path = tmp_path / "shared.db"
    engine_a, engine_b = _engine(path), _engine(path)
    Base.metadata.create_all(engine_a)
    monkeypatch.setenv("RATE_EXPLORER_PER_MIN", "4")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-rate-limit-tests-0123456789")
    get_settings.cache_clear()
    from app.main import create_app

    app_a, app_b = create_app(), create_app()
    app_a.dependency_overrides[get_rate_store] = lambda: DbStore(engine_a)
    app_b.dependency_overrides[get_rate_store] = lambda: DbStore(engine_b)
    try:
        with TestClient(app_a) as a, TestClient(app_b) as b:
            statuses = []
            for _ in range(4):
                statuses.append(_run(a).status_code)
                statuses.append(_run(b).status_code)
        assert statuses.count(429) == 4
        assert statuses[:4].count(429) == 0
    finally:
        get_settings.cache_clear()
        engine_a.dispose()
        engine_b.dispose()
