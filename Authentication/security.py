"""Secure password hashing (scrypt) and HMAC-backed DB session tokens for FashionZone 04."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from Backend.config import Settings
from Database.db import db_session, row_to_dict

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 64


def hash_password(plain_password: str) -> str:
    if not isinstance(plain_password, str) or len(plain_password) < 6:
        raise ValueError("Password must be at least 6 characters.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        plain_password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(derived).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = base64.b64decode(parts[4].encode("ascii"))
        expected = base64.b64decode(parts[5].encode("ascii"))
        derived = hashlib.scrypt(
            plain_password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hmac.new(
        Settings.SESSION_SECRET.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_admin_session(admin_id: int, user_agent: str = "", ip_address: str = "") -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(36)
    t_hash = hash_token(raw_token)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=Settings.SESSION_TTL_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO admin_sessions (admin_id, token_hash, user_agent, ip_address, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (admin_id, t_hash, (user_agent or "")[:240], (ip_address or "")[:64], expires_at),
        )
        conn.execute("UPDATE admins SET last_login_at = datetime('now') WHERE id = ?", (admin_id,))
    return raw_token, expires_at


def revoke_admin_session(raw_token: str) -> None:
    if not raw_token:
        return
    t_hash = hash_token(raw_token)
    with db_session() as conn:
        conn.execute("DELETE FROM admin_sessions WHERE token_hash = ?", (t_hash,))


def get_admin_from_token(raw_token: str) -> dict | None:
    if not raw_token:
        return None
    t_hash = hash_token(raw_token)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT a.id, a.name, a.email, a.role, a.is_active, a.last_login_at, s.expires_at
            FROM admin_sessions s
            JOIN admins a ON a.id = s.admin_id
            WHERE s.token_hash = ? AND s.expires_at > ? AND a.is_active = 1
            """,
            (t_hash, now_str),
        ).fetchone()
    return row_to_dict(row)


def cleanup_expired_sessions() -> None:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with db_session() as conn:
        conn.execute("DELETE FROM admin_sessions WHERE expires_at <= ?", (now_str,))
