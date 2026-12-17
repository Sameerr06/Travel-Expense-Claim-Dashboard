// API client: the Supabase session kept in sessionStorage, token refresh,
// and request(), which calls the FastAPI backend with the caller's token.
// Feature calls live in auth_service.js and claims_service.js.
import { config } from "../../config.js";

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

export function authUrl(path) {
  return `${config.SUPABASE_URL.replace(/\/$/, "")}/auth/v1/${path}`;
}

export function authHeaders(accessToken = null) {
  return {
    apikey: config.SUPABASE_ANON_KEY,
    ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
  };
}

export function saveSession(data, fallbackEmail = "") {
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

export function notifySessionExpired() {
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

export async function postAuth(path, payload) {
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

export async function request(path, options = {}) {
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
