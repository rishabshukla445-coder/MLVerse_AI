import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_tmp = Path(tempfile.mkdtemp()) / "test.db"
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.as_posix()}"
os.environ["GROQ_API_KEY"] = ""


@pytest.fixture(scope="session")
def client():
    from app.main import app

    # Every request acts as the same browser, like the real frontend does
    with TestClient(app, headers={"X-Client-Id": "test-client-0000000001"}) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_rate_store():
    """Start every test with empty rate-limit counters."""
    from app.services.ratelimit import reset_rate_store

    reset_rate_store()
    yield
