import { afterEach, describe, expect, it, vi } from "vitest";
import { AUTH_UNAUTHORIZED_EVENT, getAuthToken, setAuthToken } from "@/lib/auth/session";
import { apiFetch, errorDetail } from "./fetch";

const json = (body: unknown, init: ResponseInit = {}) =>
  new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" }, ...init });

afterEach(() => {
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

describe("apiFetch", () => {
  it("sends the bearer token and keeps a re-minted one", async () => {
    setAuthToken("old");
    const fetchMock = vi.fn().mockResolvedValue(json({}, { headers: { "X-Auth-Token": "new" } }));
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/api/crs");
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer old");
    expect(getAuthToken()).toBe("new");
  });

  it("clears the token and fires the event on a 401", async () => {
    setAuthToken("stale");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({}, { status: 401 })));
    const onEvent = vi.fn();
    window.addEventListener(AUTH_UNAUTHORIZED_EVENT, onEvent);
    await apiFetch("/api/crs");
    window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, onEvent);
    expect(getAuthToken()).toBeNull();
    expect(onEvent).toHaveBeenCalledOnce();
  });
});

describe("errorDetail", () => {
  it("prefers the backend detail, else names the status", async () => {
    expect(
      await errorDetail(json({ detail: "CR is locked" }, { status: 409 }), "Save failed"),
    ).toBe("CR is locked");
    expect(await errorDetail(new Response("oops", { status: 500 }), "Save failed")).toBe(
      "Save failed (HTTP 500)",
    );
  });
});
