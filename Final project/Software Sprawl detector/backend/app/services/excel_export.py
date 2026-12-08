"""
Excel Export
-------------
Builds a downloadable .xlsx report listing every unauthorized-app
detection (seeded usage_logs.csv + live extension/Gmail-scanner events),
enriched with the student's name/department from student_directory.csv.
"""

import io
import pandas as pd

from app.services.student_directory import lookup


def build_activity_workbook(data_dir: str, classified_usage: pd.DataFrame, live_events: list[dict]) -> bytes:
    rows = []

    for _, r in classified_usage.iterrows():
        info = lookup(data_dir, r.get("employee_email", ""))
        rows.append({
            "Student Name": r.get("employee_name") or info["student_name"],
            "Student Email": r.get("employee_email"),
            "Department": info["department"],
            "App Name": r.get("app_name"),
            "Detected Via": r.get("detected_via"),
            "Timestamp": r.get("timestamp"),
            "Status": r.get("authorization_status"),
        })

    for e in live_events:
        info = lookup(data_dir, e.get("employee_email", ""))
        rows.append({
            "Student Name": info["student_name"],
            "Student Email": e.get("employee_email"),
            "Department": info["department"],
            "App Name": e.get("app_name"),
            "Detected Via": e.get("detected_via"),
            "Timestamp": e.get("received_at"),
            "Status": e.get("authorization_status"),
            "Risk Level": e.get("risk_level", ""),
            "Source URL": e.get("source_url", ""),
        })

    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=[
            "Student Name", "Student Email", "Department", "App Name",
            "Detected Via", "Timestamp", "Status", "Risk Level", "Source URL",
        ])

    df = df.sort_values(by="Student Name", na_position="last")

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Student App Activity")
        worksheet = writer.sheets["Student App Activity"]
        for i, col in enumerate(df.columns, start=1):
            max_len = max([len(str(col))] + [len(str(v)) for v in df[col].astype(str).tolist()])
            worksheet.column_dimensions[worksheet.cell(row=1, column=i).column_letter].width = min(max_len + 3, 45)

    buffer.seek(0)
    return buffer.getvalue()
