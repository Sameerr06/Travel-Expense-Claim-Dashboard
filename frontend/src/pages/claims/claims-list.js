import { segmentedFromSelect } from "../../components/common/segmented.js";
import { bindSignOut, hideUser, showUser } from "../../components/layout/shell.js";
import { claimDetailUrl, ROUTES } from "../../routes/routes.js";
import { getSession, getVerifiedProfile, restoreSession } from "../../services/auth_service.js";
import { listClaims, listPolicies } from "../../services/claims_service.js";
import { escapeHtml, formatAmount, formatDate, shortId } from "../../utils/format.js";

const signedOutPanel = document.getElementById("signed-out-panel");
const listSection = document.getElementById("list-section");
const listTitle = document.getElementById("list-title");
const listSubtitle = document.getElementById("list-subtitle");
const newClaimLink = document.getElementById("new-claim-link");
const claimsTable = document.getElementById("claims-table");

const statusFilter = document.getElementById("status-filter");
const searchInput = document.getElementById("search-input");
const categoryFilter = document.getElementById("category-filter");
const dateFromFilter = document.getElementById("date-from-filter");
const dateToFilter = document.getElementById("date-to-filter");
const sortSelect = document.getElementById("sort-select");
const directionSelect = document.getElementById("direction-select");
const pageSizeSelect = document.getElementById("page-size-select");

[statusFilter, directionSelect, pageSizeSelect].forEach(segmentedFromSelect);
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
const filtersToggle = document.getElementById("filters-toggle");
const filtersToggleText = document.getElementById("filters-toggle-text");
const filtersBody = document.getElementById("filters-body");

let currentPage = 1;
let currentPageSize = 10;
let currentTotal = 0;
let categoriesLoaded = false;
let pendingCategory = "";

// Category choices come from the expense_policies table via the API.
async function loadCategoryOptions() {
  if (categoriesLoaded) return;
  const policies = await listPolicies();
  for (const policy of policies) {
    const opt = document.createElement("option");
    opt.value = policy.category;
    opt.textContent = policy.category;
    categoryFilter.appendChild(opt);
  }
  categoriesLoaded = true;
  categoryFilter.value = pendingCategory;
}

function showBanner(message, type = "error") {
  listBanner.textContent = message;
  listBanner.className = `banner banner-${type}`;
  listBanner.hidden = false;
}

function hideBanner() {
  listBanner.hidden = true;
}

function renderAuthState() {
  const signedIn = Boolean(getSession()?.access_token);
  signedOutPanel.hidden = signedIn;
  listSection.hidden = !signedIn;
  // The skip link jumps to whichever main area is showing.
  document.querySelector(".skip-link").href = signedIn ? "#list-section" : "#signed-out-panel";
  for (const el of document.querySelectorAll("[data-signed-in-only]")) el.hidden = !signedIn;
  if (!signedIn) hideUser();
}

function renderWorkspace(profile, session) {
  const isReviewer = profile.role === "finance_reviewer";
  showUser(profile, session.user?.email);
  listTitle.textContent = isReviewer ? "Review queue" : "My claims";
  listSubtitle.textContent = isReviewer
    ? "Claims from all employees. Open a Submitted claim to approve or reject it."
    : "Claims you have submitted. You can edit a claim until it is reviewed.";
  newClaimLink.hidden = isReviewer;
  claimsTable.classList.toggle("hide-owner", !isReviewer);
  listSection.setAttribute(
    "aria-label",
    isReviewer ? "Reviewer claim queue" : "Employee claims workspace"
  );
  const emptyNewLink = emptyState.querySelector(`a[href="${ROUTES.newClaim}"]`);
  if (emptyNewLink) emptyNewLink.hidden = isReviewer;
}

