import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { combine, QueryProvider, useQuery } from "./query";

function Counter({ fn }: { fn: () => Promise<number> }) {
  const { data } = useQuery({ queryKey: ["n"], queryFn: fn, staleTime: 0 });
  return <p>{data ?? "…"}</p>;
}

describe("query", () => {
  it("refetches when the window regains focus, not only on visibilitychange", async () => {
    let n = 0;
    const fn = vi.fn(() => Promise.resolve(++n));
    render(
      <QueryProvider retry={false}>
        <Counter fn={fn} />
      </QueryProvider>,
    );
    expect(await screen.findByText("1")).toBeInTheDocument();
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => {
      expect(fn).toHaveBeenCalledTimes(2);
    });
  });

  it("combines queries: the first failure, with a retry, and whether any is loading", () => {
    const refetch = vi.fn(() => Promise.resolve());
    const ok = { isError: false, isPending: false, error: null, refetch };
    const bad = { isError: true, isPending: false, error: new Error("x"), refetch };
    expect(combine([ok, { ...ok, isPending: true }])).toEqual({ failure: null, pending: true });
    const { failure } = combine([ok, bad]);
    expect(failure?.error).toBe(bad.error);
    failure?.retry();
    expect(refetch).toHaveBeenCalled();
  });
});
