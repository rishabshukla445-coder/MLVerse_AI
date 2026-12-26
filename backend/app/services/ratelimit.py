"""Rate limiting and lockouts.

Two interchangeable stores implement `RateStore`:

* `MemoryStore`: sliding window, guarded by a lock. For development and tests.
* `DbStore`: one atomic upsert per hit, so counts are shared across workers and survive restarts.
  The window starts at the first hit and resets once it has elapsed.

`rate_limit(name)` is a FastAPI dependency factory that applies a named limit per client IP, per
signed-in user and per guest owner. The IP key always applies, so rotating `X-Client-ID` does not
evade the limit.
"""

import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Protocol

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import Engine, case, delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.config import Settings, get_settings
from app.core.errors import get_request_id
from app.core.security import client_ip, hash_key
from app.models.ratelimit import Lockout, RateCounter

logger = logging.getLogger("mlverse")

WINDOW_SECONDS = 60
STALE_SECONDS = 24 * 3600  # rows older than this are expired for any configured window
PURGE_INTERVAL_SECONDS = 300
_MAX_STRIKE_EXPONENT = 30

Clock = Callable[[], float]


class RateStore(Protocol):
    def hit(self, key: str, window: int, limit: int) -> tuple[bool, int]:
        """Count a request. Returns (allowed, retry_after_seconds). Blocked hits return retry_after >= 1."""

    def fail(self, key: str, window: int) -> int:
        """Record a failure and return the number of failures inside the window."""

    def failures(self, key: str, window: int) -> int:
        """Number of recorded failures inside the window."""

    def clear(self, key: str) -> None:
        """Forget the recorded failures for a key (lockouts and strikes are kept)."""

    def lock(self, key: str, base: int, cap: int) -> int:
        """Lock a key for min(base * 2**strikes, cap) seconds and add a strike. Returns the seconds."""

    def locked(self, key: str) -> int:
        """Seconds left on the lockout, or 0 when the key is not locked."""


def _lock_seconds(base: int, cap: int, strikes: int) -> int:
    return int(min(base * 2 ** min(strikes, _MAX_STRIKE_EXPONENT), cap))


def _ceil_seconds(value: float) -> int:
    return max(1, math.ceil(value))


class MemoryStore:
    def __init__(self, clock: Clock = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, tuple[int, deque[float]]] = {}
        self._fails: dict[str, tuple[int, deque[float]]] = {}
        self._locks: dict[str, tuple[float, int]] = {}  # key -> (until, strikes)
        self._last_sweep = clock()

    @staticmethod
    def _prune(q: deque[float], now: float, window: int) -> None:
        while q and q[0] <= now - window:
            q.popleft()

    def _sweep(self, now: float) -> None:
        if now - self._last_sweep < PURGE_INTERVAL_SECONDS:
            return
        self._last_sweep = now
        for table in (self._hits, self._fails):
            for key in list(table):
                window, q = table[key]
                self._prune(q, now, window)
                if not q:
                    del table[key]
        for key in [k for k, (until, _) in self._locks.items() if until < now - STALE_SECONDS]:
            del self._locks[key]

    def hit(self, key: str, window: int, limit: int) -> tuple[bool, int]:
        with self._lock:
            now = self._clock()
            self._sweep(now)
            _, q = self._hits.setdefault(key, (window, deque()))
            self._hits[key] = (window, q)
            self._prune(q, now, window)
            if len(q) >= limit:
                return False, _ceil_seconds(q[0] + window - now)
            q.append(now)
            return True, 0

    def fail(self, key: str, window: int) -> int:
        with self._lock:
            now = self._clock()
            _, q = self._fails.setdefault(key, (window, deque()))
            self._fails[key] = (window, q)
            self._prune(q, now, window)
            q.append(now)
            return len(q)

    def failures(self, key: str, window: int) -> int:
        with self._lock:
            entry = self._fails.get(key)
            if entry is None:
                return 0
            self._prune(entry[1], self._clock(), window)
            return len(entry[1])

    def clear(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)

    def lock(self, key: str, base: int, cap: int) -> int:
        with self._lock:
            now = self._clock()
            _, strikes = self._locks.get(key, (0.0, 0))
            seconds = _lock_seconds(base, cap, strikes)
            self._locks[key] = (now + seconds, strikes + 1)
            return seconds

    def locked(self, key: str) -> int:
        with self._lock:
            entry = self._locks.get(key)
            if entry is None:
                return 0
            remaining = entry[0] - self._clock()
            return _ceil_seconds(remaining) if remaining > 0 else 0


