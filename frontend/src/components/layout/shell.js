// Fills the shared app bar (signed-in user, role, sign out) on every page.
import { ROUTES } from "../../routes/routes.js";
import { signOut } from "../../services/auth_service.js";
import { ROLE_LABELS } from "../../utils/format.js";

export function showUser(profile, fallbackEmail = "") {
  const area = document.getElementById("signed-in-panel");
  if (!area) return;
  const emailEl = document.getElementById("session-email");
  emailEl.textContent = profile?.email || fallbackEmail || "Signed in";
  // Narrow screens shorten the email with an ellipsis; the title keeps it readable.
  emailEl.title = emailEl.textContent;
  const roleLabel = document.getElementById("role-label");
  if (profile?.role) {
    roleLabel.textContent = ROLE_LABELS[profile.role] || profile.role;
    roleLabel.hidden = false;
  } else {
    roleLabel.hidden = true;
  }
  // Links meant only for employees, such as "New claim", follow the verified role.
  for (const el of document.querySelectorAll("[data-employee-only]")) {
    el.hidden = profile?.role !== "employee";
  }
  area.hidden = false;
}

export function hideUser() {
  const area = document.getElementById("signed-in-panel");
  if (area) area.hidden = true;
  for (const el of document.querySelectorAll("[data-employee-only]")) {
    el.hidden = true;
  }
}

// A one-time message carried across a page change, e.g. "Claim submitted."
// after the form redirects to the detail page.
const FLASH_KEY = "te_flash";

export function setFlash(message) {
  sessionStorage.setItem(FLASH_KEY, message);
}

export function takeFlash() {
  const message = sessionStorage.getItem(FLASH_KEY);
  sessionStorage.removeItem(FLASH_KEY);
  return message;
}

// Shows a success message in a polite live region and moves focus to it, so
// keyboard and screen-reader users hear the result and continue from there.
export function announceStatus(element, message) {
  element.textContent = message;
  element.className = "banner banner-success";
  element.hidden = false;
  element.setAttribute("tabindex", "-1");
  element.focus();
}

// Pages other than the list send the user back to the list after signing out.
export function bindSignOut(afterSignOut = () => window.location.assign(ROUTES.home)) {
  const button = document.getElementById("logout-btn");
  if (!button) return;
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await signOut();
    } catch {
      // The local session is cleared even if Supabase could not revoke it.
    } finally {
      button.disabled = false;
      afterSignOut();
    }
  });
}
