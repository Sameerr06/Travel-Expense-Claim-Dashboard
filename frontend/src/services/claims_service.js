// Claim, trip and expense-policy calls to the FastAPI backend.
import { request } from "./api_client.js";

export function listClaims(params = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  const qs = query.toString();
  return request(`/api/claims${qs ? `?${qs}` : ""}`);
}

export function getClaim(claimId) {
  return request(`/api/claims/${encodeURIComponent(claimId)}`);
}

export function reviewClaim(claimId, payload) {
  return request(`/api/claims/${encodeURIComponent(claimId)}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// The server stores the key with the claim, so sending the same key again
// (a retry after a lost response) returns that claim instead of a duplicate.
export function createClaim(payload, idempotencyKey) {
  return request("/api/claims", {
    method: "POST",
    body: JSON.stringify(payload),
    headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
  });
}

export function newIdempotencyKey() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function updateClaim(claimId, payload) {
  return request(`/api/claims/${encodeURIComponent(claimId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listMyTrips() {
  return request("/api/trips");
}

export function listPolicies() {
  return request("/api/policies");
}
