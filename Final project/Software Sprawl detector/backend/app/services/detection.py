"""
Detection Engine
----------------
Compares detected app-usage logs against the IT-approved whitelist.
Uses exact match first, then fuzzy matching (to catch naming variants
like 'Trello' vs 'trello.com' vs 'Trello Inc').

Any app usage that does not match the whitelist is flagged as
UNAUTHORIZED (Shadow IT candidate).
"""

import pandas as pd
from rapidfuzz import fuzz

FUZZY_MATCH_THRESHOLD = 85  # similarity score (0-100) above which we treat it as a match


def load_data(data_dir: str):
    whitelist = pd.read_csv(f"{data_dir}/whitelist.csv")
    usage_logs = pd.read_csv(f"{data_dir}/usage_logs.csv")
    risk_reference = pd.read_csv(f"{data_dir}/app_risk_reference.csv")
    return whitelist, usage_logs, risk_reference


def is_authorized(app_name: str, whitelist_apps: list[str]) -> tuple[bool, str]:
    """
    Returns (is_authorized, matched_whitelist_app_or_None)
    Step 1: exact (case-insensitive) match
    Step 2: fuzzy match above threshold
    """
    app_name_clean = app_name.strip().lower()

    # Step 1: exact match
    for wl_app in whitelist_apps:
        if app_name_clean == wl_app.strip().lower():
            return True, wl_app

    # Step 2: fuzzy match
    best_score = 0
    best_match = None
    for wl_app in whitelist_apps:
        score = fuzz.token_sort_ratio(app_name_clean, wl_app.lower())
        if score > best_score:
            best_score = score
            best_match = wl_app

    if best_score >= FUZZY_MATCH_THRESHOLD:
        return True, best_match

    return False, None


def classify_usage(data_dir: str) -> pd.DataFrame:
    """
    Main entry point: returns usage_logs enriched with an
    'authorization_status' column: 'Authorized' or 'Unauthorized'.
    """
    whitelist, usage_logs, _ = load_data(data_dir)
    whitelist_apps = whitelist["app_name"].tolist()

    statuses = []
    matched_names = []
    for app in usage_logs["app_name"]:
        authorized, matched = is_authorized(app, whitelist_apps)
        statuses.append("Authorized" if authorized else "Unauthorized")
        matched_names.append(matched if matched else "-")

    usage_logs["authorization_status"] = statuses
    usage_logs["matched_whitelist_app"] = matched_names
    return usage_logs
