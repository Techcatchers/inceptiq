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
});

describe("Knowledge base: Decisions", () => {
  it("lists the org's in force, counts each state, and filters to the project in place", async () => {
    serveKb();
    at("/knowledge/?tab=decisions");
    renderApp(<KnowledgePage />);
    expect(
      await screen.findByText("43 in force across Kestrel Components' projects · showing 2"),
    ).toBeInTheDocument();
    expect(await screen.findByRole("radio", { name: "Superseded 11" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Retired 0" })).toBeInTheDocument();
    const row = screen.getByRole("link", { name: "Customer credits reduce the commission basis" });
    expect(row).toHaveAttribute("href", "/knowledge/?decision=D-0142");
    expect(row.closest("li")).toHaveTextContent(
      "D-0142 · commission.basis.customer_credits · Priya Raman for Finance · 6 days ago in CR-0991 · reused in 2 requests · Commission FY27",
    );
    await userEvent.click(screen.getByRole("checkbox", { name: "This project's requests" }));
    expect(nav.replace).toHaveBeenLastCalledWith("/knowledge/?tab=decisions&proj=1", {
      scroll: false,
    });
    await userEvent.click(screen.getByRole("radio", { name: "Retired 0" }));
    expect(nav.replace).toHaveBeenLastCalledWith("/knowledge/?tab=decisions&status=retired", {
      scroll: false,
    });
    await userEvent.click(screen.getByRole("button", { name: "Show more" }));
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
    });
  });

  it("says when the next page of decisions didn't load", async () => {
    serveKb({ nextPageFails: 1 });
    at("/knowledge/?tab=decisions");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("button", { name: "Show more" }));
    expect(await screen.findByText("The next page didn't load")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => {
      expect(screen.queryByText("The next page didn't load")).not.toBeInTheDocument();
    });
  });

  it("says the scope for the project's requests, and when no decision is retired", async () => {
    serveKb();
    at("/knowledge/?tab=decisions&status=retired&proj=1");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("No decision is retired.")).toBeInTheDocument();
    expect(
      screen.getByText(/Only decisions decided or reused on Commission FY27's requests/),
    ).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "This project's requests" })).toBeChecked();
  });
});

describe("Knowledge base: a decision", () => {
  it("shows the decision, what it relied on, its reuse and history", async () => {
    serveKb();
    at("/knowledge/?decision=D-0142");
    renderApp(<KnowledgePage />);
    const title = await screen.findByRole("heading", {
      level: 1,
      name: "Customer credits reduce the commission basis",
    });
    expect(title).toHaveFocus();
    expect(screen.getByText(/credits_reduce_basis = true/)).toBeInTheDocument();
    expect(screen.getByText("at b77d0e1 when decided")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Reused in 1 request" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "D-0184" })).toHaveAttribute(
      "href",
      "/knowledge/?decision=D-0184",
    );
  });

  it("refuses an empty reason, shows a 409 in the dialog, then retires and says so", async () => {
    const world = serveKb();
    at("/knowledge/?decision=D-0142");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("button", { name: "Retire" }));
    const dialog = await screen.findByRole("dialog", { name: "Retire D-0142?" });
    expect(within(dialog).getByRole("button", { name: "Keep it" })).toHaveFocus();
    expect(dialog).toHaveTextContent("CR-1043 keeps it");
    await userEvent.click(within(dialog).getByRole("button", { name: "Retire D-0142" }));
    expect(within(dialog).getByText("Say why, in a few words.")).toBeInTheDocument();
    const reason = within(dialog).getByRole("textbox", { name: "Why retire it?" });
    expect(reason).toHaveFocus();
    await userEvent.type(reason, "409 again");
    await userEvent.click(within(dialog).getByRole("button", { name: "Retire D-0142" }));
    expect(await within(dialog).findByText("Already superseded by D-0177")).toBeInTheDocument();
    await userEvent.clear(reason);
    await userEvent.type(reason, "Finance changed the policy");
    await userEvent.click(within(dialog).getByRole("button", { name: "Retire D-0142" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(world.sent?.at(-1)?.body).toEqual({ reason: "Finance changed the policy" });
    expect(await screen.findByText("D-0142 retired")).toBeInTheDocument();
    await waitFor(() => {
      expect(
        screen.getByText("Customer credits reduce the commission basis", { selector: "h1" }),
      ).toHaveFocus();
    });
    expect(screen.getAllByText(/Retired by Sofia Lindqvist/).length).toBeGreaterThan(0);
    expect(screen.queryByRole("heading", { name: "Retire or supersede" })).not.toBeInTheDocument();
  });

  it("supersedes only with a chosen later decision on the key", async () => {
    const world = serveKb();
    at("/knowledge/?decision=D-0142");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("button", { name: "Supersede" }));
    const dialog = await screen.findByRole("dialog", { name: "Supersede D-0142?" });
    await userEvent.type(
      within(dialog).getByRole("textbox", { name: "Why supersede it?" }),
      "Newer rule",
    );
    await userEvent.click(within(dialog).getByRole("button", { name: "Supersede D-0142" }));
    expect(within(dialog).getByText("Choose the decision that replaces it.")).toBeInTheDocument();
    expect(within(dialog).getAllByRole("radio")[0]).toHaveFocus();
    await userEvent.click(
      within(dialog).getByRole("radio", { name: /except credits for returned hardware/ }),
    );
    await userEvent.click(within(dialog).getByRole("button", { name: "Supersede with D-0184" }));
    await waitFor(() => {
      expect(world.sent?.at(-1)?.body).toEqual({ reason: "Newer rule", superseded_by: "D-0184" });
    });
  });

  it("says a decision that doesn't exist", async () => {
    serveKb();
    at("/knowledge/?decision=D-9999");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("This decision doesn't exist")).toBeInTheDocument();
  });
});
