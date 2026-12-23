// For you's follow-up notice card:
// every variant's words (started, archived, approved alone, part, whole with a scenario left
// out, the signer's and the requester's), Open's target, seen on show, and Dismiss with its Undo.
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { server } from "@/test/msw";
import { ARCHIVED, FOR_REQUESTER, replaced, started, WHOLE } from "@/test/notices";
import { renderApp } from "@/test/render";
import type { NoticeCard as Notice } from "../notice-schemas";
import { UNDO_MS } from "../useUndoWindow";
import { NoticeCard } from "./NoticeCard";

let posts: { path: string; body: unknown }[] = [];
beforeEach(() => {
  posts = [];
  server.use(
    http.post("/api/notices/*", async ({ request }) => {
      const body: unknown = await request.json().catch(() => null);
      posts.push({ path: new URL(request.url).pathname, body });
      return new HttpResponse(null, { status: 204 });
    }),
  );
});

const show = (card: Notice) => {
  const said = vi.fn<(s: string) => void>();
  renderApp(<NoticeCard card={card} focus onSay={said} />);
  return { said, region: screen.getByRole("region", { name: /CR-1061/ }) };
};

describe("a started notice", () => {
  it("quotes the follow-up, says who signs, and opens it", () => {
    const { region } = show(started());
    expect(
      within(region).getByRole("heading", { name: "Mei Chen is changing your request in CR-1061" }),
    ).toBeVisible();
    expect(
      within(region).getByText("“Pay 10% instead of 8% on deals over $500,000.”"),
    ).toBeVisible();
    expect(
      within(region).getByText(/If it changes a scenario Finance or Sales Operations signed here/),
    ).toBeVisible();
    expect(within(region).getByText("You'll see here when it's approved.")).toBeVisible();
    expect(within(region).getByText("You don't need to do anything.")).toBeVisible();
    expect(within(region).getByRole("link", { name: "Open CR-1061" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1061&tab=foryou",
    );
  });

  it("approved alone, leaves the parent's signers out", () => {
    const { region } = show(started({}, []));
    expect(within(region).queryByText(/signed here/)).not.toBeInTheDocument();
  });

  it("archived, says it's paused instead", () => {
    const { region } = show(ARCHIVED);
    expect(within(region).getByText(/^Paused: Mei Chen archived it/)).toBeVisible();
    expect(within(region).getByText(/you'll see here if it carries on/)).toBeVisible();
    expect(within(region).queryByText(/approves its behaviour/)).not.toBeInTheDocument();
  });

  it("is marked seen once shown", async () => {
    show({ ...started(), id: 777 });
    await vi.waitFor(() => {
      expect(posts).toContainEqual({ path: "/api/notices/seen", body: { ids: [777] } });
    });
    expect(posts.filter((p) => JSON.stringify(p.body) === '{"ids":[777]}')).toHaveLength(1);
  });
});

describe("a replaced notice", () => {
  it("for a signer: what replaced what, nothing changed, the kept system, and opens the contract", () => {
    const { region } = show(replaced());
    expect(
      within(region).getByRole("heading", {
        name: "CR-1061 changes nothing Sales Operations signed",
      }),
    ).toBeVisible();
    expect(within(region).getByRole("link", { name: "CR-1061" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1061&tab=foryou",
    );
    expect(region).toHaveTextContent(/replaces contract v2 for ERPNext\./);
    expect(
      within(region).getByText("All 9 scenarios you signed for ERPNext stay the same."),
    ).toBeVisible();
    expect(region).toHaveTextContent(/so Sales Operations wasn't asked to sign it\./);
    expect(region).toHaveTextContent(
      /IQ Comp Plan is still checked against contract v2, which stays as you signed it\./,
    );
    expect(
      within(region).getByRole("link", { name: "Open CR-1061's contract v1" }),
    ).toHaveAttribute("href", "/requests/contract/?cr=CR-1061&tab=overview&v=1");
  });

  it("whole, names the scenario left out and the field it needs", () => {
    const { region } = show(WHOLE);
    expect(region).toHaveTextContent(
      /replaces this whole contract, for ERPNext and IQ Comp Plan\./,
    );
    expect(
      within(region).getByText("8 of the 9 scenarios you signed stay the same."),
    ).toBeVisible();
    expect(
      within(region).getByText("S9, “Credit posted on the payout date”, isn't checked any more."),
    ).toBeVisible();
    expect(within(region).getByText("credit_posted_on").tagName).toBe("CODE");
    expect(within(region).queryByText(/still checked against/)).not.toBeInTheDocument();
  });

  it("for the requester: what she approved, and the scenarios that changed", () => {
    const { region } = show({ ...FOR_REQUESTER, same: 8, changed: ["S4"] });
    expect(
      within(region).getByRole("heading", { name: "CR-1061 changes 1 scenario you approved" }),
    ).toBeVisible();
    expect(region).toHaveTextContent(/, and adds 3 of its own\./);
    expect(region).toHaveTextContent("S4 changes: see it on CR-1061's contract.");
  });
});

describe("Dismiss", () => {
  it("holds with Undo, Undo restores it (a POST), and the window's end removes it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    const { said } = show(replaced());
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(said).toHaveBeenCalledWith("Notice dismissed.");
    const undo = await screen.findByRole("button", { name: "Undo" });
    expect(undo).toHaveFocus();
    expect(screen.getByText("Dismissed")).toBeVisible();
    await user.click(undo);
    expect(await screen.findByRole("heading", { name: /changes nothing/ })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    await act(() => vi.advanceTimersByTimeAsync(UNDO_MS + 100));
    expect(screen.queryByText("Dismissed")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /changes nothing/ })).not.toBeInTheDocument();
    expect(posts.filter((p) => p.path !== "/api/notices/seen").map((p) => p.path)).toEqual([
      "/api/notices/502/dismiss",
      "/api/notices/502/restore",
      "/api/notices/502/dismiss",
    ]);
    vi.useRealTimers();
  });

  it("a failed dismiss brings the card back, with the error", async () => {
    server.use(
      http.post("/api/notices/502/dismiss", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    const user = userEvent.setup();
    show(replaced());
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Couldn't dismiss it: The database is unavailable. Try again.",
    );
    expect(screen.getByRole("heading", { name: /changes nothing/ })).toBeVisible();
  });
});
