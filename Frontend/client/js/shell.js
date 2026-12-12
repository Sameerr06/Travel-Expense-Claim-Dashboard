// Fills the shared app bar (signed-in user, role, sign out) on every page.
import { signOut } from "./api.js";
import { ROLE_LABELS } from "./format.js";

export function showUser(profile, fallbackEmail = "") {
  const area = document.getElementById("signed-in-panel");
  if (!area) return;
  document.getElementById("session-email").textContent =
    profile?.email || fallbackEmail || "Signed in";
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

// Pages other than the list send the user back to the list after signing out.
export function bindSignOut(afterSignOut = () => window.location.assign("index.html")) {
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
