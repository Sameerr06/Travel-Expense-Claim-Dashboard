import { getClaim, getSession, listMyTrips, restoreSession } from "./api.js";

const params = new URLSearchParams(window.location.search);
const claimId = params.get("id");

const detailBanner = document.getElementById("detail-banner");
const detailLoading = document.getElementById("detail-loading");
const notFoundCard = document.getElementById("not-found-card");
const detailCard = document.getElementById("detail-card");
const historyCard = document.getElementById("history-card");

const statusBadge = document.getElementById("claim-status-badge");
const editLink = document.getElementById("edit-claim-link");
const detailId = document.getElementById("detail-id");
const detailTrip = document.getElementById("detail-trip");
const detailOwner = document.getElementById("detail-owner");
const detailCategory = document.getElementById("detail-category");
const detailAmount = document.getElementById("detail-amount");
const detailDate = document.getElementById("detail-date");
const detailReceipt = document.getElementById("detail-receipt");
const detailDescription = document.getElementById("detail-description");

const noReviews = document.getElementById("no-reviews");
const reviewsTableWrap = document.getElementById("reviews-table-wrap");
const reviewsTbody = document.getElementById("reviews-tbody");

function showBanner(message, type = "error") {
  detailBanner.textContent = message;
  detailBanner.className = `banner banner-${type}`;
  detailBanner.hidden = false;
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
    showBanner("Sign in on the Claims List page first to view claim details.", "info");
    return;
  }

  if (!claimId) {
    notFoundCard.hidden = false;
    return;
  }

  detailLoading.hidden = false;
  try {
    const [claim, trips] = await Promise.all([
      getClaim(claimId),
      listMyTrips().catch(() => []),
    ]);
    const tripMatch = trips.find((t) => t.id === claim.trip_id);

    detailLoading.hidden = true;
    detailCard.hidden = false;
    historyCard.hidden = false;

    statusBadge.textContent = claim.status;
    statusBadge.className = `badge badge-${claim.status}`;

    detailId.textContent = claim.id;
    detailTrip.textContent = tripMatch ? `${tripMatch.name} (${claim.trip_id})` : claim.trip_id;
    detailOwner.textContent = claim.employee_id;
    detailCategory.textContent = claim.category;
    detailAmount.textContent = `Rs ${Number(claim.amount).toFixed(2)}`;
    detailDate.textContent = claim.expense_date;
    detailReceipt.textContent = claim.receipt_path || "None uploaded";
    detailDescription.textContent = claim.description;

    const isOwner = session.user?.id === claim.employee_id;
    if (claim.status === "Submitted" && (isOwner || !session.user?.id)) {
      editLink.href = `create.html?id=${encodeURIComponent(claim.id)}`;
      editLink.hidden = false;
    }

    const reviews = claim.reviews || [];
    if (reviews.length === 0) {
      noReviews.hidden = false;
    } else {
      reviewsTbody.innerHTML = "";
      for (const r of reviews) {
        const tr = document.createElement("tr");
        const previousStatus = r.previous_status || "Submitted";
        const newStatus = r.new_status || r.decision;
        tr.innerHTML = `
          <td>${escapeHtml(previousStatus)} → ${escapeHtml(newStatus)}</td>
          <td><span class="badge badge-${escapeHtml(r.decision)}">${escapeHtml(r.decision)}</span></td>
          <td><code>${escapeHtml(r.reviewer_id)}</code></td>
          <td>${escapeHtml(r.comment || "-")}</td>
          <td>${escapeHtml(r.created_at)}</td>
        `;
        reviewsTbody.appendChild(tr);
      }
      reviewsTableWrap.hidden = false;
    }
  } catch (err) {
    detailLoading.hidden = true;
    if (err.status === 404 || err.status === 400) {
      notFoundCard.hidden = false;
    } else {
      showBanner(err.message || "Could not load claim details.", "error");
    }
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text ?? "");
  return div.innerHTML;
}

loadDetail();
