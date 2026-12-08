"""
Alerting Service
-------------------
Sends a notification the instant a High-risk unauthorized app is detected.

Supports two channels, both OPTIONAL and off by default:
  1. Slack (via an Incoming Webhook URL)
  2. Email (via SMTP, e.g. Gmail with an App Password)

Configuration lives in `data/alert_config.json` (NOT committed to version
control / not included in the zip you hand in — you create it yourself
using `alert_config.example.json` as a template). If that file doesn't
exist, alerting is silently skipped so the rest of the app still works.
"""

import json
import os
import smtplib
from email.mime.text import MIMEText

import requests


def _load_config(data_dir: str) -> dict | None:
    path = os.path.join(data_dir, "alert_config.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def _send_slack(webhook_url: str, event: dict) -> None:
    message = (
        f":rotating_light: *High-Risk Shadow IT Detected*\n"
        f"> *App:* {event['app_name']}\n"
        f"> *User:* {event['employee_email']}\n"
        f"> *Risk Score:* {event.get('risk_score', '?')} ({event.get('risk_level', '?')})\n"
        f"> *Detected via:* {event.get('detected_via', '?')}"
    )
    try:
        requests.post(webhook_url, json={"text": message}, timeout=5)
    except requests.RequestException as e:
        print(f"[alerts] Slack send failed: {e}")


def _send_email(cfg: dict, event: dict) -> None:
    subject = f"[ShadowScope] High-Risk App Detected: {event['app_name']}"
    body = (
        f"A high-risk unauthorized app was just detected.\n\n"
        f"App: {event['app_name']}\n"
        f"User: {event['employee_email']}\n"
        f"Risk Score: {event.get('risk_score', '?')} ({event.get('risk_level', '?')})\n"
        f"Detected via: {event.get('detected_via', '?')}\n"
    )
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = cfg["smtp_user"]
    msg["To"] = cfg["alert_recipient"]

    try:
        with smtplib.SMTP(cfg["smtp_host"], cfg.get("smtp_port", 587)) as server:
            server.starttls()
            server.login(cfg["smtp_user"], cfg["smtp_password"])
            server.send_message(msg)
    except Exception as e:
        print(f"[alerts] Email send failed: {e}")


def maybe_send_alert(data_dir: str, event: dict) -> None:
    """Called after every real-time detection. Sends an alert only if the
    event is High risk AND at least one channel is configured."""
    if event.get("risk_level") != "High":
        return

    cfg = _load_config(data_dir)
    if not cfg:
        return

    if cfg.get("slack_webhook_url"):
        _send_slack(cfg["slack_webhook_url"], event)

    if cfg.get("smtp_host") and cfg.get("alert_recipient"):
        _send_email(cfg, event)
