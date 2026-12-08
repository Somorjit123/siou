# CampusGuard — Unauthorized Student App Detector

An MCA project that detects unauthorized ("Shadow IT") software usage on
campus by comparing student app-usage logs against a college-approved
whitelist, scores each unauthorized app by risk, and surfaces it on an
admin dashboard — now with a university-style login, real email-based
password reset, a student roster, a downloadable Excel report, and a
Chrome extension that reports activity under a pre-selected student
profile.

## What's new in this version (setup you need to do)

1. **Install backend deps** (now includes `openpyxl` for the Excel export):
   ```
   cd backend && pip install -r requirements.txt
   ```

2. **Set your own admin login** (this is the *admin* account — i.e. you,
   not a per-student login):
   ```
   cd backend
   python -m app.services.auth set-admin your.real.email@gmail.com "your-password"
   ```

3. **Set up a real email account so "Forgot Password" actually sends a code.**
   Copy `backend/email_config.example.json` to `data/email_config.json` and
   fill in a mailbox you control (Gmail App Password recommended — see the
   instructions inside that file). Until you do this, clicking "Forgot
   Password" will show an error telling you to set it up — it will never
   silently pretend to send an email it didn't.

4. **Student roster**: edit `data/student_directory.csv` (student_name,
   student_email, department, year) to your real class list. This powers
   the "Student Roster" table on the dashboard and the Excel export.

5. **Chrome extension**: load `extension/` as an unpacked extension
   (`chrome://extensions` → Developer mode → Load unpacked). Its dropdown
   list of names comes from `extension/students.json` — **keep that file's
   emails in sync with `data/student_directory.csv`**, they're two separate
   files by design (the extension is a static bundle, the backend reads
   the CSV live). Click the extension icon, pick your name once, and any
   visit to a non-approved app (see `APP_DOMAIN_MAP` in `background.js`)
   is reported automatically under that student's email — nothing needs
   to be typed in.

6. **Download the report**: the dashboard's "Download Excel Report" button
   hits `/api/export/excel` and gives you an `.xlsx` with every student's
   name, email, department, app, and status.

> **A note on scope**: this only reports what happens in the browser
> profile where a student has explicitly picked their own name from the
> dropdown — it's meant as a self-reporting / opt-in compliance demo, not
> covert surveillance of someone else's device. If you deploy this on
> shared lab machines, tell students it's running.

## Project Structure

```
shadow-it-detector/
├── data/
│   ├── whitelist.csv              # IT-approved software list (ground truth)
│   ├── usage_logs.csv             # Simulated SSO/sign-up/expense detection logs
│   └── app_risk_reference.csv     # Vendor reputation / sensitivity reference data
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py                # FastAPI app + routes
│       └── services/
│           ├── detection.py       # Whitelist comparison + fuzzy matching
│           ├── risk_scoring.py    # Weighted risk scoring engine
│           └── spend_analytics.py # Cost/duplicate-spend analytics
└── frontend/
    └── index.html                 # Dashboard (vanilla JS + Chart.js, no build step)
```

## How Classification Works (core logic)

1. **Whitelist comparison**: every app in `usage_logs.csv` is compared
   against `whitelist.csv`. Exact match (case-insensitive) → Authorized.
2. **Fuzzy matching**: if no exact match, `rapidfuzz` token-sort-ratio is
   used (threshold 85%) to catch naming variants (e.g. "Trello" vs "trello.com").
3. **No match found** → flagged `Unauthorized` (Shadow IT candidate).
4. **Risk scoring**: every unauthorized app is scored 0–100 using weighted
   factors — data sensitivity, vendor reputation, compliance certification,
   whether it handles PII, usage spread across employees, and whether it
   duplicates an already-approved tool's category (e.g. Trello vs Jira).
5. **Spend analytics**: sums monthly cost of unauthorized tools and flags
   category overlaps with existing approved software as savings opportunities.

## Setup & Run

