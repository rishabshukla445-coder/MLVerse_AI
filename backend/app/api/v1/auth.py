import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps_captcha import require_captcha
from app.core.config import Settings, get_settings
from app.core.errors import get_request_id
from app.core.security import client_ip, hash_key
from app.db.session import get_db
from app.models import Lesson, LessonProgress, QuizScore, User
from app.schemas.common import Envelope
from app.services.auth import create_token, current_user, hash_password, verify_password
from app.services.ratelimit import RateStore, get_rate_store, rate_limit

logger = logging.getLogger("mlverse")

router = APIRouter(tags=["auth"])
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DUMMY_HASH = hash_password("not-a-real-password")
MIN_PASSWORD_LENGTH = 10
COMMON_PASSWORDS = frozenset({
    "password", "password1", "password12", "password123", "passw0rd123", "1234567890", "12345678901",
    "123456789012", "qwertyuiop", "qwerty12345", "qwerty123456", "abcdefghij", "abc1234567",
    "iloveyou123", "letmein1234", "welcome1234", "welcome123", "admin12345", "administrator1",
    "changeme123", "trustno1234", "monkey12345", "dragon12345", "football123", "baseball123",
    "1q2w3e4r5t", "1qaz2wsx3edc", "password1234", "passw0rd1234", "mlverse1234", "mlverse123",
})


def check_password_policy(password: str, email: str) -> str | None:
    """Return a message when the password breaks the register policy, else None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "Password must contain at least one letter and one digit."
    if password.lower() == email.split("@")[0].lower():
        return "Password must not be the same as your email name."
    if password.lower() in COMMON_PASSWORDS:
        return "That password is too common. Choose a less guessable one."
    return None


def _normalize_email(v: str) -> str:
    v = v.strip().lower()
    if not EMAIL_RE.match(v):
        raise ValueError("Enter a valid email address.")
    return v


class LoginIn(BaseModel):
    """Login keeps a minimal password rule so accounts made under the old policy still work."""

    email: str = Field(max_length=320)
    password: str = Field(min_length=1, max_length=128)
    captcha_token: str | None = Field(default=None, max_length=4096)

    @field_validator("email")
    @classmethod
    def email_ok(cls, v: str) -> str:
        return _normalize_email(v)


class Credentials(BaseModel):
    """Register body. The password policy applies here only."""

    email: str = Field(max_length=320)
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(default="", max_length=120)
    captcha_token: str | None = Field(default=None, max_length=4096)

    @field_validator("email")
    @classmethod
    def email_ok(cls, v: str) -> str:
        return _normalize_email(v)

    @field_validator("password")
    @classmethod
    def password_ok(cls, v: str, info) -> str:
        message = check_password_policy(v, info.data.get("email", ""))
        if message:
            raise ValueError(message)
        return v


# --- lockout ------------------------------------------------------------------------------


def _login_keys(request: Request, email: str, settings: Settings) -> tuple[str, str]:
    return (
        f"ip:{hash_key(client_ip(request, settings), settings)}",
        f"acct:{hash_key(email, settings)}",
    )


def _reject_if_locked(request: Request, keys: tuple[str, ...], store: RateStore) -> None:
    wait = max((store.locked(k) for k in keys), default=0)
    if wait:
        logger.warning("auth_locked request_id=%s key=%s retry_after=%s", get_request_id(request), keys[0], wait)
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Try again later.",
            headers={"Retry-After": str(wait)},
        )


def _record_failure(request: Request, keys: tuple[str, ...], store: RateStore, settings: Settings) -> None:
    for key in keys:
        failures = store.fail(key, settings.auth_lockout_max_seconds)
        if failures >= settings.auth_max_failures:
            seconds = store.lock(key, settings.auth_lockout_base_seconds, settings.auth_lockout_max_seconds)
            logger.warning("auth_lockout request_id=%s key=%s seconds=%s", get_request_id(request), key, seconds)


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str


class AuthOut(BaseModel):
    token: str
    user: UserOut


class ProgressIn(BaseModel):
    completed: list[str] = Field(default=[], max_length=500)
    quiz: dict[str, dict[str, int]] = Field(default={}, max_length=500)


class ProgressOut(BaseModel):
    completed: list[str]
    quiz: dict[str, dict[str, int]]


def _user_out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, display_name=u.display_name or u.email.split("@")[0])


@router.post(
    "/auth/register",
    response_model=Envelope[AuthOut],
    status_code=201,
    dependencies=[Depends(rate_limit("auth_register")), Depends(require_captcha("register"))],
)
def register(body: Credentials, request: Request, db: Session = Depends(get_db)):
    user = User(email=body.email, display_name=body.display_name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from None
    return Envelope(data=AuthOut(token=create_token(user.id), user=_user_out(user)), request_id=get_request_id(request))


@router.post(
    "/auth/login",
    response_model=Envelope[AuthOut],
    dependencies=[Depends(rate_limit("auth_login")), Depends(require_captcha("login"))],
)
def login(
    body: LoginIn,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    store: RateStore = Depends(get_rate_store),
):
    keys = _login_keys(request, body.email, settings)
    _reject_if_locked(request, keys, store)
    user = db.scalar(select(User).where(User.email == body.email))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok:
        _record_failure(request, keys, store, settings)
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    store.clear(keys[1])
    return Envelope(data=AuthOut(token=create_token(user.id), user=_user_out(user)), request_id=get_request_id(request))


@router.get("/auth/me", response_model=Envelope[UserOut])
def me(request: Request, user: User = Depends(current_user)):
    return Envelope(data=_user_out(user), request_id=get_request_id(request))


def _read_progress(db: Session, user: User) -> ProgressOut:
    rows = db.execute(
        select(Lesson.slug).join(LessonProgress, LessonProgress.lesson_id == Lesson.id)
        .where(LessonProgress.user_id == user.id, LessonProgress.status == "completed")
    ).all()
    scores = db.scalars(select(QuizScore).where(QuizScore.user_id == user.id)).all()
    return ProgressOut(completed=sorted(r[0] for r in rows),
                       quiz={s.lesson_slug: {"best": s.best, "total": s.total} for s in scores})


@router.get("/me/progress", response_model=Envelope[ProgressOut])
def get_progress(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return Envelope(data=_read_progress(db, user), request_id=get_request_id(request))


@router.put("/me/progress", response_model=Envelope[ProgressOut])
def merge_progress(body: ProgressIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Merge client progress into the account: completed lessons are unioned, best quiz scores are kept."""
    lessons = {le.slug: le.id for le in db.scalars(select(Lesson).where(Lesson.slug.in_(body.completed or [""]))).all()}
    existing = {p.lesson_id: p for p in db.scalars(select(LessonProgress).where(LessonProgress.user_id == user.id)).all()}
    for slug in body.completed:
        lid = lessons.get(slug)
        if lid is None:
            continue
        if lid in existing:
            existing[lid].status = "completed"
        else:
            db.add(LessonProgress(user_id=user.id, lesson_id=lid, status="completed"))
    saved = {s.lesson_slug: s for s in db.scalars(select(QuizScore).where(QuizScore.user_id == user.id)).all()}
    for slug, sc in body.quiz.items():
        best, total = int(sc.get("best", 0)), int(sc.get("total", 0))
        if total <= 0 or not 0 <= best <= total or len(slug) > 120:
            continue
        if slug in saved:
            if best > saved[slug].best:
                saved[slug].best, saved[slug].total = best, total
        else:
            db.add(QuizScore(user_id=user.id, lesson_slug=slug, best=best, total=total))
    db.commit()
    return Envelope(data=_read_progress(db, user), request_id=get_request_id(request))