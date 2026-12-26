import hashlib
import hmac
import logging
import os
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import User

logger = logging.getLogger("mlverse")
TOKEN_DAYS = 7
_DEV_SECRET = secrets.token_urlsafe(32)  # regenerated per process; dev tokens reset on restart


def _secret() -> str:
    s = get_settings()
    if s.secret_key:
        return s.secret_key
    if s.app_env == "production":
        raise RuntimeError("SECRET_KEY is required in production")
    return _DEV_SECRET


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except ValueError:
        return False


def create_token(user_id: int) -> str:
    payload = {"sub": str(user_id), "exp": datetime.now(UTC) + timedelta(days=TOKEN_DAYS)}
    return jwt.encode(payload, _secret(), algorithm="HS256")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Sign in to use this feature.")
    try:
        data = jwt.decode(header[7:], _secret(), algorithms=["HS256"])
        user = db.scalar(select(User).where(User.id == int(data["sub"])))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.") from None
    if user is None:
        raise HTTPException(status_code=401, detail="Account not found.")
    return user