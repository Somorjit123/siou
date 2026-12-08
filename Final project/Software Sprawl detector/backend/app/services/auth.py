"""
Admin authentication for the ShadowScope dashboard.
---------------------------------------------------
Single-admin login (email + password) protecting the dashboard API and
frontend. No extra dependencies required — password hashing uses the
stdlib's PBKDF2-HMAC-SHA256, and session tokens are opaque random strings
kept in a small JSON file next to the other data files so a backend
restart (uvicorn --reload) doesn't silently log the admin out.

Files used (created automatically on first run):
  data/admin_config.json  -> { "email": ..., "salt": ..., "password_hash": ... }
  data/sessions.json      -> { "<token>": "<iso timestamp expiry>", ... }

To set/change the admin login, run:
  cd backend
  python -m app.services.auth set-admin you@example.com "your-password"
"""

import os
import sys
import json
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

SESSION_LIFETIME = timedelta(hours=12)
PBKDF2_ITERATIONS = 200_000


def _admin_config_path(data_dir: str) -> str:
    return os.path.join(data_dir, "admin_config.json")


def _sessions_path(data_dir: str) -> str:
    return os.path.join(data_dir, "sessions.json")


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS
    ).hex()


def set_admin_credentials(data_dir: str, email: str, password: str) -> None:
    """Writes (or overwrites) the single admin account."""
    salt = secrets.token_hex(16)
    config = {
        "email": email.strip().lower(),
        "salt": salt,
        "password_hash": hash_password(password, salt),
    }
    os.makedirs(data_dir, exist_ok=True)
    with open(_admin_config_path(data_dir), "w") as f:
        json.dump(config, f, indent=2)


def load_admin_config(data_dir: str) -> dict | None:
    path = _admin_config_path(data_dir)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def verify_login(data_dir: str, email: str, password: str) -> bool:
    config = load_admin_config(data_dir)
    if config is None:
        return False
    if email.strip().lower() != config["email"]:
        return False
    return hash_password(password, config["salt"]) == config["password_hash"]


def _load_sessions(data_dir: str) -> dict:
    path = _sessions_path(data_dir)
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def _save_sessions(data_dir: str, sessions: dict) -> None:
    with open(_sessions_path(data_dir), "w") as f:
        json.dump(sessions, f, indent=2)


def create_session(data_dir: str) -> tuple[str, str]:
    """Returns (token, iso_expiry)."""
    sessions = _load_sessions(data_dir)
    # opportunistically drop expired tokens
    now = datetime.now(timezone.utc)
    sessions = {t: exp for t, exp in sessions.items() if datetime.fromisoformat(exp) > now}

    token = secrets.token_urlsafe(32)
    expiry = (now + SESSION_LIFETIME).isoformat()
    sessions[token] = expiry
    _save_sessions(data_dir, sessions)
    return token, expiry


def is_valid_session(data_dir: str, token: str | None) -> bool:
    if not token:
        return False
    sessions = _load_sessions(data_dir)
    expiry = sessions.get(token)
    if not expiry:
        return False
    return datetime.fromisoformat(expiry) > datetime.now(timezone.utc)


def invalidate_session(data_dir: str, token: str | None) -> None:
    if not token:
        return
    sessions = _load_sessions(data_dir)
    if token in sessions:
        del sessions[token]
        _save_sessions(data_dir, sessions)


if __name__ == "__main__":
    # Small CLI so you can set the admin login without hand-editing JSON:
    #   python -m app.services.auth set-admin you@example.com "your-password"
    if len(sys.argv) == 4 and sys.argv[1] == "set-admin":
        _, _, email_arg, password_arg = sys.argv
        data_dir = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data")
        set_admin_credentials(data_dir, email_arg, password_arg)
        print(f"Admin credentials set for {email_arg.strip().lower()}")
    else:
        print('Usage: python -m app.services.auth set-admin <email> "<password>"')
