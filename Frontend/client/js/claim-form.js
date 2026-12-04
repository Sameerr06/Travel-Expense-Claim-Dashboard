import {
  createClaim,
  getClaim,
  getSession,
  listMyTrips,
  listPolicies,
  updateClaim,
} from "./api.js";

const params = new URLSearchParams(window.location.search);
const editClaimId = params.get("id");

const pageTitle = document.getElementById("page-title");
const formBanner = document.getElementById("form-banner");
const formLoading = document.getElementById("form-loading");
const claimForm = document.getElementById("claim-form");
const submitBtn = document.getElementById("submit-btn");
const cancelLink = document.getElementById("cancel-link");

const fields = {
  trip_id: document.getElementById("trip_id"),
  category: document.getElementById("category"),
  amount: document.getElementById("amount"),
  expense_date: document.getElementById("expense_date"),
  description: document.getElementById("description"),
  receipt_path: document.getElementById("receipt_path"),
};

let isSubmitting = false;

function showBanner(message, type = "error") {
  formBanner.textContent = message;
  formBanner.className = `banner banner-${type}`;
  formBanner.hidden = false;
}

function hideBanner() {
  formBanner.hidden = true;
}

function clearFieldErrors() {
  for (const [name, input] of Object.entries(fields)) {
    input.classList.remove("input-invalid");
    const errEl = document.getElementById(`error-${name}`);
    if (errEl) errEl.textContent = "";
  }
}

function setFieldError(fieldName, message) {
  const input = fields[fieldName];
  const errEl = document.getElementById(`error-${fieldName}`);
  if (input) input.classList.add("input-invalid");
  if (errEl) errEl.textContent = message;
}

function validateClientSide() {
  clearFieldErrors();
  let firstInvalid = null;

  if (!fields.trip_id.value.trim()) {
    setFieldError("trip_id", "Please select a trip.");
    firstInvalid = firstInvalid || fields.trip_id;
  }
  if (!fields.category.value.trim()) {
    setFieldError("category", "Please select a category.");
    firstInvalid = firstInvalid || fields.category;
  }

  const rawAmount = fields.amount.value.trim();
  const parsedAmount = Number(rawAmount);
  if (!rawAmount || Number.isNaN(parsedAmount)) {
    setFieldError("amount", "Amount must be a number.");
    firstInvalid = firstInvalid || fields.amount;
  } else if (parsedAmount <= 0) {
    setFieldError("amount", "Amount must be greater than 0.");
    firstInvalid = firstInvalid || fields.amount;
  }

  if (!fields.expense_date.value.trim()) {
    setFieldError("expense_date", "Expense date is required.");
    firstInvalid = firstInvalid || fields.expense_date;
  }
  if (!fields.description.value.trim()) {
    setFieldError("description", "Description is required.");
    firstInvalid = firstInvalid || fields.description;
  }

  if (firstInvalid) {
    firstInvalid.focus();
    return false;
  }
  return true;
}

async function initForm() {
  const session = getSession();
  if (!session?.access_token) {
    showBanner("Sign in on the Claims List page before creating or editing a claim.", "info");
    submitBtn.disabled = true;
    return;
  }

  if (editClaimId) {
    pageTitle.textContent = "Edit Expense Claim";
    submitBtn.textContent = "Save Changes";
    cancelLink.href = `detail.html?id=${encodeURIComponent(editClaimId)}`;
  }

  formLoading.hidden = false;
  claimForm.hidden = true;
  try {
    const [trips, policies] = await Promise.all([
      listMyTrips(),
      listPolicies(),
    ]);

    for (const trip of trips) {
      const opt = document.createElement("option");
      opt.value = trip.id;
      opt.textContent = `${trip.name} (${trip.start_date} to ${trip.end_date})`;
      fields.trip_id.appendChild(opt);
    }

    for (const policy of policies) {
      const opt = document.createElement("option");
      opt.value = policy.category;
      opt.textContent = `${policy.category} (limit Rs ${Number(policy.limit_amount).toFixed(2)})`;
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
        showBanner("Only Submitted claims can be edited.", "error");
        submitBtn.disabled = true;
      }
    }

    formLoading.hidden = true;
    claimForm.hidden = false;
  } catch (err) {
    formLoading.hidden = true;
    claimForm.hidden = false;
    showBanner(err.message || "Could not load form data.", "error");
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

  isSubmitting = true;
  submitBtn.disabled = true;
  submitBtn.textContent = editClaimId ? "Saving..." : "Submitting...";

  try {
    const saved = editClaimId
      ? await updateClaim(editClaimId, payload)
      : await createClaim(payload);

    window.location.href = `detail.html?id=${encodeURIComponent(saved.id)}`;
  } catch (err) {
    if (err.field && fields[err.field]) {
      setFieldError(err.field, err.message);
      fields[err.field].focus();
    } else {
      showBanner(err.message || "Save failed. Your draft has been kept — please retry.", "error");
    }
  } finally {
    isSubmitting = false;
    submitBtn.disabled = false;
    submitBtn.textContent = editClaimId ? "Save Changes" : "Submit Claim";
  }
});

initForm();
