import {
  getSession,
  listClaims,
  listMyTrips,
  restoreSession,
  signOut,
  signUpWithPassword,
  signInWithPassword,
  getVerifiedProfile,
} from "./api.js";

const signedOutPanel = document.getElementById("signed-out-panel");
const signedInPanel = document.getElementById("signed-in-panel");
const loginPanel = document.getElementById("login-panel");
const signupPanel = document.getElementById("signup-panel");
const sessionEmail = document.getElementById("session-email");
const loginForm = document.getElementById("login-form");
const loginEmail = document.getElementById("login-email");
const loginPassword = document.getElementById("login-password");
const loginBtn = document.getElementById("login-btn");
const loginError = document.getElementById("login-error");
const signupForm = document.getElementById("signup-form");
const signupName = document.getElementById("signup-name");
const signupEmail = document.getElementById("signup-email");
const signupPassword = document.getElementById("signup-password");
const signupBtn = document.getElementById("signup-btn");
const signupError = document.getElementById("signup-error");
const signupMessage = document.getElementById("signup-message");
const showSignupBtn = document.getElementById("show-signup-btn");
const showLoginBtn = document.getElementById("show-login-btn");
const logoutBtn = document.getElementById("logout-btn");

const statusFilter = document.getElementById("status-filter");
const searchInput = document.getElementById("search-input");
const categoryFilter = document.getElementById("category-filter");
const dateFromFilter = document.getElementById("date-from-filter");
const dateToFilter = document.getElementById("date-to-filter");
const sortSelect = document.getElementById("sort-select");
const directionSelect = document.getElementById("direction-select");
const pageSizeSelect = document.getElementById("page-size-select");
const refreshBtn = document.getElementById("refresh-btn");
const clearFilterBtnTop = document.getElementById("clear-filter-btn-top");
const listBanner = document.getElementById("list-banner");
const loadingState = document.getElementById("loading-state");
const emptyState = document.getElementById("empty-state");
const emptyMessage = document.getElementById("empty-message");
const clearFilterBtn = document.getElementById("clear-filter-btn");
const tableWrap = document.getElementById("table-wrap");
const claimsTbody = document.getElementById("claims-tbody");
const pagination = document.getElementById("pagination");
const previousPage = document.getElementById("previous-page");
const nextPage = document.getElementById("next-page");
const paginationLabel = document.getElementById("pagination-label");
const roleLabel = document.getElementById("role-label");
const newClaimLink = document.getElementById("new-claim-link");

let currentPage = 1;
let currentPageSize = 10;
let currentTotal = 0;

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

function showLogin() {
  loginPanel.hidden = false;
  signupPanel.hidden = true;
  loginError.textContent = "";
  signupError.textContent = "";
}

function showSignup() {
  loginPanel.hidden = true;
  signupPanel.hidden = false;
  loginError.textContent = "";
  signupError.textContent = "";
}

