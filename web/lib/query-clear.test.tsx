import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { AUTH_UNAUTHORIZED_EVENT } from "@/lib/auth/session";
import { clearQueries, QueryProvider, useQueryClient } from "./query";

function Provider({ children }: { children: ReactNode }) {
  return <QueryProvider retry={false}>{children}</QueryProvider>;
}

describe("clearQueries", () => {
  it("forgets every cached response on sign-out and on any 401", () => {
    const { result } = renderHook(() => useQueryClient(), { wrapper: Provider });
    const client = result.current;
    client.setQueryData(["org"], { name: "Kestrel" });
    window.dispatchEvent(new Event(AUTH_UNAUTHORIZED_EVENT));
    expect(client.getQueryData(["org"])).toBeUndefined();
    client.setQueryData(["org"], { name: "Kestrel" });
    clearQueries();
    expect(client.getQueryData(["org"])).toBeUndefined();
  });
});
