// Stop LOGIQ, Edit request and Run again as written on the CR page (ADR 0008 §6), against the CR-1042
// world on MSW (test/cr-cancel-api.ts), for the owner and for someone who can only look.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const CR = "/requests/?cr=CR-1042";
const KENJI = { user: "kenji.watanabe", role: "editor" as const };
const LONG =
  "This is a test flow to see what we can get from models. Read the IQ Comp Plan and IQ Forecast models, and say which line items a change to the commission rate would touch.";
const EDITED =
  "Read the IQ Forecast model and list its Cash flow line items. Don't change any model.";
const CANCELLED_AT = "2026-11-14T17:05:06Z";
const stopped = { logiq: "cancelled", text: LONG, cancelledAt: CANCELLED_AT } as const;
const banner = () => screen.getByRole("banner");
/** The stage's line, not its polite region's copy of it. */
const SPOKEN = "[role=status], script, style";
/** Every polite region's words: the header's run region and the stage's. */
const said = () => screen.getAllByRole("status").map((s) => s.textContent);

describe("stopping LOGIQ", () => {
  it("confirms in place, stops, and lands on the cancelled card with the way back", async () => {
    const world = serveCr({ logiq: "understand", text: LONG });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByRole("timer")).toHaveTextContent(/^0:4\d$/);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "This is a test flow to see what we can get from models",
    );
    expect(screen.getByRole("figure", { name: "The request" })).toHaveTextContent(
      "say which line items a change to the commission rate would touch.",
    );
    await user.click(screen.getByRole("button", { name: "Stop LOGIQ" }));
    const confirm = screen.getByRole("group", { name: /Stop LOGIQ\?/ });
    expect(confirm).toHaveTextContent("Work so far is kept; nothing more is spent.");
    expect(within(confirm).getByRole("button", { name: "Stop now" })).toHaveFocus();
    await user.click(within(confirm).getByRole("button", { name: "Stop now" }));
    const card = await screen.findByRole("heading", { name: "LOGIQ stopped" });
    expect(world.logiq).toBe("cancelled");
    await waitFor(() => {
      expect(card.closest("[tabindex]")).toHaveFocus();
    });
    expect(said()).toContain("LOGIQ stopped. Nothing more is spent.");
    const stage = within(banner()).getByRole("group", { name: "Where CR-1042 is" });
    expect(within(stage).getByText("On hold: you stopped LOGIQ", { ignore: SPOKEN })).toBeVisible();
    expect(card.closest("[tabindex]")).toHaveTextContent(/Cancelled by you .+, after 0:4\d/);
    expect(within(banner()).getByRole("button", { name: "Edit request" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run again as written" })).toBeInTheDocument();
  });

  it("keeps running on Esc, with focus back on Stop LOGIQ", async () => {
    serveCr({ logiq: "explore", text: LONG });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(
      within(await screen.findByRole("banner")).getByText("LOGIQ is reading the code", {
        ignore: SPOKEN,
      }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Stop LOGIQ" }));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("group", { name: /Stop LOGIQ\?/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Stop LOGIQ" })).toHaveFocus();
  });

  it("shows Stopping, frozen, until the stop answers (once the job has really stopped)", async () => {
    serveCr({ logiq: "understand", text: LONG, holdCancel: true });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Stop LOGIQ" }));
    await user.click(screen.getByRole("button", { name: "Stop now" }));
    expect(await screen.findByRole("button", { name: "Stopping…" })).toBeDisabled();
    expect(screen.queryByRole("timer")).toBeNull();
    const card = screen.getByRole("heading", { name: "LOGIQ is stopping" }).closest("[tabindex]");
    // The header's status announces it; the card isn't a live region too.
    expect(card).not.toHaveAttribute("aria-live");
    expect(said()).toContain("Stopping LOGIQ…");
  });

  it("says LOGIQ had already finished when the stop finds nothing running", async () => {
    const world = serveCr({ logiq: "understand", text: LONG });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Stop LOGIQ" }));
    world.logiq = "failed";
    await user.click(screen.getByRole("button", { name: "Stop now" }));
    await waitFor(() => {
      expect(said()).toContain("LOGIQ had already finished.");
    });
  });
});

