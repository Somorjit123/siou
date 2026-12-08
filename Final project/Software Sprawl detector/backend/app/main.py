"""
CampusGuard - Unauthorized Student App Detector - Main API
--------------------------------------------------------------
Endpoints:
  GET  /api/usage              -> all usage logs with authorization status
  GET  /api/unauthorized        -> only unauthorized (unapproved) app entries
  GET  /api/risk-scores         -> risk score for each unauthorized app
  GET  /api/spend-summary       -> cost analytics on unauthorized apps
  GET  /api/dashboard-summary   -> combined summary for the dashboard
  GET  /api/students            -> student roster + unauthorized app counts
  GET  /api/export/excel        -> downloadable .xlsx activity report
  POST /api/forgot-password     -> emails a reset code to the admin's email
  POST /api/reset-password      -> verifies the code and sets a new password
"""

import os
from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import pandas as pd

from app.services.detection import classify_usage, load_data
from app.services.risk_scoring import score_all_unauthorized_apps
from app.services.spend_analytics import compute_spend_summary
from app.services.live_store import (
    add_live_detection, load_live_detections, clear_live_detections,
    approve_app, block_app,
)
from app.services.realtime_classify import classify_single_event
from app.services.live_dashboard import build_live_dashboard
from app.services.alerts import maybe_send_alert
from app.services.trends import compute_daily_trends
from app.services import auth
from app.services import password_reset
from app.services.email_service import EmailNotConfigured
from app.services.student_directory import build_roster
from app.services.excel_export import build_activity_workbook

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")

app = FastAPI(title="CampusGuard - Unauthorized Student App Detector")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def require_admin(authorization: str | None = Header(default=None)):
    """
    Dependency that protects the dashboard endpoints. Expects
    'Authorization: Bearer <token>' from a token issued by /api/login.
    """
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    if not auth.is_valid_session(DATA_DIR, token):
        raise HTTPException(status_code=401, detail="Not authenticated")
    return token


class LoginRequest(BaseModel):
    email: str
    password: str


@app.post("/api/login")
def login(req: LoginRequest):
    if auth.load_admin_config(DATA_DIR) is None:
        raise HTTPException(
            status_code=500,
            detail=(
                "No admin account is configured yet. Run: cd backend && "
                'python -m app.services.auth set-admin you@example.com "your-password"'
            ),
        )
    if not auth.verify_login(DATA_DIR, req.email, req.password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token, expires_at = auth.create_session(DATA_DIR)
    return {"token": token, "expires_at": expires_at}


@app.post("/api/logout")
def logout(authorization: str | None = Header(default=None)):
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    auth.invalidate_session(DATA_DIR, token)
    return {"status": "logged_out"}


@app.get("/api/verify-token")
def verify_token(_: str = Depends(require_admin)):
    return {"valid": True}


class ForgotPasswordRequest(BaseModel):
    email: str


@app.post("/api/forgot-password")
def forgot_password(req: ForgotPasswordRequest):
    """
    Emails a 6-digit reset code to the admin's real email address (the
    one you set with `python -m app.services.auth set-admin <email> ...`
    and configured SMTP for in data/email_config.json).

    Always returns the same generic message, whether or not the email
    matched an account, so this can't be used to probe valid emails.
    """
    try:
        password_reset.request_reset(DATA_DIR, req.email)
    except EmailNotConfigured as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"message": "If that email is registered, a reset code has been sent."}


class ResetPasswordRequest(BaseModel):
    email: str
    code: str
    new_password: str


@app.post("/api/reset-password")
def reset_password(req: ResetPasswordRequest):
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    ok = password_reset.verify_and_reset(DATA_DIR, req.email, req.code, req.new_password)
    if not ok:
        raise HTTPException(status_code=400, detail="Invalid or expired code.")
    return {"status": "password_reset"}


@app.get("/")
def root():
    return {"message": "CampusGuard API is running"}


@app.get("/api/usage")
def get_usage(_: str = Depends(require_admin)):
    classified = classify_usage(DATA_DIR)
    return classified.to_dict(orient="records")


@app.get("/api/unauthorized")
def get_unauthorized(_: str = Depends(require_admin)):
    classified = classify_usage(DATA_DIR)
    unauthorized = classified[classified["authorization_status"] == "Unauthorized"]
    return unauthorized.to_dict(orient="records")


@app.get("/api/risk-scores")
def get_risk_scores(_: str = Depends(require_admin)):
    classified = classify_usage(DATA_DIR)
    whitelist, _, risk_reference = load_data(DATA_DIR)
    scores = score_all_unauthorized_apps(classified, risk_reference, whitelist)
    return scores.to_dict(orient="records")


