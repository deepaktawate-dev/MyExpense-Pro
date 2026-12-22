import os
from pathlib import Path
from datetime import timedelta

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from the project root.
# Existing system environment variables take priority.
load_dotenv(BASE_DIR / ".env", override=False)


class Config:

    # --------------------------------
    # Application environment
    # --------------------------------

    APP_ENV = os.getenv(
        "APP_ENV",
        "development"
    ).strip().lower()

    # --------------------------------
    # Security
    # --------------------------------

    SECRET_KEY = os.getenv("SECRET_KEY")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_SECURE = (
        os.getenv(
            "SESSION_COOKIE_SECURE",
            "false"
        ).strip().lower() == "true"
    )

    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    REMEMBER_COOKIE_REFRESH_EACH_REQUEST = False

    SESSION_PROTECTION = "basic"

    # --------------------------------
    # CSRF protection
    # --------------------------------

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600
    WTF_CSRF_SSL_STRICT = True

    # --------------------------------
    # Database
    # --------------------------------

    DATABASE_URL = os.getenv("DATABASE_URL")

    # PostgreSQL URL normalization for Psycopg 3.
    if DATABASE_URL:

        if DATABASE_URL.startswith("postgres://"):
            DATABASE_URL = DATABASE_URL.replace(
                "postgres://",
                "postgresql+psycopg://",
                1
            )

        elif DATABASE_URL.startswith("postgresql://"):
            DATABASE_URL = DATABASE_URL.replace(
                "postgresql://",
                "postgresql+psycopg://",
                1
            )

    SQLALCHEMY_DATABASE_URI = (
        DATABASE_URL or "sqlite:///myexpense.db"
    )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True
    }
    # --------------------------------
    # Request limits
    # --------------------------------

    MAX_CONTENT_LENGTH = 2 * 1024 * 1024

    # --------------------------------
    # Rate limiting
    # --------------------------------

    RATELIMIT_ENABLED = True

    RATELIMIT_STORAGE_URI = os.getenv(
        "RATELIMIT_STORAGE_URI",
        "memory://"
    ).strip()

    RATELIMIT_HEADERS_ENABLED = True