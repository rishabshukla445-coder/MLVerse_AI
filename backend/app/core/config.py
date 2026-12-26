from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_KEY_LENGTH = 32
WEAK_SECRET_KEYS = frozenset(
    {"secret", "changeme", "change-me", "password", "default", "dev", "development", "test"}
)
CAPTCHA_VERIFY_URLS = {
    "turnstile": "https://challenges.cloudflare.com/turnstile/v0/siteverify",
    "hcaptcha": "https://hcaptcha.com/siteverify",
}


class Settings(BaseSettings):
    """Application settings, loaded from environment variables or a .env file.

    GROQ_API_KEY is optional. The backend must start without it.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "MLVerse AI"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./mlverse.db"
    cors_origins: str = "http://localhost:3000"
    auto_migrate: bool = True

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"

    max_upload_mb: int = Field(default=25, ge=1)
    max_dataset_rows: int = Field(default=100_000, ge=1)
    max_dataset_columns: int = Field(default=200, ge=1)
    max_training_seconds: int = Field(default=120, ge=1)
    dataset_ttl_hours: int = Field(default=24, ge=1)

    secret_key: str = ""

    # Edge and rate limiting
    trusted_proxies: str = ""
    max_body_kb: int = Field(default=256, ge=1)
    rate_limit_backend: Literal["memory", "database"] = "memory"
    rate_tutor_per_min: int = Field(default=20, ge=1)
    rate_auth_per_min: int = Field(default=10, ge=1)
    rate_upload_per_min: int = Field(default=10, ge=1)
    rate_train_per_min: int = Field(default=10, ge=1)
    rate_explorer_per_min: int = Field(default=30, ge=1)
    rate_default_per_min: int = Field(default=120, ge=1)

    # Auth lockout
    auth_max_failures: int = Field(default=5, ge=1)
    auth_lockout_base_seconds: int = Field(default=60, ge=1)
    auth_lockout_max_seconds: int = Field(default=3600, ge=1)

    # Tutor violations
    tutor_violation_threshold: int = Field(default=5, ge=1)
    tutor_violation_window_seconds: int = Field(default=600, ge=1)
    tutor_lockout_seconds: int = Field(default=300, ge=1)

    # CAPTCHA (anti-bot). Disabled by default; required in production.
    captcha_enabled: bool = False
    captcha_provider: str = "turnstile"
    captcha_site_key: str = ""
    captcha_secret_key: SecretStr = SecretStr("")
    # Empty means "use the default URL of the selected provider".
    captcha_verify_url: str = ""
    captcha_verify_timeout: float = Field(default=5, gt=0)
    captcha_login_failure_threshold: int = Field(default=3, ge=1)
    tutor_captcha_soft_threshold: int = Field(default=15, ge=1)
    tutor_captcha_window_seconds: int = Field(default=600, ge=1)
    captcha_verified_ttl: int = Field(default=1800, ge=1)

    cors_allow_headers: str = (
        "Authorization,Content-Type,X-Client-ID,X-Request-ID,"
        "X-Captcha-Token,X-Captcha-Verified"
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Use an empty value as the SQLite default and select the psycopg3 driver."""
        if not value:
            return "sqlite:///./mlverse.db"
        if value.startswith("postgres://"):
            value = "postgresql://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cors_allow_header_list(self) -> list[str]:
        return [h.strip() for h in self.cors_allow_headers.split(",") if h.strip()]

    @property
    def trusted_proxy_list(self) -> list[str]:
        return [p.strip() for p in self.trusted_proxies.split(",") if p.strip()]

    @property
    def effective_captcha_verify_url(self) -> str:
        """Configured verify URL, or the default for the selected provider."""
        if self.captcha_verify_url:
            return self.captcha_verify_url
        return CAPTCHA_VERIFY_URLS.get(self.captcha_provider.strip().lower(), "")

    @property
    def ai_tutor_enabled(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def validate_for_startup(self) -> None:
        """Fail fast on settings that are unsafe in production."""
        if self.app_env == "production":
            if not self.secret_key:
                raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
            if self.is_sqlite:
                raise RuntimeError("DATABASE_URL must point to PostgreSQL in production")
            origins = self.cors_origin_list
            if not origins or "*" in origins:
                raise RuntimeError(
                    "CORS_ORIGINS must be an explicit, non-wildcard list in production"
                )
            if len(self.secret_key) < MIN_SECRET_KEY_LENGTH or (
                self.secret_key.strip().lower() in WEAK_SECRET_KEYS
            ):
                raise RuntimeError(
                    f"SECRET_KEY must be at least {MIN_SECRET_KEY_LENGTH} characters "
                    "and not a known weak value in production"
                )
            if self.rate_limit_backend == "memory":
                raise RuntimeError("RATE_LIMIT_BACKEND must be 'database' in production")
            if not self.captcha_enabled:
                raise RuntimeError("CAPTCHA_ENABLED must be true in production")
            if self.captcha_provider.strip().lower() not in CAPTCHA_VERIFY_URLS:
                raise RuntimeError("CAPTCHA_PROVIDER must be 'turnstile' or 'hcaptcha' in production")
            if not self.captcha_secret_key.get_secret_value():
                raise RuntimeError("CAPTCHA_SECRET_KEY must be set in production")
            if not self.captcha_site_key:
                raise RuntimeError("CAPTCHA_SITE_KEY must be set in production")
            if self.captcha_login_failure_threshold >= self.auth_max_failures:
                raise RuntimeError(
                    "CAPTCHA_LOGIN_FAILURE_THRESHOLD must be lower than AUTH_MAX_FAILURES "
                    "in production"
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
