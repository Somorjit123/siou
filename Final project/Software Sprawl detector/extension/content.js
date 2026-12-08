/**
 * CampusGuard content script
 * ----------------------------
 * Fallback detector: runs on every page, and if the current tab's
 * selected student email is typed into an email field on a page that
 * isn't a known-approved domain, reports it. Most detections happen
 * automatically from background.js's domain list instead — this just
 * catches new/unlisted tools.
 */

let alreadyReported = false;

function getAppNameFromHostname(hostname) {
  const parts = hostname.replace("www.", "").split(".");
  const base = parts[0] || hostname;
  return base.charAt(0).toUpperCase() + base.slice(1);
}

function looksLikeEmail(value) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());
}

async function getSelectedStudentEmail() {
  return new Promise((resolve) => {
    chrome.storage.sync.get(["studentEmail"], (result) => resolve(result.studentEmail || ""));
  });
}

async function checkAndReport(emailValue) {
  if (alreadyReported) return;
  const studentEmail = await getSelectedStudentEmail();
  if (!studentEmail) return; // no profile selected in the popup yet

  const typed = emailValue.trim().toLowerCase();
  if (!looksLikeEmail(typed)) return;
  if (typed !== studentEmail.toLowerCase()) return; // only fires for your own selected email

  const hostname = window.location.hostname;
  const appName = getAppNameFromHostname(hostname);

  alreadyReported = true; // avoid spamming duplicate events for this page load

  chrome.runtime.sendMessage({
    type: "CAMPUSGUARD_DETECTION",
    payload: {
      employee_email: studentEmail,
      app_name: appName,
      detected_via: "browser_extension",
      source_url: window.location.href,
    },
  });
}

function scanEmailInputs() {
  const inputs = document.querySelectorAll('input[type="email"], input[name*="email" i], input[id*="email" i]');
  inputs.forEach((input) => {
    input.addEventListener("blur", () => checkAndReport(input.value));
  });

  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement)) return;
    const emailInput = form.querySelector('input[type="email"], input[name*="email" i]');
    if (emailInput) checkAndReport(emailInput.value);
  }, true);
}

// Initial scan + re-scan when the page's DOM changes (many signup forms load async)
scanEmailInputs();
const observer = new MutationObserver(() => scanEmailInputs());
observer.observe(document.body, { childList: true, subtree: true });
