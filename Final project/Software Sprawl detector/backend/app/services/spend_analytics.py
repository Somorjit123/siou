"""
Spend Analytics
----------------
Calculates:
  1. Total monthly spend on unauthorized apps
  2. Per-app spend (cost x number of users)
  3. Potential savings from duplicate/overlapping tools
"""

import pandas as pd


def compute_spend_summary(classified_logs: pd.DataFrame) -> dict:
    unauthorized = classified_logs[classified_logs["authorization_status"] == "Unauthorized"]

    per_app_spend = (
        unauthorized.groupby("app_name")["monthly_cost_usd"]
        .sum()
        .reset_index()
        .sort_values("monthly_cost_usd", ascending=False)
    )

    total_unauthorized_spend = round(unauthorized["monthly_cost_usd"].sum(), 2)
    total_unauthorized_apps = unauthorized["app_name"].nunique()
    total_affected_employees = unauthorized["employee_email"].nunique()

    return {
        "total_monthly_unauthorized_spend_usd": total_unauthorized_spend,
        "total_unauthorized_apps": int(total_unauthorized_apps),
        "total_affected_employees": int(total_affected_employees),
        "per_app_spend": per_app_spend.to_dict(orient="records"),
    }
