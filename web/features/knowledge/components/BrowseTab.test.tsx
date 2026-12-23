import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveKb } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { KnowledgePage } from "./KnowledgePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.replace.mockClear();
  nav.push.mockClear();
});

describe("Knowledge base: Browse", () => {
  it("says what's shown politely, and Show more moves focus to the first new row", async () => {
    serveKb();
    at("/knowledge/?tab=browse&q=commission");
    renderApp(<KnowledgePage />);
    expect(
      await screen.findByText("62 matches for “commission” · showing 2", {
        selector: "[role=status]",
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "calculate_commission" })).toHaveAttribute(
      "href",
      "/knowledge/?node=13835",
    );
    expect(screen.getByText("Line item · IQ Comp Plan")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show more" }));
    await waitFor(() => {
      expect(screen.getByRole("link", { name: "commission_helper_0" })).toHaveFocus();
    });
    expect(screen.getByRole("status")).toHaveTextContent("62 matches for “commission”");
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("says when the next page didn't load, and Try again asks for it again", async () => {
    serveKb({ nextPageFails: 1 });
    at("/knowledge/?tab=browse&q=commission");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The next page didn't load")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "commission_helper_0" })).toBeInTheDocument();
    expect(screen.queryByText("The next page didn't load")).not.toBeInTheDocument();
  });

  it("searches after a pause, and filters by kind in place", async () => {
    serveKb();
    at("/knowledge/?tab=browse");
    renderApp(<KnowledgePage />);
    const box = await screen.findByRole("searchbox", { name: "Search the index" });
    await userEvent.type(box, "flt");
    await waitFor(() => {
      expect(nav.replace).toHaveBeenCalledWith("/knowledge/?tab=browse&q=flt", { scroll: false });
    });
    await userEvent.click(screen.getByRole("button", { name: /Kind:/ }));
    await waitFor(() => {
      expect(screen.getByRole("option", { name: /All kinds/ })).toHaveFocus();
    });
    await userEvent.click(screen.getByRole("option", { name: /Line items/ }));
    expect(nav.replace).toHaveBeenLastCalledWith("/knowledge/?tab=browse&q=flt&kind=line_item", {
      scroll: false,
    });
    await userEvent.click(screen.getByRole("button", { name: /Source:/ }));
    await userEvent.click(await screen.findByRole("option", { name: /Anaplan/ }));
    expect(nav.replace).toHaveBeenLastCalledWith("/knowledge/?tab=browse&q=flt&src=con_anaplan", {
      scroll: false,
    });
  });

  it("says what search covers when nothing matches", async () => {
    serveKb();
    at("/knowledge/?tab=browse&q=zzzz");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("Nothing matches “zzzz”")).toBeInTheDocument();
    expect(
      screen.getByText(/Try a shorter word, or choose All kinds and All sources/),
    ).toBeInTheDocument();
  });

  it("shows an entry's Show all as a removable chip", async () => {
    serveKb();
    at("/knowledge/?tab=browse&linked=13835&edge=calls&dir=in");
    renderApp(<KnowledgePage />);
    // Within the chip: the list's own row for the entry can render first or not (CI, 20 Nov).
    const remove = await screen.findByRole("button", { name: "Remove this filter" });
    const chip = remove.closest("p");
    if (!chip) throw new Error("the filter chip has no paragraph");
    expect(await within(chip).findByText("calculate_commission")).toBeInTheDocument();
    expect(screen.getByText("Calls")).toBeInTheDocument();
    await userEvent.click(remove);
    expect(nav.replace).toHaveBeenLastCalledWith("/knowledge/?tab=browse", { scroll: false });
  });

  it("says Browse didn't load inside its card", async () => {
    serveKb({ failing: true });
    at("/knowledge/?tab=browse");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("Browse didn't load")).toBeInTheDocument();
  });

  it("moves between tabs by the URL", async () => {
    serveKb();
    at("/knowledge/?tab=browse");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("tab", { name: "Sources" }));
    expect(nav.push).toHaveBeenCalledWith("/knowledge/");
  });
});
