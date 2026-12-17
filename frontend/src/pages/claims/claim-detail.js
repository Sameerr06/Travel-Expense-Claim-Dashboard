import { announceStatus, bindSignOut, setFlash, showUser, takeFlash } from "../../components/layout/shell.js";
import { editClaimUrl, ROUTES } from "../../routes/routes.js";
import { getVerifiedProfile, restoreSession } from "../../services/auth_service.js";
import { getClaim, reviewClaim } from "../../services/claims_service.js";
import { escapeHtml, formatAmount, formatDate, formatDateTime } from "../../utils/format.js";

const params = new URLSearchParams(window.location.search);
const claimId = params.get("id");

const detailBanner = document.getElementById("detail-banner");
const detailStatus = document.getElementById("detail-status");
const detailLoading = document.getElementById("detail-loading");
const notFoundCard = document.getElementById("not-found-card");
const detailCard = document.getElementById("detail-card");
const historyCard = document.getElementById("history-card");
const reviewCard = document.getElementById("review-card");
const ownerActions = document.getElementById("owner-actions");
const statusNote = document.getElementById("status-note");
const statusNoteText = document.getElementById("status-note-text");
const reviewForm = document.getElementById("review-form");
const reviewComment = document.getElementById("review-comment");
const reviewError = document.getElementById("review-error");
const reviewSubmitBtn = document.getElementById("review-submit-btn");

const detailHeading = document.getElementById("detail-heading");
const statusBadge = document.getElementById("claim-status-badge");
const editLink = document.getElementById("edit-claim-link");
const detailId = document.getElementById("detail-id");
const detailTrip = document.getElementById("detail-trip");
const detailOwner = document.getElementById("detail-owner");
const detailCategory = document.getElementById("detail-category");
const detailAmount = document.getElementById("detail-amount");
const detailDate = document.getElementById("detail-date");
const detailCreated = document.getElementById("detail-created");
const detailReceipt = document.getElementById("detail-receipt");
const detailDescription = document.getElementById("detail-description");
const policyLimit = document.getElementById("policy-limit");
const policyReceipt = document.getElementById("policy-receipt");

const noReviews = document.getElementById("no-reviews");
const historyList = document.getElementById("history-list");

function showBanner(message, type = "error") {
  detailBanner.textContent = message;
  detailBanner.className = `banner banner-${type}`;
  detailBanner.hidden = false;
}

function renderPolicy(claim) {
  if (claim.category_limit != null) {
    policyLimit.className = `policy-check ${claim.within_limit ? "ok" : "bad"}`;
    policyLimit.innerHTML = `
      <span>${escapeHtml(claim.category)} limit ${escapeHtml(formatAmount(claim.category_limit))}</span>
      <strong>${claim.within_limit ? "Within limit" : "Over limit"}</strong>`;
    policyLimit.hidden = false;
  }
  const hasReceipt = Boolean(claim.receipt_path);
  policyReceipt.className = `policy-check ${hasReceipt ? "ok" : "bad"}`;
  policyReceipt.innerHTML = `<span>Receipt</span><strong>${hasReceipt ? "Attached" : "Missing"}</strong>`;
}

function renderHistory(reviews) {
  if (reviews.length === 0) {
    noReviews.hidden = false;
    return;
  }
  historyList.innerHTML = "";
  for (const r of reviews) {
    const li = document.createElement("li");
    const reviewer = r.reviewer_name || r.reviewer_id;
    const fromTo = r.previous_status && r.new_status
      ? ` · ${escapeHtml(r.previous_status)} → ${escapeHtml(r.new_status)}`
      : "";
    li.innerHTML = `
      <span class="timeline-dot ${escapeHtml(r.decision)}" aria-hidden="true"></span>
      <div class="timeline-head">
        <span class="badge badge-${escapeHtml(r.decision)}">${escapeHtml(r.decision)}</span>
        <strong>${escapeHtml(reviewer)}</strong>
      </div>
      <div class="timeline-meta">${escapeHtml(formatDateTime(r.created_at))}${fromTo}</div>
      ${r.comment ? `<p class="timeline-comment">${escapeHtml(r.comment)}</p>` : ""}
    `;
    historyList.appendChild(li);
  }
  historyList.hidden = false;
}

