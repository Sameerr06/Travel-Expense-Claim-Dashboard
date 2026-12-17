// Sign-in, sign-up, sign-out and the verified profile (role) from the API.
import {
  ApiError,
  authHeaders,
  authUrl,
  clearSession,
  getSession,
  notifySessionExpired,
  postAuth,
  request,
  saveSession,
} from "./api_client.js";

export { getSession, restoreSession } from "./api_client.js";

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

export function getVerifiedProfile() {
  return request("/api/me");
}
