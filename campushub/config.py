"""Centralized configuration for CampusHub."""

import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")


class Config:
    """Application configuration loaded from environment variables."""

    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
    DATABASE_PATH = str(PROJECT_ROOT / "students.db")
    _raw_db_url = os.environ.get("DATABASE_URL", "").strip()
    DATABASE_URL = (
        "postgresql://" + _raw_db_url[len("postgres://"):]
        if _raw_db_url.startswith("postgres://")
        else _raw_db_url
    )

    # File upload settings (event banners)
    EVENT_UPLOAD_FOLDER = str(PACKAGE_ROOT / "static" / "uploads" / "events")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB max upload
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

    # Email settings for registration OTP emails
    # On Render Free (which blocks SMTP ports 25/465/587), set BREVO_API_KEY to send via HTTPS.
    BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "").strip()
    SMTP_EMAIL = os.environ.get("SMTP_EMAIL", "").strip()
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "").strip()

    # Optional admin credentials & registration setup code
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "").strip().lower()
    ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "")
    ADMIN_SETUP_CODE = os.environ.get("ADMIN_SETUP_CODE", "").strip()

    # Notice scraper cache TTL in seconds
    NOTICE_CACHE_SECONDS = 300
