"""
Student Directory
-------------------
A small pre-loaded roster (data/student_directory.csv: student_name,
student_email, department, year) used to:

  1. Attach a readable student name/department to real-time detections
     that only carry an email (the extension reports employee_email only).
  2. Build the "Student Roster" dashboard view and the downloadable
     Excel report.

This is demo/sample data — replace the CSV with your own class list
(or point the Chrome extension's dropdown at it) before using this for
anything real, and let students know the extension is monitoring their
browser before you deploy it on their devices.
"""

import os
import pandas as pd


def load_directory(data_dir: str) -> pd.DataFrame:
    path = os.path.join(data_dir, "student_directory.csv")
    if not os.path.exists(path):
        return pd.DataFrame(columns=["student_name", "student_email", "department", "year"])
    return pd.read_csv(path)


def email_to_student_map(data_dir: str) -> dict:
    directory = load_directory(data_dir)
    return {
        row["student_email"].strip().lower(): {
            "student_name": row["student_name"],
            "department": row["department"],
            "year": row["year"],
        }
        for _, row in directory.iterrows()
    }


def lookup(data_dir: str, email: str) -> dict:
    """Returns {student_name, department, year} for an email, or a
    fallback dict with student_name derived from the email if it's not
    in the directory yet."""
    mapping = email_to_student_map(data_dir)
    key = (email or "").strip().lower()
    if key in mapping:
        return mapping[key]
    guess = key.split("@")[0].replace(".", " ").title() if key else "Unknown"
    return {"student_name": guess or "Unknown", "department": "-", "year": "-"}


def build_roster(data_dir: str, unauthorized_records: list[dict]) -> list[dict]:
    """
    Combines the static roster with however many unauthorized-app records
    we've seen for each student (from BOTH the seeded usage_logs.csv and
    live extension detections — pass the merged list in).
    """
    directory = load_directory(data_dir)
    counts: dict[str, list[str]] = {}
    for rec in unauthorized_records:
        key = (rec.get("employee_email") or "").strip().lower()
        counts.setdefault(key, []).append(rec.get("app_name", "Unknown"))

    roster = []
    for _, row in directory.iterrows():
        key = row["student_email"].strip().lower()
        apps = counts.pop(key, [])
        roster.append({
            "student_name": row["student_name"],
            "student_email": row["student_email"],
            "department": row["department"],
            "year": row["year"],
            "unauthorized_app_count": len(apps),
            "unauthorized_apps": sorted(set(apps)),
        })

    # Anyone flagged who ISN'T in the directory yet still shows up, so
    # nothing silently disappears from the dashboard.
    for key, apps in counts.items():
        roster.append({
            "student_name": key.split("@")[0].replace(".", " ").title(),
            "student_email": key,
            "department": "-",
            "year": "-",
            "unauthorized_app_count": len(apps),
            "unauthorized_apps": sorted(set(apps)),
        })

    roster.sort(key=lambda r: r["unauthorized_app_count"], reverse=True)
    return roster
