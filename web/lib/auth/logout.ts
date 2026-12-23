// The single sign-out entry point (PRD 12 §8): built-in logout
// asks the backend to expire the httpOnly cookie, which scripts can't clear themselves.
import { apiFetch } from "@/lib/api/fetch";
import { AUTH_UNAUTHORIZED_EVENT, vendorLogoutUrl } from "@/lib/auth/session";
import { clearQueries } from "@/lib/query";

// Each person's last project choice (`iq_project:<login>`, features/profile) survives signing out,
// since it's kept per login; everything else in localStorage goes.
const CHOICE_PREFIX = "iq_project:";

function clearStorageKeepingChoices() {
  const kept = Object.keys(window.localStorage)
    .filter((key) => key.startsWith(CHOICE_PREFIX))
    .map((key) => [key, window.localStorage.getItem(key) ?? ""] as const);
  window.localStorage.clear();
  for (const [key, value] of kept) window.localStorage.setItem(key, value);
}

export async function logout(): Promise<void> {
  const vendorUrl = vendorLogoutUrl();
  if (!vendorUrl) {
    await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => undefined);
  }
  clearStorageKeepingChoices();
  window.sessionStorage.clear();
  clearQueries(); // the next user never sees the last one's data
  if (vendorUrl) {
    window.location.assign(vendorUrl); // revokes the vendor session, then back to its login
    return;
  }
  window.dispatchEvent(new Event(AUTH_UNAUTHORIZED_EVENT));
}
