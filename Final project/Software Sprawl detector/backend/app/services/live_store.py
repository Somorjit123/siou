"""
Live Detection Store
----------------------
Stores real-time detected app-usage events (from the browser extension
or Gmail scanner) in a JSON file so they persist across backend restarts.
"""

import json
import os
from datetime import datetime
from threading import Lock

_LOCK = Lock()


def _store_path(data_dir: str) -> str:
    return os.path.join(data_dir, "live_detections.json")


def load_live_detections(data_dir: str) -> list[dict]:
    path = _store_path(data_dir)
    if not os.path.exists(path):
        return []
    with open(path, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []


def add_live_detection(data_dir: str, event: dict) -> dict:
    with _LOCK:
        events = load_live_detections(data_dir)
        event["received_at"] = datetime.utcnow().isoformat()
        event["id"] = len(events) + 1
        events.append(event)
        with open(_store_path(data_dir), "w") as f:
            json.dump(events, f, indent=2)
        return event


def clear_live_detections(data_dir: str) -> None:
    with _LOCK:
        with open(_store_path(data_dir), "w") as f:
            json.dump([], f)


def update_events_status_for_app(data_dir: str, app_name: str, admin_action: str) -> int:
    """
    Applies an admin decision (approve/block) to ALL stored events for a
    given app_name. Returns the number of events updated.

    - "approved" -> authorization_status becomes "Authorized"
    - "blocked"  -> authorization_status stays "Unauthorized" but admin_action
                    is set to "blocked" so the UI can show a distinct badge
    """
    with _LOCK:
        events = load_live_detections(data_dir)
        count = 0
        for e in events:
            if e.get("app_name") == app_name:
                e["admin_action"] = admin_action
                if admin_action == "approved":
                    e["authorization_status"] = "Authorized"
                count += 1
        with open(_store_path(data_dir), "w") as f:
            json.dump(events, f, indent=2)
        return count


def approve_app(data_dir: str, app_name: str) -> None:
    """Adds the app to the whitelist CSV so future detections are Authorized,
    and retroactively marks all existing stored events for it as Authorized."""
    from datetime import date
    whitelist_path = os.path.join(data_dir, "whitelist.csv")
    with _LOCK:
        with open(whitelist_path, "a") as f:
            f.write(f"\n{app_name},Admin-Approved,Unknown,All,{date.today().isoformat()}")
    update_events_status_for_app(data_dir, app_name, "approved")


def block_app(data_dir: str, app_name: str) -> None:
    """Marks an app as explicitly reviewed-and-blocked (distinct from a
    plain 'not yet reviewed' unauthorized flag)."""
    update_events_status_for_app(data_dir, app_name, "blocked")
