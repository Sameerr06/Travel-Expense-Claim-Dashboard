import {
  clearSession,
  getSession,
  listClaims,
  listMyTrips,
  signInWithPassword,
} from "./api.js";

const signedOutPanel = document.getElementById("signed-out-panel");
const signedInPanel = document.getElementById("signed-in-panel");
const sessionEmail = document.getElementById("session-email");
const loginForm = document.getElementById("login-form");
const loginEmail = document.getElementById("login-email");
const loginPassword = document.getElementById("login-password");
const loginBtn = document.getElementById("login-btn");
const loginError = document.getElementById("login-error");
const logoutBtn = document.getElementById("logout-btn");

const statusFilter = document.getElementById("status-filter");
const refreshBtn = document.getElementById("refresh-btn");
const listBanner = document.getElementById("list-banner");
const loadingState = document.getElementById("loading-state");
const emptyState = document.getElementById("empty-state");
const emptyMessage = document.getElementById("empty-message");
const clearFilterBtn = document.getElementById("clear-filter-btn");
const tableWrap = document.getElementById("table-wrap");
const claimsTbody = document.getElementById("claims-tbody");

function showBanner(message, type = "error") {
  listBanner.textContent = message;
  listBanner.className = `banner banner-${type}`;
  listBanner.hidden = false;
}

function hideBanner() {
  listBanner.hidden = true;
}

function renderAuthState() {
  const session = getSession();
  if (session?.access_token) {
    signedOutPanel.hidden = true;
    signedInPanel.hidden = false;
    sessionEmail.textContent = session.user?.email || "Signed-in user";
  } else {
    signedOutPanel.hidden = false;
    signedInPanel.hidden = true;
  }
}

async function loadClaims() {
  hideBanner();
  tableWrap.hidden = true;
  emptyState.hidden = true;

  const session = getSession();
  if (!session?.access_token) {
    showBanner("Sign in with a practice account above to view your claims.", "info");
    return;
  }

  loadingState.hidden = false;
  try {
    const selectedStatus = statusFilter.value;
    const [claims, trips] = await Promise.all([
      listClaims(selectedStatus),
      listMyTrips().catch(() => []),
    ]);
    const tripMap = new Map(trips.map((t) => [t.id, t.name]));

    loadingState.hidden = true;

    if (!claims || claims.length === 0) {
      emptyMessage.textContent = selectedStatus
        ? `No claims with status "${selectedStatus}".`
        : "No claims yet.";
      clearFilterBtn.hidden = !selectedStatus;
      emptyState.hidden = false;
      return;
    }

    claimsTbody.innerHTML = "";
    for (const claim of claims) {
      const tr = document.createElement("tr");
      const shortId = `${claim.id.slice(0, 8)}...`;
      const tripLabel = tripMap.get(claim.trip_id) || `${claim.trip_id.slice(0, 8)}...`;
      const amountFormatted = Number(claim.amount).toFixed(2);

      tr.innerHTML = `
        <td><code>${shortId}</code></td>
        <td>${escapeHtml(tripLabel)}</td>
        <td>${escapeHtml(claim.category)}</td>
        <td>Rs ${amountFormatted}</td>
        <td><span class="badge badge-${escapeHtml(claim.status)}">${escapeHtml(claim.status)}</span></td>
        <td><a href="detail.html?id=${encodeURIComponent(claim.id)}">View</a></td>
      `;
      claimsTbody.appendChild(tr);
    }
    tableWrap.hidden = false;
  } catch (err) {
    loadingState.hidden = true;
    showBanner(err.message || "Could not load claims.", "error");
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text ?? "");
  return div.innerHTML;
}

loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  loginError.textContent = "";
  const email = loginEmail.value.trim();
  const password = loginPassword.value;

  if (!email || !password) {
    loginError.textContent = "Enter both email and password.";
    return;
  }

  loginBtn.disabled = true;
  loginBtn.textContent = "Signing in...";
  try {
    await signInWithPassword(email, password);
    loginPassword.value = "";
    renderAuthState();
    await loadClaims();
  } catch (err) {
    loginError.textContent = err.message || "Sign-in failed.";
  } finally {
    loginBtn.disabled = false;
    loginBtn.textContent = "Sign In";
  }
});

logoutBtn.addEventListener("click", () => {
  clearSession();
  renderAuthState();
  loadClaims();
});

statusFilter.addEventListener("change", loadClaims);
refreshBtn.addEventListener("click", loadClaims);
clearFilterBtn.addEventListener("click", () => {
  statusFilter.value = "";
  loadClaims();
});

renderAuthState();
loadClaims();