describe("editing the request", () => {
  it("saves in place, keeps the text when saving fails, then runs the edited request", async () => {
    const world = serveCr({ ...stopped, failEdit: 0 });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Edit request" }));
    const field = screen.getByRole("textbox", { name: "Request" });
    expect(field).toHaveFocus();
    expect(field).toHaveAccessibleDescription(/^Saving reads it again from the start/);
    expect(screen.getByText(/You're editing the request above/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run again as written" })).toBeNull();
    await user.clear(field);
    expect(await screen.findByRole("alert")).toHaveTextContent("Write the request before saving.");
    expect(screen.getByRole("button", { name: "Save and run" })).toBeDisabled();
    await user.type(field, EDITED);
    await user.click(screen.getByRole("button", { name: "Save and run" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Not saved: INCEPTIQ couldn't be reached. Your text is still here, so try again.",
    );
    expect(field).toHaveValue(EDITED);
    expect(field).toHaveAttribute("aria-invalid", "true");
    world.failEdit = undefined;
    await user.click(field);
    await user.keyboard("{Control>}{Enter}{/Control}"); // Ctrl+Enter saves, as Cmd+Enter does
    expect(
      await screen.findByRole("heading", { name: "LOGIQ is reading the edited request" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Read the IQ Forecast model and list its Cash flow line items",
    );
    expect(screen.getByText(/^Edited by Sofia Lindqvist ·/)).toHaveTextContent(
      "the earlier text is in Conversation",
    );
    expect(said()).toContain("Saved. LOGIQ is reading the edited request.");
    expect(world.edits?.[0]?.from).toBe(LONG);
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /edited request/ }).closest("[tabindex]"),
      ).toHaveFocus();
    });
  });

  it("says who may edit when the server refuses, and Cancel edit returns to the card", async () => {
    serveCr({ ...stopped, failEdit: 403 });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Edit request" }));
    await user.click(screen.getByRole("button", { name: "Save and run" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Only Sofia Lindqvist or an admin can edit this request.",
    );
    await user.click(screen.getByRole("button", { name: "Cancel edit" }));
    expect(screen.queryByRole("textbox", { name: "Request" })).toBeNull();
    expect(
      screen.getByRole("heading", { name: "LOGIQ stopped" }).closest("[tabindex]"),
    ).toHaveFocus();
  });

  it("runs it again as written, with no edit", async () => {
    const world = serveCr(stopped);
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Run again as written" }));
    expect(
      await screen.findByRole("heading", { name: "LOGIQ is reading the request" }),
    ).toBeInTheDocument();
    expect(world.edits).toBeUndefined();
    expect(screen.getByRole("button", { name: "Stop LOGIQ" })).toBeInTheDocument();
  });
});

describe("after approvals, and for people who can only look", () => {
  it("gives the owner the read-only reason and Run again as written as the primary", async () => {
    serveCr({
      logiq: "cancelled",
      locked: true,
      cancelledAt: CANCELLED_AT,
      stoppedStage: "explore",
    });
    at(CR);
    renderApp(<CrPage />);
    expect(
      await screen.findByText(/Read-only since approvals were requested on 13 Nov 2026/),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Raise a new request" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("button", { name: "Edit request" })).toBeNull();
    expect(
      screen.getByRole("heading", { name: "LOGIQ stopped reading the code" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run again as written" })).toBeInTheDocument();
    // CR-1042's title is the whole request: no panel.
    expect(screen.queryByRole("figure")).toBeNull();
  });

  it("shows Kenji the state with no controls, no lock line and a plain card", async () => {
    serveCr({ ...stopped, locked: true, user: KENJI.user });
    at(CR);
    renderApp(<CrPage />, KENJI);
    const card = (await screen.findByRole("heading", { name: "LOGIQ stopped" })).closest(
      "[tabindex]",
    );
    expect(card).toHaveTextContent(/Cancelled by Sofia Lindqvist /);
    expect(card).toHaveTextContent(
      "It runs again when Sofia edits the request or runs it as written. Nothing is waiting for you.",
    );
    expect(within(banner()).queryAllByRole("button", { name: /Edit|Stop|Run/ })).toEqual([]);
    expect(screen.queryByText(/Read-only since/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Run again as written" })).toBeNull();
  });

  it("never offers Kenji Stop LOGIQ while it runs; the timer still counts", async () => {
    serveCr({ logiq: "understand", text: LONG, user: KENJI.user });
    at(CR);
    renderApp(<CrPage />, KENJI);
    expect(await screen.findByRole("timer")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop LOGIQ" })).toBeNull();
  });

  it("puts the cancel and the edit, with its earlier text, in Conversation and Timeline", async () => {
    serveCr({ ...stopped, edits: [{ from: "The first wording.", at: "2026-11-14T17:08:40Z" }] });
    at(`${CR}&tab=conversation`);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText("Cancelled by Sofia Lindqvist")).toBeInTheDocument();
    expect(screen.getByText("Request edited by Sofia Lindqvist")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show the earlier text" }));
    expect(screen.getByText("The first wording.")).toBeVisible();
  });

  it("lists the cancel and the edit on the Timeline", async () => {
    serveCr({ ...stopped, edits: [{ from: "The first wording.", at: "2026-11-14T17:08:40Z" }] });
    at(`${CR}&tab=timeline`);
    renderApp(<CrPage />);
    expect(await screen.findByText("Request edited by Sofia Lindqvist")).toBeInTheDocument();
    expect(screen.getByText("Cancelled by Sofia Lindqvist")).toBeInTheDocument();
    // Each one starts a stage of its own, which doesn't repeat what the row beside it says.
    expect(screen.getByText("On hold")).toBeInTheDocument();
    expect(screen.getByText("Reopened")).toBeInTheDocument();
    expect(screen.getAllByText(/Cancelled by Sofia Lindqvist/)).toHaveLength(1);
    expect(screen.queryByText(/The request was edited/)).toBeNull();
  });
});