### 1. Backend (FastAPI)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # On Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Backend will run at `http://localhost:8000`. Test it directly at
`http://localhost:8000/api/dashboard-summary`.

### 2. Frontend (Dashboard)

In a separate terminal:

```bash
cd frontend
python3 -m http.server 8080
```

Open `http://localhost:8080/index.html` in your browser. It fetches live
data from the backend automatically.

## Two Ways To Use The Dashboard

**`GET /api/live-dashboard-summary`** (used by `frontend/index.html` by default) — built
**entirely from real detections** reported by the browser extension / Gmail scanner.
No pre-seeded data. Starts completely empty; every number on screen came from a real
action you performed. Use the **"Clear All Live Data"** button on the dashboard to
reset it for a fresh demo.

**`GET /api/dashboard-summary`** — the original batch pipeline over the simulated
CSV files in `data/usage_logs.csv`. Still available via the API for your report's
"batch analysis" section, but the dashboard UI no longer shows it by default.

The **whitelist** (`data/whitelist.csv`) and **risk reference** (`data/app_risk_reference.csv`)
are NOT simulated usage data — they're admin-configured reference data (the approved-app
list and a vendor-risk lookup table), exactly what a real IT team would maintain. Only
`usage_logs.csv` was simulated; it's no longer used by the live dashboard.

## New Features (v5)

### 0. Admin Login
The dashboard is now gated behind a login page (`frontend/login.html`).
Before running it for the first time, set your admin email/password:

```bash
cd backend
python -m app.services.auth set-admin you@example.com "your-password"
```

This writes a hashed (PBKDF2) credential to `data/admin_config.json` —
the plaintext password is never stored. Then:

1. Start the backend and frontend as usual (see **Setup & Run** above).
2. Open `http://localhost:8080/login.html` and sign in.
3. You're redirected to `index.html`; every dashboard API call now
   sends the session token it gets back from `/api/login`.
4. Sessions last 12 hours or until you click **Log Out**.

`data/admin_config.json` and `data/sessions.json` are git-ignored — don't
include them in your submission zip.

## New Features (v4)

### 1. Admin Approval Workflow
Every flagged app in the "Flagged Applications" table has **Approve** and
**Block** buttons.
- **Approve** permanently adds the app to `whitelist.csv` and retroactively
  marks every existing event for it as Authorized. Future detections of
  that app will be Authorized automatically.
- **Block** keeps the app Unauthorized but marks it as reviewed (shows a
  grey "Blocked" badge instead of the buttons), so you can tell "flagged,
  not yet reviewed" apart from "reviewed and confirmed risky."

### 2. Slack / Email Alerts
When a **High risk** app is detected in real time, an alert can fire
automatically. This is **off by default** — to enable it:

1. Copy `alert_config.example.json` to `data/alert_config.json`
2. Fill in a Slack Incoming Webhook URL and/or SMTP email settings
3. Restart the backend

`data/alert_config.json` contains a password/secret if you use email —
**do not include it in your submission zip or commit it to git.**

### 3. Historical Trend Chart
A new "Detection Trend (Daily)" chart on the dashboard shows total
detections and high-risk detections per day, aggregated from
`live_detections.json`. Since this needs more than one day of data to
look interesting, run a few detections today, then again tomorrow before
your demo/viva to show a genuine upward or downward trend line.

## API Endpoints

| Endpoint | Description |
|---|---|
| `POST /api/login` | Admin login — returns a session token |
| `POST /api/logout` | Invalidates a session token |
| `GET /api/verify-token` | Checks whether a session token is still valid |

All endpoints below marked 🔒 require `Authorization: Bearer <token>`
(the extension/Gmail scanner's `POST /api/detect-realtime` deliberately
does not, since it has no login flow):