function renderRows(claims) {
  claimsTbody.innerHTML = "";
  for (const claim of claims) {
    const tr = document.createElement("tr");
    const detailUrl = claimDetailUrl(claim.id);
    const tripLabel = claim.trip_name || `${shortId(claim.trip_id)}…`;
    const ownerLabel = claim.owner_name || `${shortId(claim.employee_id)}…`;

    tr.innerHTML = `
      <td class="col-claim">
        <a class="row-link" href="${detailUrl}">${escapeHtml(claim.category)}</a>
        <span class="cell-sub mono">${escapeHtml(shortId(claim.id))}</span>
      </td>
      <td class="col-trip" data-label="Trip">${escapeHtml(tripLabel)}</td>
      <td class="col-owner" data-label="Employee">${escapeHtml(ownerLabel)}</td>
      <td class="col-date" data-label="Date">${escapeHtml(formatDate(claim.expense_date))}</td>
      <td class="col-amount align-right num">${escapeHtml(formatAmount(claim.amount))}</td>
      <td class="col-status"><span class="badge badge-${escapeHtml(claim.status)}">${escapeHtml(claim.status)}</span></td>
    `;
    claimsTbody.appendChild(tr);
  }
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
    renderAuthState();
    showBanner(err.message || "Could not restore the session.", "error");
    return;
  }
  renderAuthState();
  if (!session?.access_token) return;

  loadingState.hidden = false;
  try {
    const profile = await getVerifiedProfile();
    renderWorkspace(profile, session);
    await loadCategoryOptions();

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
    const pageResult = await listClaims(params);
    const claims = pageResult.items || [];
    currentTotal = pageResult.total || 0;
    currentPage = pageResult.page || 1;
    currentPageSize = pageResult.page_size || currentPageSize;

    loadingState.hidden = true;

    if (claims.length === 0) {
      const activeFilter =
        selectedStatus ||
        categoryFilter.value ||
        dateFromFilter.value ||
        dateToFilter.value ||
        searchInput.value.trim();
      emptyMessage.textContent = activeFilter
        ? "No claims match these filters."
        : currentTotal > 0
          ? "This page is empty."
          : "No claims yet.";
      clearFilterBtn.hidden = !activeFilter;
      emptyState.hidden = false;
      if (currentTotal > 0) showPagination();
      return;
    }

    renderRows(claims);
    tableWrap.hidden = false;
    showPagination();
  } catch (err) {
    loadingState.hidden = true;
    showBanner(err.message || "Could not load claims.", "error");
  }
}

function showPagination() {
  const first = Math.min((currentPage - 1) * currentPageSize + 1, currentTotal);
  const last = Math.min(currentPage * currentPageSize, currentTotal);
  const pages = Math.max(1, Math.ceil(currentTotal / currentPageSize));
  paginationLabel.textContent =
    `${first}–${last} of ${currentTotal} · page ${currentPage} of ${pages}`;
  previousPage.disabled = currentPage <= 1;
  nextPage.disabled = last >= currentTotal;
  pagination.hidden = false;
}

function syncControlsFromUrl() {
  const params = new URLSearchParams(window.location.search);
  searchInput.value = params.get("search") || "";
  statusFilter.value = params.get("status") || "";
  pendingCategory = params.get("category") || "";
  categoryFilter.value = pendingCategory;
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
  updateFiltersToggle();
  loadClaims();
}

// Phones show the filters behind a toggle (CSS hides the toggle on wider screens).
function updateFiltersToggle() {
  const active = [searchInput.value.trim(), statusFilter.value, categoryFilter.value,
    dateFromFilter.value, dateToFilter.value].filter(Boolean).length;
  const open = filtersBody.classList.contains("is-open");
  filtersToggle.setAttribute("aria-expanded", String(open));
  filtersToggleText.textContent = `${open ? "Hide" : "Show"} search and filters`
    + (active ? ` (${active} active)` : "");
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

bindSignOut(renderAuthState);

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
clearFilterBtn.addEventListener("click", clearAllFilters);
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

filtersToggle.addEventListener("click", () => {
  filtersBody.classList.toggle("is-open");
  updateFiltersToggle();
});

syncControlsFromUrl();
updateFiltersToggle();
window.addEventListener("auth:session-expired", renderAuthState);
loadClaims();
