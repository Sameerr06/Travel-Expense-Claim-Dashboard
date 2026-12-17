import { bindSignOut, setFlash, showUser } from "../../components/layout/shell.js";
import { claimDetailUrl, ROUTES } from "../../routes/routes.js";
import { getVerifiedProfile, restoreSession } from "../../services/auth_service.js";
import {
  createClaim,
  getClaim,
  listMyTrips,
  listPolicies,
  newIdempotencyKey,
  updateClaim,
} from "../../services/claims_service.js";
import { formatAmount } from "../../utils/format.js";

const params = new URLSearchParams(window.location.search);
const editClaimId = params.get("id");

const pageTitle = document.getElementById("page-title");
const errorSummary = document.getElementById("error-summary");
const errorSummaryList = document.getElementById("error-summary-list");
const formBanner = document.getElementById("form-banner");
const formLoading = document.getElementById("form-loading");
const claimForm = document.getElementById("claim-form");
const submitBtn = document.getElementById("submit-btn");
const cancelLink = document.getElementById("cancel-link");
const backLink = document.getElementById("back-link");
const pageLead = document.getElementById("page-lead");

const fields = {
  trip_id: document.getElementById("trip_id"),
  category: document.getElementById("category"),
  amount: document.getElementById("amount"),
  expense_date: document.getElementById("expense_date"),
  description: document.getElementById("description"),
  receipt_path: document.getElementById("receipt_path"),
};

const fieldLabels = {
  trip_id: "Trip",
  category: "Category",
  amount: "Amount",
  expense_date: "Expense date",
  description: "Description",
  receipt_path: "Receipt path",
};

let isSubmitting = false;
let pendingCreate = null;

function showBanner(message, type = "info") {
  formBanner.textContent = message;
  formBanner.className = `banner banner-${type}`;
  formBanner.hidden = false;
}

function hideBanner() {
  formBanner.hidden = true;
}

function clearErrors() {
  errorSummary.hidden = true;
  errorSummaryList.innerHTML = "";
  for (const [name, input] of Object.entries(fields)) {
    input.classList.remove("input-invalid");
    input.removeAttribute("aria-invalid");
    const errEl = document.getElementById(`error-${name}`);
    if (errEl) errEl.textContent = "";
  }
}

function showErrorSummary(items) {
  errorSummaryList.innerHTML = "";
  for (const { fieldName, message } of items) {
    const li = document.createElement("li");
    if (fieldName && fields[fieldName]) {
      const link = document.createElement("a");
      link.href = `#${fieldName}`;
      link.textContent = `${fieldLabels[fieldName] || fieldName}: ${message}`;
      link.addEventListener("click", (e) => {
        e.preventDefault();
        fields[fieldName].focus();
      });
      li.appendChild(link);
    } else {
      li.textContent = message;
    }
    errorSummaryList.appendChild(li);
  }
  errorSummary.hidden = false;
}

function setFieldError(fieldName, message) {
  const input = fields[fieldName];
  const errEl = document.getElementById(`error-${fieldName}`);
  if (input) {
    input.classList.add("input-invalid");
    input.setAttribute("aria-invalid", "true");
  }
  if (errEl) errEl.textContent = message;
}

function validateClientSide() {
  clearErrors();
  const errors = [];

  if (!fields.trip_id.value.trim()) {
    errors.push({ fieldName: "trip_id", message: "Please select a trip." });
  }
  if (!fields.category.value.trim()) {
    errors.push({ fieldName: "category", message: "Please select a category." });
  }

  // Checks run in on-screen order, so the summary and the first focused field match the layout.
  if (!fields.expense_date.value.trim()) {
    errors.push({ fieldName: "expense_date", message: "Expense date is required." });
  }

  const rawAmount = fields.amount.value.trim();
  const parsedAmount = Number(rawAmount);
  if (!rawAmount) {
    errors.push({ fieldName: "amount", message: "Amount is required." });
  } else if (Number.isNaN(parsedAmount)) {
    errors.push({ fieldName: "amount", message: "Amount must be a number." });
  } else if (parsedAmount <= 0) {
    errors.push({ fieldName: "amount", message: "Amount must be greater than 0." });
  }

  const receipt = fields.receipt_path.value.trim().replaceAll("\\", "/");
  if (receipt && (receipt.startsWith("/") || receipt.split("/").includes(".."))) {
    errors.push({
      fieldName: "receipt_path",
      message: "Use a relative receipt path without '..'.",
    });
  }

  if (!fields.description.value.trim()) {
    errors.push({ fieldName: "description", message: "Description is required." });
  }

  if (errors.length > 0) {
    for (const err of errors) {
      setFieldError(err.fieldName, err.message);
    }
    showErrorSummary(errors);
    fields[errors[0].fieldName].focus();
    return false;
  }
  return true;
}

