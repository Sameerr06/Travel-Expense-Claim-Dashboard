import { config } from "../config.js";

const SESSION_KEY = "te_session";
const REFRESH_WINDOW_SECONDS = 60;
let refreshPromise = null;

export class ApiError extends Error {
  constructor(status, code, message, field = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

function authUrl(path) {
  return `${config.SUPABASE_URL.replace(/\/$/, "")}/auth/v1/${path}`;
}

function authHeaders(accessToken = null) {
  return {
    apikey: config.SUPABASE_ANON_KEY,
    ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
  };
}

function saveSession(data, fallbackEmail = "") {
  if (!data?.access_token || !data?.user?.id) {
    throw new ApiError(502, "auth_error", "Supabase did not return a valid session.");
  }
  const session = {
    access_token: data.access_token,
    refresh_token: data.refresh_token,
    expires_at: Math.floor(Date.now() / 1000) + Number(data.expires_in || 3600),
    user: {
      id: data.user.id,
      email: data.user.email || fallbackEmail,
    },
  };
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  return session;
}

function notifySessionExpired() {
  window.dispatchEvent(new CustomEvent("auth:session-expired"));
}

export function getSession() {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    const session = raw ? JSON.parse(raw) : null;
    if (session?.access_token) return session;
  } catch {
    clearSession();
  }
  return null;
}

export function clearSession() {
  sessionStorage.removeItem(SESSION_KEY);
}

async function postAuth(path, payload) {
  let response;
  try {
    response = await fetch(authUrl(path), {
      method: "POST",
      headers: {
        ...authHeaders(),
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new ApiError(0, "network_error", "Could not reach Supabase Auth.");
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(
      response.status,
      "auth_error",
      data.error_description || data.msg || data.message || "Authentication failed."
    );
  }
  return data;
}

export async function signInWithPassword(email, password) {
  const data = await postAuth("token?grant_type=password", { email, password });
  return saveSession(data, email);
}

export async function signUpWithPassword(email, password, fullName) {
  const data = await postAuth("signup", {
    email,
    password,
    data: { full_name: fullName },
  });
  if (data.access_token) {
    return { session: saveSession(data, email), confirmationRequired: false };
  }
  return { session: null, confirmationRequired: true };
}

async function refreshSession(session) {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      let response;
      try {
        response = await fetch(authUrl("token?grant_type=refresh_token"), {
          method: "POST",
          headers: {
            ...authHeaders(),
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ refresh_token: session.refresh_token }),
        });
      } catch {
        throw new ApiError(0, "network_error", "Could not refresh the Supabase session.");
      }

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 400 || response.status === 401) {
          clearSession();
          notifySessionExpired();
          return null;
        }
        throw new ApiError(
          response.status,
          "auth_error",
          data.error_description || data.msg || "Could not refresh the session."
        );
      }
      return saveSession(data, session.user?.email || "");
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export async function restoreSession() {
  const session = getSession();
  if (!session) return null;

  const expiresAt = Number(session.expires_at || 0);
  if (!expiresAt || expiresAt - Math.floor(Date.now() / 1000) > REFRESH_WINDOW_SECONDS) {
    return session;
  }
  if (!session.refresh_token) {
    clearSession();
    notifySessionExpired();
    return null;
  }
  return refreshSession(session);
}

// scope "global" ends every session of the user; "local" ends only this tab's.
export async function signOut(scope = "global") {
  const session = getSession();
  try {
    if (session?.access_token) {
      let response;
      try {
        response = await fetch(authUrl(`logout?scope=${scope}`), {
          method: "POST",
          headers: authHeaders(session.access_token),
        });
      } catch {
        throw new ApiError(0, "network_error", "Could not revoke the Supabase session.");
      }
      if (!response.ok && response.status !== 401) {
        throw new ApiError(response.status, "auth_error", "Could not revoke the Supabase session.");
      }
    }
  } finally {
    clearSession();
    notifySessionExpired();
  }
}

async function request(path, options = {}) {
  const session = await restoreSession();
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
    if (response.status === 401) {
      clearSession();
      notifySessionExpired();
    }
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

export function getVerifiedProfile() {
  return request("/api/me");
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
