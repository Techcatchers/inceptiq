// The built-in token lives in localStorage
// and goes out as a bearer header. The backend also sets it as the httpOnly `iq_auth_token`
// cookie, which carries plain requests and SSE; page scripts never touch that cookie.
const TOKEN_KEY = "iq_auth_token";
const CUSTOM_MODE_KEY = "iq_custom_auth";
const CUSTOM_LOGOUT_KEY = "iq_custom_logout_url";

/** Fired on any 401 and on a built-in logout; AuthGate listens and re-checks the session. */
export const AUTH_UNAUTHORIZED_EVENT = "iq_auth_unauthorized";

export function getAuthToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearAuthToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

/** Custom vendor auth has no token of ours; remember the mode and the vendor logout URL. */
export function setCustomAuth(active: boolean, logoutUrl: string | null): void {
  if (active) window.localStorage.setItem(CUSTOM_MODE_KEY, "1");
  else window.localStorage.removeItem(CUSTOM_MODE_KEY);
  if (logoutUrl) window.localStorage.setItem(CUSTOM_LOGOUT_KEY, logoutUrl);
  else window.localStorage.removeItem(CUSTOM_LOGOUT_KEY);
}

/** The vendor logout URL when custom auth is on and one is configured, else null. */
export function vendorLogoutUrl(): string | null {
  return window.localStorage.getItem(CUSTOM_MODE_KEY) === "1"
    ? window.localStorage.getItem(CUSTOM_LOGOUT_KEY)
    : null;
}