async function loadDetail() {
  let session;
  try {
    session = await restoreSession();
  } catch (err) {
    showBanner(err.message || "Could not restore the session.", "error");
    return;
  }
  if (!session?.access_token) {
    detailBanner.innerHTML = `You are signed out. <a href="${ROUTES.home}">Sign in</a> to view this claim.`;
    detailBanner.className = "banner banner-info";
    detailBanner.hidden = false;
    return;
  }

  if (!claimId) {
    notFoundCard.hidden = false;
    return;
  }

  detailLoading.hidden = false;
  try {
    const [claim, profile] = await Promise.all([
      getClaim(claimId),
      getVerifiedProfile(),
    ]);
    showUser(profile, session.user?.email);

    detailLoading.hidden = true;
    detailCard.hidden = false;
    historyCard.hidden = false;

    document.title = `${claim.category} claim — Travel & Expense Review`;
    detailHeading.textContent = `${claim.category} claim`;
    statusBadge.textContent = claim.status;
    statusBadge.className = `badge badge-lg badge-${claim.status}`;

    detailId.textContent = claim.id;
    detailOwner.textContent = claim.owner_name || claim.employee_id;
    detailTrip.textContent = claim.trip_name || claim.trip_id;
    detailCategory.textContent = claim.category;
    detailAmount.textContent = formatAmount(claim.amount);
    detailDate.textContent = formatDate(claim.expense_date);
    detailCreated.textContent = formatDateTime(claim.created_at);
    detailReceipt.textContent = claim.receipt_path || "Not uploaded";
    detailReceipt.classList.toggle("is-missing", !claim.receipt_path);
    detailDescription.textContent = claim.description;
    renderPolicy(claim);

    // The API decides which actions this user may take; the page only shows them.
    if (claim.can_edit) {
      editLink.href = editClaimUrl(claim.id);
      editLink.hidden = false;
      ownerActions.hidden = false;
    }
    reviewCard.hidden = !claim.can_review;
    if (!claim.can_edit && !claim.can_review) {
      statusNoteText.textContent = claim.status === "Submitted"
        ? "Waiting for a finance reviewer to decide."
        : `This claim was ${claim.status.toLowerCase()} and can no longer be changed.`;
      statusNote.hidden = false;
    }

    renderHistory(claim.reviews || []);

    // After a save or a review decision the page reloads; say what happened and
    // start keyboard focus at the result instead of the top of the page.
    const flash = takeFlash();
    if (flash) announceStatus(detailStatus, flash);
  } catch (err) {
    detailLoading.hidden = true;
    if (err.status === 404 || err.status === 400) {
      notFoundCard.hidden = false;
    } else {
      showBanner(err.message || "Could not load claim details.", "error");
    }
  }
}

reviewForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  reviewError.textContent = "";
  reviewComment.removeAttribute("aria-invalid");
  const decision = reviewForm.querySelector('input[name="decision"]:checked')?.value;
  if (!decision) {
    reviewError.textContent = "Choose Approve or Reject.";
    reviewForm.querySelector('input[name="decision"]').focus();
    return;
  }

  reviewSubmitBtn.disabled = true;
  reviewSubmitBtn.textContent = "Submitting…";
  try {
    await reviewClaim(claimId, {
      decision,
      comment: reviewComment.value.trim() || null,
    });
    setFlash(decision === "Approved" ? "Claim approved." : "Claim rejected.");
    window.location.reload();
  } catch (err) {
    reviewError.textContent = err.message || "Review could not be saved.";
    if (err.field === "comment") {
      reviewComment.setAttribute("aria-invalid", "true");
      reviewComment.focus();
    }
  } finally {
    reviewSubmitBtn.disabled = false;
    reviewSubmitBtn.textContent = "Submit decision";
    // Disabling the button during the request drops keyboard focus to the page;
    // put it back so the user continues next to the error message.
    if (document.activeElement === document.body) reviewSubmitBtn.focus();
  }
});

bindSignOut();
loadDetail();
