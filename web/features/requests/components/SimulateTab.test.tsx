import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { serveCr, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { act, stageAt } from "@/test/stage";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const SIMULATE = "/requests/?cr=CR-1042&tab=simulate";

describe("Simulate", () => {
  it("shows what each reading pays, from the engine, and opens a payout's working", async () => {
    serveCr({ stage: "decided" });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const table = await screen.findByRole("table", { name: "What each reading pays" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringMatching(/^A · Policy v2, original amount.*\$300,000.*8%.*\$24,000/),
      expect.stringMatching(/^B · Re-based on the amendment.*\$225,000.*8%.*\$18,000/),
      expect.stringMatching(/^C · The credit reduces the basis.*\$250,000.*8%.*\$20,000/),
      expect.stringMatching(/^D · Old policy, by booking date.*\$300,000.*6%.*\$18,000/),
    ]);
    expect(screen.getByText(/Its customer has a \$50,000 on-account credit/)).toBeInTheDocument();
    // The engine's differences from the as-is reading (D), and when it ran.
    expect(within(table).getByText("$6,000 more than today")).toBeInTheDocument();
    expect(within(table).getByText("$4,000 less than today")).toBeInTheDocument();
    expect(within(table).getByText("What the systems pay today")).toBeInTheDocument();
    expect(screen.getByText("Every payout computed by the engine · 10:31:02")).toBeInTheDocument();
    await user.click(within(table).getByRole("link", { name: /how reading D is computed/ }));
    expect(await screen.findByText("6% × $300,000 = $18,000")).toBeInTheDocument();
  });

  it("asks the requester to approve again when the seeded contract was superseded", async () => {
    // Row 14a on the seeded path: approved, no contract live (a signer joined).
    const world = serveCr({
      stage: "approved",
      superseded: true,
      crStage: stageAt({
        step: "approve",
        state: "action",
        label: "The behaviour needs your approval again",
        detail: "Finance was brought in, so contract v1 was superseded",
        action: act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true }),
      }),
    });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(
      await screen.findByText(
        "Finance was brought in, so contract v1 was superseded. Approve again to build the next version.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText("You approved the behaviour")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve the behaviour" }));
    await vi.waitFor(() => {
      expect(world.superseded).toBe(false);
    });
  });

  it("lets the requirement owner approve, pinned to the fingerprint", async () => {
    const world = serveCr({ stage: "decided" });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText(/Under it, DL-4471 pays/)).toHaveTextContent(
      "Under it, DL-4471 pays 8% × $225,000 = $18,000, flagged amended after close.",
    );
    expect(screen.getByText(/fingerprint a41b77c/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "The decisions it's built from" }));
    expect(screen.getByText("Reused · D-0142")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve the behaviour" }));
    expect(await screen.findByText("You approved the behaviour")).toBeInTheDocument();
    // Reading B pays exactly what the behaviour does: it's marked, not by colour alone.
    const approved = within(
      screen.getByRole("table", { name: "What each reading pays" }),
    ).getByText("Approved");
    expect(approved.closest("tr")).toHaveTextContent(/^B · Re-based on the amendment/);
    expect(world.stage).toBe("approved");
  });

  it("has no figure while a decision was answered in words, and holds Approve with why", async () => {
    serveCr({ stage: "decided", unpriced: true });
    at(SIMULATE);
    renderApp(<CrPage />);
    const why = "Not priced yet: D2 was answered in words, and the engine has no rule for it";
    expect(await screen.findAllByText(why)).toHaveLength(2); // the card, and beside Approve
    expect(screen.queryByText(/Under it, DL-4471 pays/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
  });

  it("says why when approving answers 409 because a decision became unpriced", async () => {
    const world = serveCr({ stage: "decided" });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const approve = await screen.findByRole("button", { name: "Approve the behaviour" });
    world.unpriced = true;
    await user.click(approve);
    expect(
      await screen.findByText(
        /examples aren't priced any more; approve from PROTOLAB's simulation\. It wasn't approved/,
      ),
    ).toBeInTheDocument();
    expect(await screen.findAllByText(/^Not priced yet: D2/)).toHaveLength(2);
    expect(world.stage).toBe("decided");
  });

  it("says why when the API refuses the approval (403)", async () => {
    serveCr({ stage: "decided" });
    server.use(
      http.post("/api/crs/:id/behaviour/approval", () =>
        HttpResponse.json({ detail: "You aren't the requirement owner." }, { status: 403 }),
      ),
    );
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Approve the behaviour" }));
    expect(
      await screen.findByText(/Only the requirement owner approves the behaviour/),
    ).toBeInTheDocument();
  });

  it("shows anyone else who approves; Finance's expense view waits for its data", async () => {
    serveCr({ stage: "decided", user: "tomas.ferreira" });
    at(SIMULATE);
    renderApp(<CrPage />, {
      user: "tomas.ferreira",
      role: "editor",
    });
    expect(await screen.findByText("What it does to commission expense")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve the behaviour" })).not.toBeInTheDocument();
  });

  it("has no readings while a blocking decision is open", async () => {
    serveCr({ stage: "awaiting" });
    at(SIMULATE);
    renderApp(<CrPage />);
    expect(await screen.findByText("No readings yet")).toBeInTheDocument();
    expect(screen.getByText(/4 of 5 decisions are in/)).toBeInTheDocument();
  });

  it("runs the cases through the engine, and a threshold what-if asks it again", async () => {
    const world = serveCr({ stage: "decided" });
    at(`${SIMULATE}&cases=boundary`);
    renderApp(<CrPage />);
    const table = await screen.findByRole("table", { name: "boundary cases" });
    // BD-100 pays $20,000 either way; BD-101's accelerator pays $20,300 against today's $20,200.
    expect(await within(table).findByText("$20,300")).toBeInTheDocument();
    expect(within(table).getByText("$20,200 · differs")).toBeInTheDocument();
    expect(within(table).getAllByText("Same")).toHaveLength(1);
    const slider = screen.getByRole("slider", { name: "Accelerator starts above" });
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    expect(
      await screen.findByText(/You're trying values the decision didn't approve/),
    ).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "With your thresholds" })).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(world.simulations.at(-1)?.runs[0]?.rules.threshold_bp).toBe(10_500);
    });
  });

  it("labels today's figure as modelled, and names its source once a plugin has read it", async () => {
    serveCr({ stage: "decided", todayRead: true });
    at(SIMULATE);
    renderApp(<CrPage />);
    const table = await screen.findByRole("table", { name: "normal cases" });
    expect(
      within(table).getByRole("columnheader", { name: "Today (as modelled)" }),
    ).toBeInTheDocument();
    expect(await within(table).findByText("read from the comp model")).toBeInTheDocument();
    expect(screen.queryByText(/Anaplan/)).not.toBeInTheDocument();
  });

  it("switches the kind of case through the URL", async () => {
    serveCr({ stage: "decided" });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("radio", { name: "Exception" }));
    expect(nav.replace).toHaveBeenCalledWith("/requests/?cr=CR-1042&tab=simulate&cases=exception", {
      scroll: false,
    });
  });

  it("keeps Approve waiting when the engine's run fails, and re-runs it", async () => {
    const world = serveCr({ stage: "decided", failSimulation: true });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText("The engine run didn't finish")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
    expect(screen.getByText("Approve waits for a fresh engine run")).toBeInTheDocument();
    expect(screen.getByText("Stale · 10:31:02")).toBeInTheDocument();
    world.failSimulation = false;
    await user.click(screen.getByRole("button", { name: "Re-run the engine" }));
    await vi.waitFor(() => {
      expect(screen.queryByText("The engine run didn't finish")).not.toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Approve the behaviour" })).toBeEnabled();
  });
});
