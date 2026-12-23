import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { approveReply, approveWorld, type ApproveWorld } from "@/test/approve-api";
import { serveCr, serveSim, server } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import type { SimWorld } from "@/test/simulate-api";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  vi.useRealTimers();
});

const SIMULATE = "/requests/?cr=CR-1061&tab=simulate";
const LENA = { user: "lena.brandt", role: "editor" as const };

/** CR-1061 on the CR page's Simulate tab: the generic world, plus the page's routes around it. */
function show(
  sim: Partial<SimWorld> = {},
  over: Partial<ApproveWorld> = {},
  who: { user: string; role: "admin" | "editor"; url?: string } = {
    user: "sofia.lindqvist",
    role: "admin",
  },
) {
  const world = serveSim({ ...sim, user: who.user });
  const a = approveWorld(over);
  server.use(
    http.all("/api/*", async ({ request }) => {
      const body: unknown =
        request.method === "GET" ? null : await request.json().catch(() => null);
      const reply = approveReply(world, a, {
        method: request.method,
        path: new URL(request.url).pathname,
        query: new URL(request.url).search,
        body,
      });
      return reply ? HttpResponse.json(reply.body as object, { status: reply.status }) : undefined;
    }),
  );
  at(who.url ?? SIMULATE);
  renderApp(<CrPage />, who);
  return { world, a };
}

/** The CR page and the whole generic tab render first: slower than one card. */
const SLOW = { timeout: 4000 };

const card = async (name: string | RegExp) =>
  (await screen.findByRole("heading", { name }, SLOW)).closest<HTMLElement>("[data-variant]") ??
  document.body;

describe("Simulate's switch", () => {
  it("gives a CR whose examples have no readings the generic tab, never asking for /behaviour", async () => {
    const { a } = show();
    expect(
      await screen.findByRole("heading", { name: /^PROTOLAB ran 3 times/ }, SLOW),
    ).toBeInTheDocument();
    expect(screen.queryByText("No readings yet")).not.toBeInTheDocument();
    expect(a.behaviourReads).toBe(0);
  });

  it("doesn't wait on the behaviour for a generic CR, even while PROTOLAB drafts", async () => {
    const { a } = show({ state: "running" });
    expect(
      await screen.findByRole("heading", { name: "PROTOLAB is simulating" }, SLOW),
    ).toBeInTheDocument();
    expect(screen.queryByText("No readings yet")).not.toBeInTheDocument();
    expect(a.behaviourReads).toBe(0);
  });

  it("keeps the seeded CR's commission what-if, from the engine's readings", async () => {
    serveCr({ stage: "decided" });
    at("/requests/?cr=CR-1042&tab=simulate");
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("table", { name: "What each reading pays" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /^PROTOLAB ran/ })).not.toBeInTheDocument();
  });
});

