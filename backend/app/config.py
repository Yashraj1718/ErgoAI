"""
Application settings, read once from environment variables (backend/.env in
development). Invalid or missing required values stop the app at startup
with a clear message, instead of failing later on the first request.
"""

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


class ConfigError(RuntimeError):
    """Raised when the environment is missing or has an invalid setting."""


@dataclass(frozen=True)
class Settings:
    app_env: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    gemini_api_key: str | None
    gemini_model: str
    allowed_origins: tuple[str, ...]
    # Fixed policy values (not secrets) live here so they are easy to find.
    session_absolute_days: int = 14
    session_idle_days: int = 7
    max_body_bytes: int = 16 * 1024
    monitoring_timeout_seconds: int = 300

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def cookie_secure(self) -> bool:
        # Browsers only send Secure cookies over HTTPS. Local development
        # runs on plain http://localhost, so Secure is relaxed there only.
        return not self.is_development

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key)


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required environment variable {name}. See backend/.env.example.")
    return value


def load_settings() -> Settings:
    load_dotenv()

    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    if app_env not in {"development", "production"}:
        raise ConfigError("APP_ENV must be 'development' or 'production'.")

    try:
        db_port = int(os.environ.get("DB_PORT", "3306"))
    except ValueError as e:
        raise ConfigError("DB_PORT must be a number.") from e

    origins = tuple(
        o.strip().rstrip("/") for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()
    )
    if not origins:
        raise ConfigError("ALLOWED_ORIGINS must list at least one origin, e.g. http://localhost:5173")

    return Settings(
        app_env=app_env,
        db_host=os.environ.get("DB_HOST", "127.0.0.1").strip(),
        db_port=db_port,
        db_name=_required("DB_NAME"),
        db_user=_required("DB_USER"),
        db_password=_required("DB_PASSWORD"),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip() or None,
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.6-flash").strip(),
        allowed_origins=origins,
    )


@lru_cache
def get_settings() -> Settings:
    return load_settings()
