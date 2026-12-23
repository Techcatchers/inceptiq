import { afterEach, describe, expect, it, vi } from "vitest";
import { logout } from "./logout";
import { AUTH_UNAUTHORIZED_EVENT, getAuthToken, setAuthToken, setCustomAuth } from "./session";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("logout", () => {
  it("built-in: expires the cookie on the backend, clears storage, fires the event", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    setAuthToken("abc");
    const onEvent = vi.fn();
    window.addEventListener(AUTH_UNAUTHORIZED_EVENT, onEvent);
    await logout();
    window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, onEvent);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/auth/logout",
      expect.objectContaining({ method: "POST" }),
    );
    expect(getAuthToken()).toBeNull();
    expect(onEvent).toHaveBeenCalledOnce();
  });

  it("still signs out locally when the backend is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    setAuthToken("abc");
    await logout();
    expect(getAuthToken()).toBeNull();
  });

  it("custom: navigates to the vendor logout URL instead", async () => {
    const assign = vi.fn();
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("location", { assign });
    setCustomAuth(true, "/vendor/logout");
    await logout();
    expect(assign).toHaveBeenCalledWith("/vendor/logout");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(window.localStorage.length).toBe(0);
  });

  it("keeps each person's last project choice, and clears everything else", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    const choice = JSON.stringify({ slug: "snop-2027", name: "S&OP 2027" });
    window.localStorage.setItem("iq_project:sofia.lindqvist", choice);
    window.localStorage.setItem("iq_project", "comp-fy27");
    window.localStorage.setItem("something", "else");
    window.sessionStorage.setItem("iq_project", choice);
    await logout();
    expect(Object.keys(window.localStorage)).toEqual(["iq_project:sofia.lindqvist"]);
    expect(window.localStorage.getItem("iq_project:sofia.lindqvist")).toBe(choice);
    expect(window.sessionStorage.length).toBe(0);
  });
});