async function initForm() {
  let session;
  try {
    session = await restoreSession();
  } catch (err) {
    showErrorSummary([
      { fieldName: null, message: err.message || "Could not restore the session." },
    ]);
    submitBtn.disabled = true;
    return;
  }
  if (!session?.access_token) {
    formBanner.innerHTML = `You are signed out. <a href="${ROUTES.home}">Sign in</a> to create or edit a claim.`;
    formBanner.className = "banner banner-info";
    formBanner.hidden = false;
    claimForm.hidden = true;
    submitBtn.disabled = true;
    return;
  }

  if (editClaimId) {
    pageTitle.textContent = "Edit expense claim";
    pageLead.textContent = "You can change this claim until a reviewer decides on it.";
    submitBtn.textContent = "Save Changes";
    cancelLink.href = claimDetailUrl(editClaimId);
    backLink.href = cancelLink.href;
    backLink.textContent = "← Back to claim";
  }

  formLoading.hidden = false;
  claimForm.hidden = true;
  try {
    const [trips, policies, profile] = await Promise.all([
      listMyTrips(),
      listPolicies(),
      getVerifiedProfile(),
    ]);

    showUser(profile, session.user?.email);

    if (profile.role !== "employee") {
      showBanner("Only employees can create or edit claims. Finance reviewers review claims from the claims list.", "error");
      formLoading.hidden = true;
      claimForm.hidden = true;
      submitBtn.disabled = true;
      return;
    }

    for (const trip of trips) {
      const opt = document.createElement("option");
      opt.value = trip.id;
      opt.textContent = `${trip.name} (${trip.start_date} to ${trip.end_date})`;
      fields.trip_id.appendChild(opt);
    }

    for (const policy of policies) {
      const opt = document.createElement("option");
      opt.value = policy.category;
      opt.textContent = `${policy.category} (limit ${formatAmount(policy.limit_amount)})`;
      fields.category.appendChild(opt);
    }

    if (editClaimId) {
      const existing = await getClaim(editClaimId);
      fields.trip_id.value = existing.trip_id;
      fields.category.value = existing.category;
      fields.amount.value = String(existing.amount);
      fields.expense_date.value = existing.expense_date;
      fields.description.value = existing.description;
      fields.receipt_path.value = existing.receipt_path || "";

      if (existing.status !== "Submitted") {
        showErrorSummary([
          { fieldName: null, message: "Only Submitted claims can be edited." },
        ]);
        submitBtn.disabled = true;
      }
    }

    formLoading.hidden = true;
    claimForm.hidden = false;
  } catch (err) {
    formLoading.hidden = true;
    claimForm.hidden = false;
    showErrorSummary([
      { fieldName: null, message: err.message || "Could not load form data." },
    ]);
  }
}

claimForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (isSubmitting) return;

  hideBanner();
  if (!validateClientSide()) return;

  const payload = {
    trip_id: fields.trip_id.value,
    category: fields.category.value,
    amount: Number(fields.amount.value.trim()),
    expense_date: fields.expense_date.value,
    description: fields.description.value.trim(),
    receipt_path: fields.receipt_path.value.trim() || null,
  };

  // One key per draft: resubmitting the same content after a failure reuses it,
  // so the server can recognise a request it already stored.
  const draft = JSON.stringify(payload);
  if (!editClaimId && (!pendingCreate || pendingCreate.draft !== draft)) {
    pendingCreate = { draft, key: newIdempotencyKey() };
  }

  isSubmitting = true;
  submitBtn.disabled = true;
  submitBtn.textContent = editClaimId ? "Saving..." : "Submitting...";

  try {
    const saved = editClaimId
      ? await updateClaim(editClaimId, payload)
      : await createClaim(payload, pendingCreate.key);
    pendingCreate = null;

    setFlash(editClaimId ? "Changes saved." : "Claim submitted for review.");
    window.location.href = claimDetailUrl(saved.id);
  } catch (err) {
    if (err.field && fields[err.field]) {
      setFieldError(err.field, err.message);
      showErrorSummary([{ fieldName: err.field, message: err.message }]);
      fields[err.field].focus();
    } else {
      showErrorSummary([
        {
          fieldName: null,
          message: err.message || "Save failed. Your draft has been kept — please retry.",
        },
      ]);
      errorSummary.focus();
    }
  } finally {
    isSubmitting = false;
    submitBtn.disabled = false;
    submitBtn.textContent = editClaimId ? "Save Changes" : "Submit Claim";
  }
});

bindSignOut();
initForm();
