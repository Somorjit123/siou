"""
Forgot / Reset Password
-------------------------
This resets the SINGLE admin account (see auth.py) that protects the
dashboard — it is not per-student. When you click "Forgot Password" on
the login screen, a 6-digit code is emailed to whatever address is
configured with `python -m app.services.auth set-admin <email> <password>`,
using the real mailbox you set up in data/email_config.json.

Codes are stored (hashed-ish, just kept server-side) in
data/reset_codes.json with a 10-minute expiry, and are single-use.
"""

import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from threading import Lock

from app.services import auth
from app.services.email_service import send_email, EmailNotConfigured

_LOCK = Lock()
CODE_LIFETIME = timedelta(minutes=10)


def _codes_path(data_dir: str) -> str:
    return os.path.join(data_dir, "reset_codes.json")


def _load_codes(data_dir: str) -> dict:
    path = _codes_path(data_dir)
    if not os.path.exists(path):
        return {}
    with open(path, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def _save_codes(data_dir: str, codes: dict) -> None:
    with open(_codes_path(data_dir), "w") as f:
        json.dump(codes, f, indent=2)


def request_reset(data_dir: str, email: str) -> None:
    """
    If `email` matches the configured admin account, generates a fresh
    6-digit code, stores it, and emails it. Raises EmailNotConfigured if
    data/email_config.json hasn't been set up. Does NOT raise if the
    email doesn't match the admin account — the caller should return the
    same generic success message either way, so this endpoint can't be
    used to probe which email is the admin's.
    """
    config = auth.load_admin_config(data_dir)
    if config is None or email.strip().lower() != config["email"]:
        return  # silently no-op — caller returns a generic response

    code = f"{secrets.randbelow(1_000_000):06d}"
    expiry = (datetime.now(timezone.utc) + CODE_LIFETIME).isoformat()

    with _LOCK:
        codes = _load_codes(data_dir)
        codes[email.strip().lower()] = {"code": code, "expires_at": expiry, "used": False}
        _save_codes(data_dir, codes)

    send_email(
        data_dir,
        to_address=email,
        subject="CampusGuard — Your password reset code",
        body=(
            f"Your CampusGuard admin password reset code is: {code}\n\n"
            f"This code expires in 10 minutes. If you didn't request this, "
            f"you can ignore this email.\n"
        ),
    )


def verify_and_reset(data_dir: str, email: str, code: str, new_password: str) -> bool:
    """Returns True and updates the admin password if the code is valid,
    unexpired, and unused. Returns False otherwise (caller returns 400)."""
    email_key = email.strip().lower()
    with _LOCK:
        codes = _load_codes(data_dir)
        entry = codes.get(email_key)
        if not entry or entry.get("used"):
            return False
        if entry["code"] != code.strip():
            return False
        if datetime.fromisoformat(entry["expires_at"]) < datetime.now(timezone.utc):
            return False

        entry["used"] = True
        _save_codes(data_dir, codes)

    auth.set_admin_credentials(data_dir, email, new_password)
    return True
