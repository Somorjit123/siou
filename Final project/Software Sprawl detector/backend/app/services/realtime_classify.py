"""
Real-Time Single-Event Classifier
-----------------------------------
Wraps the existing whitelist-matching + risk-scoring logic so it can be
applied to ONE incoming event at a time (from the browser extension or
Gmail scanner), instead of a batch CSV.
"""

import pandas as pd
from app.services.detection import is_authorized, load_data
from app.services.risk_scoring import score_app


def classify_single_event(data_dir: str, app_name: str, employee_email: str) -> dict:
    whitelist, usage_logs, risk_reference = load_data(data_dir)
    whitelist_apps = whitelist["app_name"].tolist()

    authorized, matched = is_authorized(app_name, whitelist_apps)
    status = "Authorized" if authorized else "Unauthorized"

    result = {
        "app_name": app_name,
        "employee_email": employee_email,
        "authorization_status": status,
        "matched_whitelist_app": matched if matched else "-",
    }

    if not authorized:
        # Build a tiny single-row usage frame so usage-spread scoring works
        fake_usage = pd.DataFrame([{"app_name": app_name, "employee_email": employee_email}])
        risk = score_app(app_name, risk_reference, whitelist, fake_usage)
        result.update(risk)

    return result
