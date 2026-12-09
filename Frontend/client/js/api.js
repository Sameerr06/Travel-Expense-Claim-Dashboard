import { config } from "../config.js";

const SESSION_KEY = "te_session";

export class ApiError extends Error {
  constructor(status, code, message, field = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

export function getSession() {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearSession() {
  sessionStorage.removeItem(SESSION_KEY);
}

export async function signInWithPassword(email, password) {
  const url = `${config.SUPABASE_URL.replace(/\/$/, "")}/auth/v1/token?grant_type=password`;
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: {
        apikey: config.SUPABASE_ANON_KEY,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ email, password }),
    });
  } catch {
    throw new ApiError(0, "network_error", "Could not reach Supabase Auth.");
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(
      response.status,
      "auth_error",
      data.error_description || data.msg || "Sign-in failed."
    );
  }

  const session = {
    access_token: data.access_token,
    user: {
      id: data.user?.id || "",
      email: data.user?.email || email,
    },
  };
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  return session;
}

async function request(path, options = {}) {
  const session = getSession();
  const headers = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(session?.access_token
      ? { Authorization: `Bearer ${session.access_token}` }
      : {}),
    ...options.headers,
  };

  let response;
  try {
    response = await fetch(`${config.API_BASE_URL.replace(/\/$/, "")}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      0,
      "network_error",
      "Could not reach the API server. Check that FastAPI is running and try again."
    );
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const err = data?.error;
    throw new ApiError(
      response.status,
      err?.code || "api_error",
      err?.message || `Request failed (${response.status})`,
      err?.field || null
    );
  }

  return data;
}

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

export function createClaim(payload) {
  return request("/api/claims", {
    method: "POST",
    body: JSON.stringify(payload),
  });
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
