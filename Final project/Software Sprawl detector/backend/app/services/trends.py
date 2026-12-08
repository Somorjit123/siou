"""
Detection Trends
------------------
Aggregates live_detections.json by day so the dashboard can show a
historical chart of detection volume over time.
"""

from collections import defaultdict
from datetime import datetime


def compute_daily_trends(live_events: list[dict]) -> list[dict]:
    """
    Returns a list like:
      [{"date": "2026-08-27", "total": 4, "unauthorized": 3, "high_risk": 1}, ...]
    sorted chronologically. Uses each event's `received_at` timestamp.
    """
    by_day = defaultdict(lambda: {"total": 0, "unauthorized": 0, "high_risk": 0})

    for e in live_events:
        received_at = e.get("received_at", "")
        if not received_at:
            continue
        day = received_at[:10]  # "YYYY-MM-DD"
        by_day[day]["total"] += 1
        if e.get("authorization_status") == "Unauthorized":
            by_day[day]["unauthorized"] += 1
        if e.get("risk_level") == "High":
            by_day[day]["high_risk"] += 1

    sorted_days = sorted(by_day.keys())
    return [{"date": d, **by_day[d]} for d in sorted_days]
