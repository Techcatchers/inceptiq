import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useSearchText } from "./use-search-text";

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("useSearchText", () => {
  it("sends the text after a 300 ms pause, once", () => {
    const send = vi.fn();
    const { result } = renderHook(() => useSearchText("", send));
    act(() => {
      result.current[1]("flt");
    });
    act(() => {
      vi.advanceTimersByTime(299);
    });
    expect(send).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(send).toHaveBeenCalledExactlyOnceWith("flt");
  });

  it("takes a change from outside, and never its own send back over newer typing", () => {
    const send = vi.fn();
    const { result, rerender } = renderHook(({ sent }) => useSearchText(sent, send), {
      initialProps: { sent: "" },
    });
    act(() => {
      result.current[1]("fl");
    });
    act(() => {
      vi.advanceTimersByTime(300);
    });
    act(() => {
      result.current[1]("flt");
    });
    rerender({ sent: "fl" });
    expect(result.current[0]).toBe("flt");
    rerender({ sent: "commission" });
    expect(result.current[0]).toBe("commission");
  });
});
