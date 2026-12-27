"""Backend configuration and .env loader for FashionZone 04."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "Frontend"
ADMIN_DIR = BASE_DIR / "Admin"
DATABASE_DIR = BASE_DIR / "Database"
ASSETS_DIR = BASE_DIR / "Assets"
IMAGES_DIR = ASSETS_DIR / "images"
UPLOADS_DIR = ASSETS_DIR / "uploads"
SECRET_FILE = DATABASE_DIR / ".runtime_secret"


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")


def _resolve_session_secret() -> str:
    env_secret = os.environ.get("SESSION_SECRET", "").strip()
    if env_secret and env_secret != "change-me-to-a-long-random-secret-key-at-least-32-chars":
        return env_secret
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    if SECRET_FILE.exists():
        stored = SECRET_FILE.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored
    generated = secrets.token_hex(32)
    SECRET_FILE.write_text(generated, encoding="utf-8")
    try:
        os.chmod(SECRET_FILE, 0o600)
    except OSError:
        pass
    return generated


def _is_real_credential(value: str) -> bool:
    v = (value or "").strip()
    if not v:
        return False
    lowered = v.lower()
    placeholders = ("your_", "change-me", "placeholder", "example", "xxx", "todo")
    return not any(p in lowered for p in placeholders)


class Settings:
    HOST: str = os.environ.get("HOST", "127.0.0.1")
    PORT: int = int(os.environ.get("PORT", "5000"))
    APP_ENV: str = os.environ.get("APP_ENV", "development")

    _raw_db_path = os.environ.get("DB_PATH", "Database/fashionzone04.db")
    DB_PATH: Path = (BASE_DIR / _raw_db_path) if not os.path.isabs(_raw_db_path) else Path(_raw_db_path)

    SESSION_SECRET: str = _resolve_session_secret()
    SESSION_TTL_HOURS: int = int(os.environ.get("SESSION_TTL_HOURS", "24"))

    CORS_ALLOWED_ORIGINS: list[str] = [
        o.strip() for o in os.environ.get(
            "CORS_ALLOWED_ORIGINS",
            f"http://127.0.0.1:{PORT},http://localhost:{PORT}",
        ).split(",") if o.strip()
    ]

    ADMIN_NAME: str = os.environ.get("ADMIN_NAME", "FashionZone 04 Admin")
    ADMIN_EMAIL: str = os.environ.get("ADMIN_EMAIL", "admin@fashionzone04.in")
    ADMIN_PASSWORD: str = os.environ.get("ADMIN_PASSWORD", "Admin@FZ04!")

    STORE_NAME: str = os.environ.get("STORE_NAME", "FashionZone 04")
    STORE_TAGLINE: str = os.environ.get("STORE_TAGLINE", "Mens Wear")
    STORE_PHONE: str = os.environ.get("STORE_PHONE", "+91 93476 25946")
    STORE_INSTAGRAM: str = os.environ.get("STORE_INSTAGRAM", "https://www.instagram.com/fashion._.zone_04/")
    STORE_ADDRESS: str = os.environ.get(
        "STORE_ADDRESS",
        "Hyderguda Pillar No. 143, Near Vignan College, Pochamma Temple, Hyderabad, Telangana",
    )

    RAZORPAY_KEY_ID: str = os.environ.get("RAZORPAY_KEY_ID", "").strip()
    RAZORPAY_KEY_SECRET: str = os.environ.get("RAZORPAY_KEY_SECRET", "").strip()
    RAZORPAY_WEBHOOK_SECRET: str = os.environ.get("RAZORPAY_WEBHOOK_SECRET", "").strip()

    SHIPROCKET_EMAIL: str = os.environ.get("SHIPROCKET_EMAIL", "").strip()
    SHIPROCKET_PASSWORD: str = os.environ.get("SHIPROCKET_PASSWORD", "").strip()
    SHIPROCKET_PICKUP_LOCATION: str = os.environ.get("SHIPROCKET_PICKUP_LOCATION", "Primary").strip()
    SHIPROCKET_PICKUP_PINCODE: str = os.environ.get("SHIPROCKET_PICKUP_PINCODE", "500029").strip()

    @classmethod
    def razorpay_configured(cls) -> bool:
        return _is_real_credential(cls.RAZORPAY_KEY_ID) and _is_real_credential(cls.RAZORPAY_KEY_SECRET)

    @classmethod
    def razorpay_webhook_configured(cls) -> bool:
        return _is_real_credential(cls.RAZORPAY_WEBHOOK_SECRET)

    @classmethod
    def shiprocket_configured(cls) -> bool:
        return _is_real_credential(cls.SHIPROCKET_EMAIL) and _is_real_credential(cls.SHIPROCKET_PASSWORD)

    @classmethod
    def integrations_status(cls) -> dict:
        return {
            "razorpay": {
                "configured": cls.razorpay_configured(),
                "webhook_configured": cls.razorpay_webhook_configured(),
                "mode": "test" if cls.RAZORPAY_KEY_ID.startswith("rzp_test_") else ("live" if cls.razorpay_configured() else "not_configured"),
                "key_id": cls.RAZORPAY_KEY_ID if cls.razorpay_configured() else "",
            },
            "shiprocket": {
                "configured": cls.shiprocket_configured(),
                "pickup_location": cls.SHIPROCKET_PICKUP_LOCATION,
                "pickup_pincode": cls.SHIPROCKET_PICKUP_PINCODE,
                "mode": "configured" if cls.shiprocket_configured() else "not_configured",
            },
        }


UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