@app.get("/api/spend-summary")
def get_spend_summary(_: str = Depends(require_admin)):
    classified = classify_usage(DATA_DIR)
    return compute_spend_summary(classified)


class DetectionEvent(BaseModel):
    employee_email: str
    app_name: str
    detected_via: str = "browser_extension"
    source_url: str | None = None


@app.post("/api/detect-realtime")
def detect_realtime(event: DetectionEvent):
    """
    Called by the Chrome extension (or Gmail scanner) the moment a
    student's browser visits/signs up for an app using the student
    profile/email they selected in the extension popup. Classifies it
    instantly and stores it for the dashboard's live feed.
    """
    classification = classify_single_event(DATA_DIR, event.app_name, event.employee_email)

    stored_event = add_live_detection(DATA_DIR, {
        "employee_email": event.employee_email,
        "app_name": event.app_name,
        "detected_via": event.detected_via,
        "source_url": event.source_url,
        **classification,
    })

    maybe_send_alert(DATA_DIR, stored_event)  # no-op if alert_config.json isn't set up

    return stored_event


@app.get("/api/live-detections")
def get_live_detections(_: str = Depends(require_admin)):
    return load_live_detections(DATA_DIR)


@app.delete("/api/live-detections")
def reset_live_detections(_: str = Depends(require_admin)):
    """Clears all real-time detections so you can start a fresh, clean demo."""
    clear_live_detections(DATA_DIR)
    return {"status": "cleared"}


@app.get("/api/live-dashboard-summary")
def get_live_dashboard_summary(_: str = Depends(require_admin)):
    """
    Dashboard summary built ENTIRELY from real-time detected events —
    no pre-seeded/simulated data. If nothing has been detected yet,
    this returns all zeros/empties, which is the correct behavior.
    """
    live_events = load_live_detections(DATA_DIR)
    return build_live_dashboard(DATA_DIR, live_events)


class AppActionRequest(BaseModel):
    app_name: str


@app.post("/api/apps/approve")
def approve_app_endpoint(req: AppActionRequest, _: str = Depends(require_admin)):
    """
    Admin approves a flagged app: it's added to the whitelist so future
    detections are Authorized, and all existing events for it are
    retroactively marked Authorized too.
    """
    approve_app(DATA_DIR, req.app_name)
    return {"status": "approved", "app_name": req.app_name}


@app.post("/api/apps/block")
def block_app_endpoint(req: AppActionRequest, _: str = Depends(require_admin)):
    """
    Admin explicitly reviews and blocks a flagged app. It stays
    Unauthorized but is marked as reviewed, distinct from apps that
    haven't been looked at yet.
    """
    block_app(DATA_DIR, req.app_name)
    return {"status": "blocked", "app_name": req.app_name}


@app.get("/api/trends")
def get_trends(_: str = Depends(require_admin)):
    """Daily detection volume for the historical trend chart."""
    live_events = load_live_detections(DATA_DIR)
    return compute_daily_trends(live_events)


@app.get("/api/students")
def get_students(_: str = Depends(require_admin)):
    """Student roster (data/student_directory.csv) joined with every
    unauthorized detection seen so far, seeded + live."""
    classified = classify_usage(DATA_DIR)
    unauthorized = classified[classified["authorization_status"] == "Unauthorized"].to_dict(orient="records")
    live_events = load_live_detections(DATA_DIR)
    unauthorized_live = [e for e in live_events if e.get("authorization_status") == "Unauthorized"]
    return build_roster(DATA_DIR, unauthorized + unauthorized_live)


@app.get("/api/export/excel")
def export_excel(_: str = Depends(require_admin)):
    """Downloadable .xlsx: every student's app activity + authorization status."""
    classified = classify_usage(DATA_DIR)
    live_events = load_live_detections(DATA_DIR)
    workbook_bytes = build_activity_workbook(DATA_DIR, classified, live_events)
    return StreamingResponse(
        iter([workbook_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=student_app_activity_report.xlsx"},
    )


@app.get("/api/dashboard-summary")
def get_dashboard_summary(_: str = Depends(require_admin)):
    classified = classify_usage(DATA_DIR)
    whitelist, _, risk_reference = load_data(DATA_DIR)
    scores = score_all_unauthorized_apps(classified, risk_reference, whitelist)
    spend = compute_spend_summary(classified)

    total_apps_detected = classified["app_name"].nunique()
    unauthorized_apps = classified[classified["authorization_status"] == "Unauthorized"]["app_name"].nunique()

    return {
        "total_apps_detected": int(total_apps_detected),
        "unauthorized_apps_count": int(unauthorized_apps),
        "authorized_apps_count": int(total_apps_detected - unauthorized_apps),
        "risk_scores": scores.to_dict(orient="records"),
        "spend_summary": spend,
    }
