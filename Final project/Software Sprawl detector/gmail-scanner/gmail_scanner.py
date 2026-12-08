"""
ShadowScope Gmail Scanner
----------------------------
Scans a Gmail inbox for SaaS "welcome" / "verify your email" / "confirm
your account" signup confirmation emails, extracts the sending app's
name, and reports it to the ShadowScope backend as a real-time detection.

This simulates how an IT admin, with a shared/monitored mailbox or proper
authorization, could detect SaaS signups made with a company email.

SETUP (one-time):
1. Go to https://console.cloud.google.com/ and create a project.
2. Enable the "Gmail API" for that project (APIs & Services -> Library).
3. Go to APIs & Services -> Credentials -> Create Credentials -> OAuth
   client ID -> Application type: Desktop app.
4. Download the JSON file, rename it to `credentials.json`, and place it
   in this same folder.
5. Run: pip install -r requirements.txt
6. Run: python gmail_scanner.py
   -> A browser window will open asking you to log in with the Gmail
      account you want to scan, and grant read-only access.
   -> A `token.json` file will be saved so you don't have to log in again.

NOTE: Use a test/demo Gmail account for this, not a real personal one,
since it will read email subjects and senders.
"""

import base64
import re
import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
API_BASE = "http://localhost:8000"

# Keywords that typically appear in SaaS signup confirmation email subjects
SIGNUP_KEYWORDS = [
    "welcome to", "verify your email", "confirm your email",
    "confirm your account", "activate your account", "get started with",
]

# Domains we ignore (already-approved tools, or non-SaaS senders like banks)
IGNORE_SENDER_DOMAINS = {"technova.com", "meridianhealth.com"}


def authenticate():
    creds = None
    try:
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    except FileNotFoundError:
        pass

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def extract_app_name_from_sender(sender_header: str) -> str:
    """Turns 'ChatGPT <noreply@openai.com>' or 'noreply@trello.com' into a readable app name."""
    match = re.search(r"@([\w.-]+)", sender_header)
    domain = match.group(1) if match else sender_header
    domain = domain.replace("mail.", "").replace("noreply.", "")
    base = domain.split(".")[0]
    return base.capitalize()


def get_header(headers: list, name: str) -> str:
    for h in headers:
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def scan_inbox(employee_email: str, max_results: int = 25):
    service = authenticate()

    query = " OR ".join(f'subject:"{kw}"' for kw in SIGNUP_KEYWORDS)
    results = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
    messages = results.get("messages", [])

    print(f"Found {len(messages)} candidate signup emails.")

    for msg_meta in messages:
        msg = service.users().messages().get(userId="me", id=msg_meta["id"], format="metadata",
                                               metadataHeaders=["From", "Subject"]).execute()
        headers = msg["payload"]["headers"]
        sender = get_header(headers, "From")
        subject = get_header(headers, "Subject")

        sender_domain_match = re.search(r"@([\w.-]+)", sender)
        sender_domain = sender_domain_match.group(1) if sender_domain_match else ""

        if any(sender_domain.endswith(d) for d in IGNORE_SENDER_DOMAINS):
            continue

        app_name = extract_app_name_from_sender(sender)

        print(f"-> Detected signup: '{subject}' from {sender} => app: {app_name}")

        try:
            resp = requests.post(f"{API_BASE}/api/detect-realtime", json={
                "employee_email": employee_email,
                "app_name": app_name,
                "detected_via": "email_signup",
                "source_url": None,
            }, timeout=5)
            resp.raise_for_status()
            print(f"   Reported to ShadowScope: {resp.json()['authorization_status']}")
        except Exception as e:
            print(f"   Failed to report to backend: {e}")


if __name__ == "__main__":
    employee_email = input("Enter the employee's company email this inbox belongs to: ").strip()
    scan_inbox(employee_email)