| Endpoint | Description |
|---|---|
| `GET /api/usage` 🔒 | All usage logs with authorization status |
| `GET /api/unauthorized` 🔒 | Only unauthorized (Shadow IT) entries |
| `GET /api/risk-scores` 🔒 | Risk score + level for each unauthorized app |
| `GET /api/spend-summary` 🔒 | Cost analytics on unauthorized apps |
| `GET /api/dashboard-summary` 🔒 | Combined summary used by the dashboard |
| `POST /api/detect-realtime` | Report a real-time detection event (used by the browser extension / Gmail scanner) — no login required |
| `GET /api/live-detections` 🔒 | All real-time detected events, newest first |
| `DELETE /api/live-detections` 🔒 | Clears all real-time detections (reset for a fresh demo) |
| `GET /api/live-dashboard-summary` 🔒 | Dashboard stats computed ONLY from real detections \u2014 no seeded data |
| `POST /api/apps/approve` 🔒 | Approve a flagged app \u2014 adds to whitelist, marks its events Authorized |
| `POST /api/apps/block` 🔒 | Mark a flagged app as reviewed-and-blocked |
| `GET /api/trends` 🔒 | Daily detection volume for the trend chart |

## Real-Time Detection (Chrome Extension)

The `extension/` folder contains a Chrome extension that detects, in real
time, when someone signs up for or logs into a non-approved site using a
company email address.

**How it works:** it watches email input fields on any webpage. If a value
ending in your configured company domain (e.g. `@technova.com`) is
submitted on a site that isn't your approved whitelist, it instantly
reports the event to the backend, which classifies and risk-scores it,
and it appears in the dashboard's "Real-Time Detections" panel within
seconds (the dashboard polls every 4 seconds).

### Load the extension in Chrome

1. Make sure the backend is running (`http://localhost:8000`)
2. Open Chrome and go to `chrome://extensions`
3. Turn on **Developer mode** (top-right toggle)
4. Click **Load unpacked**
5. Select the `extension` folder from this project
6. Click the ShadowScope extension icon in your toolbar
7. Enter your company domain (e.g. `technova.com` — no `@`) and click **Save**

### Demo it

1. Go to any site not in your whitelist, e.g. `https://chat.openai.com/signup` or `https://trello.com`
2. Enter/submit an email like `rahul.m@technova.com` in the signup form
3. Open your dashboard (`http://localhost:8080/index.html`) — within a
   few seconds, the event appears in the "Real-Time Detections" table,
   already classified and risk-scored
4. The extension icon will also show a red `!` badge when something
   unauthorized is detected

**Note:** the extension only reads the email field's value locally to
check the domain — it doesn't read page content or send anything except
the email + app name + source URL to your own local backend.

## Real-Time Detection (Gmail Scanner)

`gmail-scanner/gmail_scanner.py` scans a Gmail inbox for SaaS "welcome" /
"verify your email" signup confirmation emails and reports each one to
the backend the same way. See `gmail-scanner/gmail_scanner.py` docstring
for the one-time Google Cloud OAuth setup steps. Use a test/demo Gmail
account for this, not a personal one.

```bash
cd gmail-scanner
pip install -r requirements.txt
python gmail_scanner.py
```

## Extending This Project (ideas for your report's "Future Scope" section)

- Replace CSV files with a PostgreSQL database and a real ingestion pipeline
- Add a proper ML classifier (e.g. logistic regression trained on labeled
  risk outcomes) instead of the current rule-based weighted scoring
- Add an admin approval workflow (approve/reject flagged apps → auto-updates
  the whitelist)
- Real detection sources: Google Workspace/Azure AD SSO logs via API,
  email parsing, expense management API integration (e.g. Ramp/Expensify)
- Slack/email alerting when a new unauthorized app is detected
- LLM-based auto-classification of unknown apps by scraping their privacy
  policy/ToS for compliance risk signals

## Notes for Viva/Presentation

- The dataset is **simulated** because real enterprise SSO/expense logs are
  private — this is standard practice in academic security projects, and is
  explicitly documented here and in the report.
- The "unique" contribution beyond CRUD/whitelist-matching is the
  **multi-factor risk scoring** and **duplicate-tool cost detection** —
  these turn a simple binary flag into an actionable, prioritized insight.
