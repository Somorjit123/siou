/**
 * CampusGuard background service worker
 * ----------------------------------------
 * Two ways a detection gets reported, both tagged with whichever
 * student profile was selected in the popup (never someone else's):
 *
 *  1. Auto-detect: when the current browser tab finishes loading a
 *     known, non-approved app's domain (APP_DOMAIN_MAP below), it's
 *     reported automatically — the student doesn't have to type
 *     anything.
 *  2. Fallback: content.js still watches for an email being typed into
 *     a signup/login form, for tools not in the domain map yet.
 *
 * Either way, POSTs go to the local CampusGuard backend so they show up
 * on the admin dashboard's live feed.
 */

const API_BASE = "http://localhost:8000";

// Known apps that are NOT on the campus-approved whitelist. Extend as
// needed — keep in sync with backend/data/app_risk_reference.csv.
const APP_DOMAIN_MAP = {
  "chat.openai.com": "ChatGPT Plus",
  "chatgpt.com": "ChatGPT Plus",
  "trello.com": "Trello",
  "notion.com": "Notion",
  "www.notion.com": "Notion",
  "dropbox.com": "Dropbox Personal",
  "www.dropbox.com": "Dropbox Personal",
  "canva.com": "Canva",
  "www.canva.com": "Canva",
  "figma.com": "Figma",
  "www.figma.com": "Figma",
  "quizlet.com": "Quizlet Plus",
  "www.quizlet.com": "Quizlet Plus",
  "grammarly.com": "Grammarly Premium",
  "account.grammarly.com": "Grammarly Premium",
};

// Reported-this-session dedupe (service worker restarts clear this,
// which is fine for a demo — it just means one repeat report at most).
const reportedThisSession = new Set();

function reportDetection(payload) {
  fetch(`${API_BASE}/api/detect-realtime`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  })
    .then((res) => res.json())
    .then((data) => {
      console.log("[CampusGuard] Detection reported:", data);
      if (data.authorization_status === "Unauthorized") {
        chrome.action.setBadgeText({ text: "!" });
        chrome.action.setBadgeBackgroundColor({ color: "#D64545" });
      }
    })
    .catch((err) => console.error("[CampusGuard] Failed to report detection:", err));
}

function getSelectedStudent() {
  return new Promise((resolve) => {
    chrome.storage.sync.get(["studentEmail", "studentName"], (result) => resolve(result));
  });
}

// ---- 1. Auto-detect by domain when a tab finishes loading ----
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete" || !tab.url) return;

  let hostname;
  try {
    hostname = new URL(tab.url).hostname;
  } catch (e) {
    return;
  }

  const appName = Object.entries(APP_DOMAIN_MAP)
  .find(([d]) => hostname === d || hostname.endsWith("." + d))?.[1];
  if (!appName) return;

  const { studentEmail } = await getSelectedStudent();
  if (!studentEmail) return; // no profile selected yet — nothing to tag this to

  const dedupeKey = `${studentEmail}|${hostname}`;
  if (reportedThisSession.has(dedupeKey)) return;
  reportedThisSession.add(dedupeKey);

  reportDetection({
    employee_email: studentEmail,
    app_name: appName,
    detected_via: "browser_extension",
    source_url: tab.url,
  });
});

// ---- 2. Fallback: typed-email detection relayed from content.js ----
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type !== "CAMPUSGUARD_DETECTION") return;

  getSelectedStudent().then(({ studentEmail }) => {
    reportDetection({
      // Always tag with the selected profile, not raw typed text —
      // keeps every event attributable to a real roster entry.
      employee_email: studentEmail || message.payload.employee_email,
      app_name: message.payload.app_name,
      detected_via: message.payload.detected_via,
      source_url: message.payload.source_url,
    });
    sendResponse({ ok: true });
  });

  return true; // keep sendResponse alive for the async chrome.storage call
});
