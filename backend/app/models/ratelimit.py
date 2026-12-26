"""Tables behind the database-backed rate limiter (see app/services/ratelimit.py)."""

from sqlalchemy import Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RateCounter(Base):
    """Request counter for one key. The window starts at `window_start` (epoch seconds)."""

    __tablename__ = "rate_counters"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    window_start: Mapped[float] = mapped_column(Float(53), nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Lockout(Base):
    """Temporary lockout for one key. `strikes` drives the exponential backoff."""

    __tablename__ = "lockouts"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    until: Mapped[float] = mapped_column(Float(53), nullable=False)
    strikes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