class DbStore:
    """Counters and lockouts in the application database (SQLite or PostgreSQL)."""

    def __init__(self, engine: Engine, clock: Clock = time.time) -> None:
        self._engine = engine
        self._clock = clock
        self._insert = pg_insert if engine.dialect.name == "postgresql" else sqlite_insert
        self._last_purge = 0.0

    def _bump(self, key: str, window: int) -> tuple[int, float]:
        """Atomically add one to the counter, restarting it when its window has elapsed."""
        now = self._clock()
        t = RateCounter.__table__
        expired = t.c.window_start + window <= now
        stmt = (
            self._insert(t)
            .values(key=key, window_start=now, count=1)
            .on_conflict_do_update(
                index_elements=[t.c.key],
                set_={
                    "window_start": case((expired, now), else_=t.c.window_start),
                    "count": case((expired, 1), else_=t.c.count + 1),
                },
            )
            .returning(t.c.count, t.c.window_start)
        )
        with self._engine.begin() as conn:
            count, window_start = conn.execute(stmt).one()
            self._purge(conn, now)
        return count, window_start

    def _purge(self, conn, now: float) -> None:
        if now - self._last_purge < PURGE_INTERVAL_SECONDS:
            return
        self._last_purge = now
        conn.execute(delete(RateCounter).where(RateCounter.window_start < now - STALE_SECONDS))
        conn.execute(delete(Lockout).where(Lockout.until < now - STALE_SECONDS))

    def hit(self, key: str, window: int, limit: int) -> tuple[bool, int]:
        # Blocked hits are counted too. That is harmless: the counter restarts with the window.
        count, window_start = self._bump(key, window)
        if count > limit:
            return False, _ceil_seconds(window_start + window - self._clock())
        return True, 0

    def fail(self, key: str, window: int) -> int:
        return self._bump("f:" + key, window)[0]

    def failures(self, key: str, window: int) -> int:
        t = RateCounter.__table__
        with self._engine.connect() as conn:
            row = conn.execute(
                select(t.c.count).where(t.c.key == "f:" + key, t.c.window_start + window > self._clock())
            ).first()
        return row[0] if row else 0

    def clear(self, key: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(delete(RateCounter).where(RateCounter.key == "f:" + key))

    def lock(self, key: str, base: int, cap: int) -> int:
        now = self._clock()
        t = Lockout.__table__
        with self._engine.begin() as conn:
            row = conn.execute(select(t.c.strikes).where(t.c.key == key)).first()
            seconds = _lock_seconds(base, cap, row[0] if row else 0)
            stmt = (
                self._insert(t)
                .values(key=key, until=now + seconds, strikes=1)
                .on_conflict_do_update(
                    index_elements=[t.c.key],
                    set_={"until": now + seconds, "strikes": t.c.strikes + 1},
                )
            )
            conn.execute(stmt)
        return seconds

    def locked(self, key: str) -> int:
        t = Lockout.__table__
        with self._engine.connect() as conn:
            row = conn.execute(select(t.c.until).where(t.c.key == key)).first()
        remaining = (row[0] - self._clock()) if row else 0
        return _ceil_seconds(remaining) if remaining > 0 else 0


# --- store selection ----------------------------------------------------------------------

_memory_store = MemoryStore()
_db_stores: dict[int, DbStore] = {}
_db_lock = threading.Lock()


def reset_rate_store() -> None:
    """Forget all in-memory counters and cached database stores. Used by tests."""
    global _memory_store
    _memory_store = MemoryStore()
    with _db_lock:
        _db_stores.clear()


def get_rate_store(settings: Settings = Depends(get_settings)) -> RateStore:
    """FastAPI dependency. Tests can replace it through `app.dependency_overrides`."""
    if settings.rate_limit_backend == "database":
        from app.db.session import get_engine

        engine = get_engine()
        with _db_lock:
            store = _db_stores.get(id(engine))
            if store is None:
                store = _db_stores[id(engine)] = DbStore(engine)
        return store
    return _memory_store


# --- the dependency -----------------------------------------------------------------------

_LIMIT_SETTINGS = {
    "tutor": "rate_tutor_per_min",
    "auth_login": "rate_auth_per_min",
    "auth_register": "rate_auth_per_min",
    "captcha_verify": "rate_auth_per_min",
    "upload": "rate_upload_per_min",
    "train": "rate_train_per_min",
    "explorer": "rate_explorer_per_min",
    "default": "rate_default_per_min",
}


def limit_for(name: str, settings: Settings) -> int:
    return getattr(settings, _LIMIT_SETTINGS.get(name, "rate_default_per_min"))


def _user_id(request: Request) -> int | None:
    """The signed-in user from a valid bearer token, else None. Never raises."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    try:
        from app.services.auth import _secret

        return int(jwt.decode(header[7:], _secret(), algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, RuntimeError):
        return None


def limit_keys(request: Request, settings: Settings) -> list[str]:
    """Identity keys to limit: always the IP, plus the user or, for guests, the owner ID."""
    from app.services.ownership import CLIENT_ID_RE

    keys = [f"ip:{hash_key(client_ip(request, settings), settings)}"]
    user_id = _user_id(request)
    if user_id is not None:
        keys.append(f"user:{user_id}")
    else:
        cid = request.headers.get("x-client-id", "")
        if CLIENT_ID_RE.match(cid):
            keys.append(f"owner:{hash_key('guest:' + cid, settings)}")
    return keys


def rate_limit(name: str):
    """Dependency factory: allow `RATE_*_PER_MIN` requests per minute for the named limit."""

    def dependency(
        request: Request,
        settings: Settings = Depends(get_settings),
        store: RateStore = Depends(get_rate_store),
    ) -> None:
        limit = limit_for(name, settings)
        retry_after = 0
        blocked_key = ""
        for key in limit_keys(request, settings):
            allowed, wait = store.hit(f"{name}:{key}", WINDOW_SECONDS, limit)
            if not allowed and wait > retry_after:
                retry_after, blocked_key = wait, key
        if retry_after:
            logger.warning(
                "rate_limited endpoint=%s request_id=%s key=%s retry_after=%s",
                name,
                get_request_id(request),
                blocked_key.split(":", 1)[0] + ":" + hash_key(blocked_key, settings),
                retry_after,
            )
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Wait a moment and try again.",
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