async function loadClaims() {
  hideBanner();
  tableWrap.hidden = true;
  emptyState.hidden = true;
  pagination.hidden = true;

  let session;
  try {
    session = await restoreSession();
  } catch (err) {
    loadingState.hidden = true;
    showBanner(err.message || "Could not restore the session.", "error");
    return;
  }
  renderAuthState();
  if (!session?.access_token) {
    showBanner("Sign in with a practice account above to view your claims.", "info");
    return;
  }

  loadingState.hidden = false;
  try {
    const profile = await getVerifiedProfile();
    const isReviewer = profile.role === "finance_reviewer";
    roleLabel.textContent = isReviewer ? "Finance Reviewer" : "Employee";
    roleLabel.hidden = false;
    newClaimLink.hidden = isReviewer;
    document.querySelector("main.card").setAttribute(
      "aria-label",
      isReviewer ? "Reviewer claim queue" : "Employee claims workspace"
    );
    const selectedStatus = statusFilter.value;
    const params = {
      search: searchInput.value.trim(),
      status: selectedStatus,
      category: categoryFilter.value,
      date_from: dateFromFilter.value,
      date_to: dateToFilter.value,
      sort: sortSelect.value,
      direction: directionSelect.value,
      page: currentPage,
      page_size: currentPageSize,
    };
    const [pageResult, trips] = await Promise.all([
      listClaims(params),
      listMyTrips(),
    ]);
    const claims = pageResult.items || [];
    currentTotal = pageResult.total || 0;
    currentPage = pageResult.page || 1;
    currentPageSize = pageResult.page_size || currentPageSize;
    const tripMap = new Map(trips.map((t) => [t.id, t.name]));

    loadingState.hidden = true;

    if (claims.length === 0) {
      const activeFilter =
        selectedStatus ||
        categoryFilter.value ||
        dateFromFilter.value ||
        dateToFilter.value ||
        searchInput.value.trim();
      emptyMessage.textContent = activeFilter
        ? "No claims match the active search and filters."
        : "No claims yet.";
      clearFilterBtn.hidden = !activeFilter;
      const emptyNewLink = emptyState.querySelector('a[href="create.html"]');
      if (emptyNewLink) emptyNewLink.hidden = isReviewer;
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
    const first = (currentPage - 1) * currentPageSize + 1;
    const last = Math.min(currentPage * currentPageSize, currentTotal);
    paginationLabel.textContent =
      `Page ${currentPage} · ${first}-${last} of ${currentTotal}`;
    previousPage.disabled = currentPage <= 1;
    nextPage.disabled = last >= currentTotal;
    pagination.hidden = false;
  } catch (err) {
    loadingState.hidden = true;
    showBanner(err.message || "Could not load claims.", "error");
  }
}

function syncControlsFromUrl() {
  const params = new URLSearchParams(window.location.search);
  searchInput.value = params.get("search") || "";
  statusFilter.value = params.get("status") || "";
  categoryFilter.value = params.get("category") || "";
  dateFromFilter.value = params.get("date_from") || "";
  dateToFilter.value = params.get("date_to") || "";
  sortSelect.value = params.get("sort") || "created_at";
  directionSelect.value = params.get("direction") || "desc";
  pageSizeSelect.value = params.get("page_size") || "10";
  currentPage = Math.max(1, Number.parseInt(params.get("page") || "1", 10) || 1);
  currentPageSize = Number.parseInt(params.get("page_size") || "10", 10) || 10;
}

function updateUrlAndLoad(resetPage = true) {
  if (resetPage) currentPage = 1;
  currentPageSize = Number.parseInt(pageSizeSelect.value, 10) || 10;

  const params = new URLSearchParams();
  if (searchInput.value.trim()) params.set("search", searchInput.value.trim());
  if (statusFilter.value) params.set("status", statusFilter.value);
  if (categoryFilter.value) params.set("category", categoryFilter.value);
  if (dateFromFilter.value) params.set("date_from", dateFromFilter.value);
  if (dateToFilter.value) params.set("date_to", dateToFilter.value);
  if (sortSelect.value !== "created_at") params.set("sort", sortSelect.value);
  if (directionSelect.value !== "desc") params.set("direction", directionSelect.value);
  if (currentPage !== 1) params.set("page", String(currentPage));
  if (currentPageSize !== 10) params.set("page_size", String(currentPageSize));

  const query = params.toString();
  history.replaceState(null, "", query ? `?${query}` : window.location.pathname);
  loadClaims();
}

function clearAllFilters() {
  searchInput.value = "";
  statusFilter.value = "";
  categoryFilter.value = "";
  dateFromFilter.value = "";
  dateToFilter.value = "";
  sortSelect.value = "created_at";
  directionSelect.value = "desc";
  pageSizeSelect.value = "10";
  updateUrlAndLoad(true);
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

signupForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  signupError.textContent = "";
  signupMessage.hidden = true;
  const fullName = signupName.value.trim();
  const email = signupEmail.value.trim();
  const password = signupPassword.value;
  if (!fullName || !email || password.length < 8) {
    signupError.textContent = "Enter your name, a valid email, and a password of at least 8 characters.";
    return;
  }

  signupBtn.disabled = true;
  try {
    const result = await signUpWithPassword(email, password, fullName);
    signupPassword.value = "";
    if (result.session) {
      renderAuthState();
      await loadClaims();
    } else {
      signupMessage.textContent = "Account created. Check your email to confirm the account, then sign in.";
      signupMessage.hidden = false;
      showLogin();
      loginEmail.value = email;
    }
  } catch (err) {
    signupError.textContent = err.message || "Account creation failed.";
  } finally {
    signupBtn.disabled = false;
  }
});

showSignupBtn.addEventListener("click", showSignup);
showLoginBtn.addEventListener("click", showLogin);

logoutBtn.addEventListener("click", async () => {
  try {
    await signOut();
  } catch (err) {
    showBanner(err.message || "Signed out locally, but the server session could not be revoked.", "error");
  }
  renderAuthState();
  await loadClaims();
});

statusFilter.addEventListener("change", () => updateUrlAndLoad(true));
categoryFilter.addEventListener("change", () => updateUrlAndLoad(true));
dateFromFilter.addEventListener("change", () => updateUrlAndLoad(true));
dateToFilter.addEventListener("change", () => updateUrlAndLoad(true));
sortSelect.addEventListener("change", () => updateUrlAndLoad(true));
directionSelect.addEventListener("change", () => updateUrlAndLoad(true));
pageSizeSelect.addEventListener("change", () => updateUrlAndLoad(true));
searchInput.addEventListener("change", () => updateUrlAndLoad(true));
searchInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    updateUrlAndLoad(true);
  }
});
refreshBtn.addEventListener("click", loadClaims);
clearFilterBtn.addEventListener("click", () => {
  clearAllFilters();
});
clearFilterBtnTop.addEventListener("click", clearAllFilters);
previousPage.addEventListener("click", () => {
  if (currentPage > 1) {
    currentPage -= 1;
    updateUrlAndLoad(false);
  }
});
nextPage.addEventListener("click", () => {
  if (currentPage * currentPageSize < currentTotal) {
    currentPage += 1;
    updateUrlAndLoad(false);
  }
});

syncControlsFromUrl();
window.addEventListener("auth:session-expired", renderAuthState);
restoreSession()
  .catch((err) => showBanner(err.message || "Could not restore the session.", "error"))
  .finally(() => {
    renderAuthState();
    loadClaims();
  });