describe("the generic approve card", () => {
  it("shows the statement, each param's source and the scenario left out, then approves", async () => {
    const { a } = show();
    const approve = await card("Approve the behaviour");
    expect(within(approve).getByText(/^Orders from customers/)).toBeInTheDocument();
    const list = within(approve).getByRole("list", { name: "Where each value comes from" });
    expect(list).toHaveTextContent("discount_rate_bp 500The request: “5% loyalty discount”");
    expect(list).toHaveTextContent("returns_count NoD2 Decided");
    expect(list).toHaveTextContent("rounding_places 2pricing_rule.py L437–L438");
    expect(approve).toHaveTextContent(
      "1 scenario left out of the contract: S11, An order in euros.",
    );
    expect(approve).toHaveTextContent(/Approving pins it to SIM-0007 and fingerprint 4be07d2/);
    const user = userEvent.setup();
    await user.click(within(approve).getByRole("button", { name: "Approve the behaviour" }));
    expect(a.approvals).toEqual([
      { fingerprint: "4be07d2c9a11f0e83d5b27c46e90a1f2", simulation_id: "SIM-0007" },
    ]);
    const done = await screen.findByRole("heading", { name: "You approved the behaviour" });
    await waitFor(() => {
      expect(done).toHaveFocus();
    });
    expect(
      await screen.findByText(
        /PACTIQ built contract v1 from SIM-0007\. Its signers sign it next\./,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the contract" })).toHaveAttribute(
      "href",
      "/requests/contract/?cr=CR-1061&tab=overview",
    );
  });

  it("says Signed, never no signatures needed, once every signer has signed", async () => {
    // close_signing also lands in approved_for_dev after the last signature: the contract says which.
    show({}, { signed: true });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Approve the behaviour" }, SLOW));
    expect(await screen.findByText(/Signed: every signer has signed it\./)).toBeInTheDocument();
    expect(screen.queryByText(/No signatures needed/)).not.toBeInTheDocument();
  });

  it("never shows the old approval once a Keep starts a new run", async () => {
    const { world } = show(
      {},
      {},
      { user: "sofia.lindqvist", role: "admin", url: `${SIMULATE}&scenario=S8` }, // generated: database rows have no Edit a copy
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Approve the behaviour" }, SLOW));
    await screen.findByRole("heading", { name: "You approved the behaviour" });
    await user.click(screen.getByRole("button", { name: "Edit a copy" }));
    await user.click(screen.getByRole("button", { name: "Run in the sandbox" }));
    await user.click(await screen.findByRole("button", { name: /Keep this scenario/ }));
    // In sign-off now, Keep confirms in place.
    await user.click(await screen.findByRole("button", { name: "Keep Y1" }));
    expect(await screen.findByText("PROTOLAB is simulating")).toBeInTheDocument();
    expect(screen.queryByText("You approved the behaviour")).not.toBeInTheDocument();
    world.state = "ok";
    expect(await screen.findByText(/Approving pins it to SIM-0008/, {}, SLOW)).toBeInTheDocument();
    expect(screen.queryByText("You approved the behaviour")).not.toBeInTheDocument();
  });

  it("asks again when the approved version was superseded and no contract is live", async () => {
    // core/cr/stage_rows.py row 14a: a signer joined, the version went, the fingerprint didn't move.
    const { a } = show(
      {},
      {
        approved: { at: "2026-11-19T09:00:00Z", simulation_id: "SIM-0007" },
        superseded: "Finance was brought in, so contract v1 was superseded",
      },
    );
    const approve = await card("Approve the behaviour");
    expect(approve).toHaveTextContent(
      "Finance was brought in, so contract v1 was superseded. Approve again to build the next version.",
    );
    expect(screen.queryByRole("heading", { name: "You approved the behaviour" })).toBeNull();
    const user = userEvent.setup();
    await user.click(within(approve).getByRole("button", { name: "Approve the behaviour" }));
    expect(a.approvals).toHaveLength(1);
    expect(
      await screen.findByRole("heading", { name: "You approved the behaviour" }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Open the contract" })).toBeInTheDocument();
  });

  it("says a no-signer close needs no signatures", async () => {
    show({}, { noSigners: true });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Approve the behaviour" }, SLOW));
    expect(await screen.findByText(/No signatures needed at this risk level/)).toBeInTheDocument();
  });

  it("waits for the question LOGIQ asked, saying so", async () => {
    show({ state: "disagree" });
    const approve = await card("Approve the behaviour");
    expect(within(approve).getByText("Approve waits for D1.")).toBeInTheDocument();
    expect(within(approve).getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
    expect(within(approve).getByRole("list", { name: /Where each value/ })).toHaveTextContent(
      "Not decided · LOGIQ asked D1",
    );
  });

  it("waits while PROTOLAB simulates", async () => {
    show({ state: "running" });
    const approve = await card("Approve the behaviour");
    expect(
      within(approve).getByText("PROTOLAB is still simulating. Approve waits for it to finish."),
    ).toBeInTheDocument();
    expect(within(approve).getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
  });

  it("waits on an out-of-date simulation after a failed run", async () => {
    // The page saw the ok run first; then the run failed: its results stay, stale. The 2 s poll is
    // advanced by hand.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { world } = show();
    await card("Approve the behaviour");
    const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
    await user.click(screen.getByRole("button", { name: "Re-run" }));
    await user.click(await screen.findByRole("button", { name: "Run again" }));
    await screen.findByText("PROTOLAB is simulating");
    world.state = "error";
    await act(() => vi.advanceTimersByTimeAsync(2_000));
    expect(await screen.findByText(/^This simulation is out of date/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
  });

  it("shows anyone but the owner who approves, with no Approve button", async () => {
    show({}, {}, LENA);
    const approve = await card("Sofia Lindqvist approves the behaviour");
    expect(within(approve).queryByRole("button")).not.toBeInTheDocument();
    expect(approve).toHaveTextContent("Once they approve, PACTIQ builds the contract");
  });

  it("says in plain words why a 409 refused it", async () => {
    show(
      {},
      { refuse: { status: 409, body: { detail: "The behaviour changed: review it again" } } },
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Approve the behaviour" }, SLOW));
    expect(
      await screen.findByText(
        "The simulation changed since you opened it. What's shown now is the current one: review it, then approve.",
      ),
    ).toBeInTheDocument();
  });
});
