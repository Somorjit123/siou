"""
Risk Scoring Engine
--------------------
For every app flagged as 'Unauthorized', compute a risk score (0-100)
based on multiple weighted factors:

  1. Data sensitivity        (how sensitive is the data it touches)
  2. Vendor reputation        (known/reputable vendor vs unknown)
  3. Compliance certification (SOC2/GDPR vs none)
  4. Handles PII/confidential data
  5. Usage spread             (how many employees are using it -
                                more usage = more exposure = higher priority)
  6. Duplicate-tool overlap   (does it overlap with an already
                                whitelisted category -> cost + data-split risk)

Final score buckets into: Low (0-39), Medium (40-69), High (70-100)
"""

import pandas as pd

WEIGHTS = {
    "data_sensitivity": 0.30,
    "vendor_reputation": 0.15,
    "compliance_cert": 0.15,
    "handles_pii": 0.20,
    "usage_spread": 0.10,
    "duplicate_overlap": 0.10,
}

SENSITIVITY_SCORE = {"Low": 20, "Medium": 55, "High": 90}
REPUTATION_SCORE = {"High": 20, "Medium": 55, "Low": 90}  # inverse: low reputation = higher risk
CERT_SCORE = {"SOC2": 20, "GDPR": 30, "None": 90}

# Category overlap map: whitelist category -> apps considered duplicates
CATEGORY_OVERLAP = {
    "Project Management": ["Trello", "Asana", "Monday.com", "ClickUp"],
    "CRM": ["Pipedrive", "HubSpot", "Zoho CRM"],
    "Documentation": ["Notion", "Confluence Cloud"],
}


def compute_usage_spread_score(app_name: str, usage_logs: pd.DataFrame) -> float:
    """More unique employees using an unauthorized app -> higher exposure risk."""
    count = usage_logs[usage_logs["app_name"] == app_name]["employee_email"].nunique()
    total_employees = usage_logs["employee_email"].nunique()
    ratio = count / max(total_employees, 1)
    return min(ratio * 300, 100)  # scaled so even small counts register


def compute_duplicate_overlap_score(app_name: str, whitelist: pd.DataFrame) -> float:
    for category, dup_apps in CATEGORY_OVERLAP.items():
        if app_name in dup_apps:
            if category in whitelist["category"].values:
                return 90  # duplicates a whitelisted category -> high overlap risk
    return 10


def score_app(app_name: str, risk_reference: pd.DataFrame, whitelist: pd.DataFrame,
              usage_logs: pd.DataFrame) -> dict:
    ref_row = risk_reference[risk_reference["app_name"] == app_name]

    if ref_row.empty:
        # Unknown app not in our reference DB -> treat conservatively as medium-high risk
        sensitivity = 70
        reputation = 70
        cert = 70
        pii = 70
    else:
        row = ref_row.iloc[0]
        sensitivity = SENSITIVITY_SCORE.get(row["data_sensitivity"], 70)
        reputation = REPUTATION_SCORE.get(row["vendor_reputation"], 70)
        cert = CERT_SCORE.get(row["compliance_cert"], 70)
        pii = 90 if row["handles_pii_or_confidential"] == "Yes" else 15

    usage_spread = compute_usage_spread_score(app_name, usage_logs)
    duplicate_overlap = compute_duplicate_overlap_score(app_name, whitelist)

    final_score = (
        sensitivity * WEIGHTS["data_sensitivity"]
        + reputation * WEIGHTS["vendor_reputation"]
        + cert * WEIGHTS["compliance_cert"]
        + pii * WEIGHTS["handles_pii"]
        + usage_spread * WEIGHTS["usage_spread"]
        + duplicate_overlap * WEIGHTS["duplicate_overlap"]
    )
    final_score = round(final_score, 1)

    if final_score >= 60:
        level = "High"
    elif final_score >= 35:
        level = "Medium"
    else:
        level = "Low"

    return {
        "app_name": app_name,
        "risk_score": final_score,
        "risk_level": level,
        "is_duplicate_tool": duplicate_overlap >= 90,
    }


def score_all_unauthorized_apps(classified_logs: pd.DataFrame, risk_reference: pd.DataFrame,
                                 whitelist: pd.DataFrame) -> pd.DataFrame:
    unauthorized_apps = classified_logs[
        classified_logs["authorization_status"] == "Unauthorized"
    ]["app_name"].unique()

    results = [
        score_app(app, risk_reference, whitelist, classified_logs)
        for app in unauthorized_apps
    ]
    return pd.DataFrame(results).sort_values("risk_score", ascending=False)
