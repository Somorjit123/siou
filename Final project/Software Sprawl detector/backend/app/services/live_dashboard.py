"""
Live-Only Dashboard Summary
------------------------------
Computes the same stats as the batch dashboard (risk scores, spend,
counts) but ONLY from real-time events that actually came in through
the browser extension or Gmail scanner (live_detections.json).

No pre-seeded/simulated usage data is used here at all — if nothing has
been detected yet, everything is empty/zero, which is correct.
"""

import pandas as pd
from app.services.detection import load_data
from app.services.risk_scoring import score_app


def build_live_dashboard(data_dir: str, live_events: list[dict]) -> dict:
    whitelist, _, risk_reference = load_data(data_dir)

    if not live_events:
        return {
            "total_apps_detected": 0,
            "unauthorized_apps_count": 0,
            "authorized_apps_count": 0,
            "risk_scores": [],
            "spend_summary": {
                "total_monthly_unauthorized_spend_usd": 0,
                "total_unauthorized_apps": 0,
                "total_affected_employees": 0,
                "per_app_spend": [],
            },
            "events": [],
        }

    events_df = pd.DataFrame(live_events)

    total_apps_detected = events_df["app_name"].nunique()
    unauthorized_df = events_df[events_df["authorization_status"] == "Unauthorized"]
    unauthorized_apps = unauthorized_df["app_name"].unique().tolist()

    # Re-score each unique unauthorized app using ALL its real events so far
    # (usage_spread reflects real employee counts seen live).
    results = []
    for app in unauthorized_apps:
        app_events = unauthorized_df[unauthorized_df["app_name"] == app]
        fake_usage = pd.DataFrame({
            "app_name": app_events["app_name"],
            "employee_email": app_events["employee_email"],
        })
        risk = score_app(app, risk_reference, whitelist, fake_usage)
        # Surface whether an admin has already reviewed/blocked this app
        admin_actions = app_events["admin_action"].dropna().unique().tolist() if "admin_action" in app_events else []
        risk["admin_action"] = "blocked" if "blocked" in admin_actions else None
        results.append(risk)

    risk_scores_df = pd.DataFrame(results).sort_values("risk_score", ascending=False) if results else pd.DataFrame()

    total_affected_employees = unauthorized_df["employee_email"].nunique() if not unauthorized_df.empty else 0

    return {
        "total_apps_detected": int(total_apps_detected),
        "unauthorized_apps_count": len(unauthorized_apps),
        "authorized_apps_count": int(total_apps_detected) - len(unauthorized_apps),
        "risk_scores": risk_scores_df.to_dict(orient="records") if not risk_scores_df.empty else [],
        "spend_summary": {
            "total_monthly_unauthorized_spend_usd": 0,
            "total_unauthorized_apps": len(unauthorized_apps),
            "total_affected_employees": int(total_affected_employees),
            "per_app_spend": [],
        },
        "events": live_events,
    }
