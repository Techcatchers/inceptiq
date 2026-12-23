import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useDocumentTitle } from "./title";

describe("useDocumentTitle", () => {
  it("leads with the parts, and puts the static title back after", () => {
    document.title = "INCEPTIQ";
    const { rerender, unmount } = renderHook(
      ({ parts }) => {
        useDocumentTitle(parts);
      },
      {
        initialProps: { parts: ["Comp plan FY27", "Home"] as string[] | null },
      },
    );
    expect(document.title).toBe("Comp plan FY27 · Home · INCEPTIQ");
    rerender({ parts: ["S&OP 2027", "Home"] });
    expect(document.title).toBe("S&OP 2027 · Home · INCEPTIQ");
    unmount();
    expect(document.title).toBe("INCEPTIQ");
  });

  it("leaves the static title alone with no parts", () => {
    document.title = "Requests · INCEPTIQ";
    renderHook(() => {
      useDocumentTitle(null);
    });
    expect(document.title).toBe("Requests · INCEPTIQ");
  });

  it("keeps its title when the route's own arrives later, and puts that one back", async () => {
    document.title = "INCEPTIQ";
    const { unmount } = renderHook(() => {
      useDocumentTitle(["Comp plan FY27", "Requests"]);
    });
    document.title = "Requests · INCEPTIQ"; // Next's streamed metadata
    await waitFor(() => {
      expect(document.title).toBe("Comp plan FY27 · Requests · INCEPTIQ");
    });
    unmount();
    expect(document.title).toBe("Requests · INCEPTIQ");
  });

  it("leaves a title set since by someone else alone on unmount", () => {
    document.title = "INCEPTIQ";
    const { unmount } = renderHook(() => {
      useDocumentTitle(["Comp plan FY27", "Home"]);
    });
    document.title = "CR-1042 · INCEPTIQ";
    unmount(); // before the observer runs: the newer title stays
    expect(document.title).toBe("CR-1042 · INCEPTIQ");
  });
});
