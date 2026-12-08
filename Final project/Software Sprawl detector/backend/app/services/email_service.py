"""
Email Service
--------------
Small shared helper for sending real emails over SMTP (e.g. Gmail with an
"App Password", Outlook, or your college's SMTP relay).

Configuration lives in `data/email_config.json` (copy
`email_config.example.json` to that path and fill in your own real
mailbox). This file is intentionally NOT pre-filled with any address —
you must put your own working email + app password in there for
password-reset codes to actually be delivered.

If the config file doesn't exist yet, sending raises a clear error so the
UI can tell you to set it up, instead of silently pretending to work.
"""

import json
import os
import smtplib
from email.mime.text import MIMEText


class EmailNotConfigured(Exception):
    pass


def _config_path(data_dir: str) -> str:
    return os.path.join(data_dir, "email_config.json")


def load_email_config(data_dir: str) -> dict | None:
    path = _config_path(data_dir)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def send_email(data_dir: str, to_address: str, subject: str, body: str) -> None:
    """
    Sends a plain-text email using the SMTP creds in data/email_config.json.
    Raises EmailNotConfigured if that file is missing/incomplete, and
    re-raises the underlying smtplib error if the send itself fails
    (bad credentials, blocked port, etc.) so the caller can surface a
    real error instead of pretending the email went out.
    """
    cfg = load_email_config(data_dir)
    required = ("smtp_host", "smtp_user", "smtp_password", "from_address")
    if not cfg or not all(cfg.get(k) for k in required):
        raise EmailNotConfigured(
            "No email account is configured. Copy backend's "
            "email_config.example.json to data/email_config.json and fill "
            "in a real SMTP host/user/app-password/from-address."
        )

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = cfg["from_address"]
    msg["To"] = to_address

    with smtplib.SMTP(cfg["smtp_host"], cfg.get("smtp_port", 587)) as server:
        server.starttls()
        server.login(cfg["smtp_user"], cfg["smtp_password"])
        server.send_message(msg)
