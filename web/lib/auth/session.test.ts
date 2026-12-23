import { afterEach, describe, expect, it } from "vitest";
import {
  clearAuthToken,
  getAuthToken,
  setAuthToken,
  setCustomAuth,
  vendorLogoutUrl,
} from "./session";

afterEach(() => {
  window.localStorage.clear();
});

describe("session", () => {
  it("stores and clears the token, and never writes a cookie", () => {
    setAuthToken("abc");
    expect(getAuthToken()).toBe("abc");
    expect(document.cookie).not.toContain("iq_auth_token");
    clearAuthToken();
    expect(getAuthToken()).toBeNull();
  });

  it("knows the vendor logout URL only in custom mode", () => {
    setCustomAuth(true, "/vendor/logout");
    expect(vendorLogoutUrl()).toBe("/vendor/logout");
    setCustomAuth(false, "/vendor/logout");
    expect(vendorLogoutUrl()).toBeNull();
  });
});
