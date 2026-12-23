// The call dialog: an admin opens a call from an open step to what it was given and what
// it returned, rendered by its purpose, with its states; focus stays inside and returns on close.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { NOW, type Scene } from "@/test/timeline-scenes";
import { CrPage } from "./CrPage";
import { must } from "@/test/timeline-build";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

async function openCall(o: {
  step: RegExp;
  call: string;
  scene?: Scene;
  callFails?: boolean;
  /** Which of the calls by that name: the last, for the second logic call. */
  last?: boolean;
}) {
  serveCr({ timeline: o.scene ?? "failed", user: "sofia.lindqvist", callFails: o.callFails });
  at("/requests/?cr=CR-1042&tab=timeline");
  renderApp(<CrPage />, { user: "sofia.lindqvist", role: "admin" });
  const user = userEvent.setup();
  await screen.findByRole("heading", { name: "Events" });
  const more = screen.queryByRole("button", { name: /earlier events/ });
  if (more) await user.click(more);
  await user.click(screen.getByRole("button", { name: o.step }));
  const all = screen.getAllByRole("button", { name: `${o.call}: view input and output` });
  const trigger = o.last ? all.at(-1) : all[0];
  await user.click(must(trigger));
  const dialog = await screen.findByRole("dialog", { name: o.call });
  return { dialog, user, trigger: must(trigger) };
}

const SIM = /^PROTOLAB simulated · 13 minutes/;

describe("a call's input and output", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(NOW));
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows a frame's call line, what it was given by reference, and its params, outputs and scenarios", async () => {
    const { dialog } = await openCall({ step: SIM, call: "Run 1 · frame, crosscheck" });
    expect(
      await within(dialog).findByRole("heading", { name: "What it was given" }),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/1 try · answered/)).toBeInTheDocument();
    expect(
      within(dialog).getByText(/tokens in · 6,200 out · est\. \$0\.31 · prompt/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByRole("table", { name: "The params it was given" }),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/pricing_rule\.py:412$/)).toBeInTheDocument();
    expect(within(dialog).getByText("24 records")).toBeInTheDocument();
    expect(within(dialog).getByText("credits.py lines 41–44")).toBeInTheDocument();
    expect(within(dialog).getByText("decision D4")).toBeInTheDocument();
    // The decisions the frame bound to params: label, param and value; the owner's replies; the frame.
    const bound = within(dialog).getByRole("heading", { name: "Decisions" }).parentElement;
    expect(bound?.textContent).toBe("DecisionsD4commission_rate0.08");
    expect(within(dialog).getByText("2 replies from the owner")).toBeInTheDocument();
    expect(within(dialog).getByText("Read SIM-0053's frame")).toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: "What it returned" })).toBeInTheDocument();
    expect(within(dialog).getByRole("table", { name: "The frame's params" })).toBeInTheDocument();
    expect(within(dialog).getByText("payout (USD)")).toBeInTheDocument();
    expect(within(dialog).getByText("A closed deal with no credit")).toBeInTheDocument();
  });

  it("says a re-derivation read the signed contract's frame, and hides records it had none of", async () => {
    const { dialog } = await openCall({ step: SIM, call: "Run 1 · logic, workhorse", last: true });
    expect(
      await within(dialog).findByText("Read SIM-0052's frame (the signed contract)"),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole("heading", { name: "Records" })).toBeNull();
  });

  it("shows a run's program, its today and after, its draft as a diff and its cites", async () => {
    const { dialog } = await openCall({ step: SIM, call: "Run 1 · logic, workhorse" });
    expect(await within(dialog).findByText("Program")).toBeInTheDocument();
    expect(
      within(dialog).getByText(/net = record\['amount'\] - record\['credits'\]/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText("Pays commission on the amount net of credits"),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/item_details\.net_of_credits = True/)).toBeInTheDocument();
    expect(
      within(dialog).getByText("erpnext/accounts/doctype/pricing_rule/pricing_rule.py"),
    ).toBeInTheDocument();
  });

  it("shows an evaluation order's scores and reasons, and the cases a run wrote", async () => {
    const evaluation = await openCall({ step: SIM, call: "Evaluation, evaluator" });
    expect(
      await within(evaluation.dialog).findByRole("table", { name: "Scores for ERPNext fork" }),
    ).toBeInTheDocument();
    expect(within(evaluation.dialog).getByText("Overall: a")).toBeInTheDocument();
    expect(
      within(evaluation.dialog).getByText("Both runs net the credit before the rate."),
    ).toBeInTheDocument();
  });

  it("shows the cases a run wrote, and that the router tried it three times", async () => {
    const { dialog } = await openCall({ step: SIM, call: "Run 2 · cases, crosscheck" });
    expect(await within(dialog).findByText(/3 tries · answered/)).toBeInTheDocument();
    expect(within(dialog).getByText("A deal with a credit after the payout")).toBeInTheDocument();
  });

  it("says a refused reply kept nothing, and lists each reply's problem by position, repeats included", async () => {
    const warn = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const { dialog } = await openCall({ step: SIM, call: "Run 1 · frame, workhorse" });
    expect(
      await within(dialog).findByText("Its reply was refused, so nothing was kept."),
    ).toBeInTheDocument();
    const why = within(dialog).getByRole("heading", { name: "Why its replies were refused" });
    const items = within(must(why.parentElement)).getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual([
      "Reply 1 · asked againThe param rounding cites no line of the slice.",
      "Reply 2 · the last replyThe param rounding cites no line of the slice.",
    ]);
    expect(within(dialog).getByText(/reply refused · 2 replies refused/)).toBeInTheDocument();
    // No duplicate-key warning from React.
    expect(warn.mock.calls.flat().join(" ")).not.toMatch(/same key/);
    warn.mockRestore();
  });

  it("says a failed call returned nothing, and why it stopped", async () => {
    const { dialog } = await openCall({
      step: /^PROTOLAB didn't finish/,
      call: "Run 1 · logic, workhorse",
    });
    expect(
      await within(dialog).findByText(/the model service refused INCEPTIQ's sign-in/),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/Nothing came back/)).toBeInTheDocument();
  });

  it("shows LOGIQ's questions and findings, and the title it named", async () => {
    const read = await openCall({
      step: /^LOGIQ read the request/,
      call: "Read the request, workhorse",
    });
    expect(await within(read.dialog).findByText(/before or after credits/)).toBeInTheDocument();
    // LOGIQ's calls carry no decisions or records: those sections don't show.
    expect(within(read.dialog).queryByRole("heading", { name: "Decisions" })).toBeNull();
    expect(within(read.dialog).queryByRole("heading", { name: "Records" })).toBeNull();
    expect(within(read.dialog).getByText("1 reply from the owner")).toBeInTheDocument();
    expect(
      within(read.dialog).getByText("Commission is 8% of the deal net of credits."),
    ).toBeInTheDocument();
  });

  it("shows the areas LOGIQ linked, and says when a call's input and output weren't stored", async () => {
    const link = await openCall({
      step: /^LOGIQ read the code/,
      scene: "waits",
      call: "Linked your words to the code, fast",
    });
    expect(await within(link.dialog).findByText("Pricing rules")).toBeInTheDocument();
    // LOGIQ's refusals list as PROTOLAB's do.
    expect(within(link.dialog).getByText("Why its replies were refused")).toBeInTheDocument();
    expect(
      within(link.dialog).getByText(
        "The area Pricing rules names no function the code index holds.",
      ),
    ).toBeInTheDocument();
    expect(within(link.dialog).getByText(/answered · 1 reply refused/)).toBeInTheDocument();
    await link.user.keyboard("{Escape}");
    await link.user.click(
      screen.getByRole("button", { name: /^LOGIQ linked your words to the code/ }),
    );
    const [old] = screen
      .getAllByRole("button", {
        name: "Linked your words to the code, fast: view input and output",
      })
      .slice(-1);
    await link.user.click(must(old));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findAllByText("Not recorded for runs before 25 Nov.")).toHaveLength(
      1,
    );
    expect(within(dialog).getByText(/time not recorded/)).toBeInTheDocument();
  });

  it("closes on Escape and returns focus to the call's name", async () => {
    const { user, trigger } = await openCall({ step: SIM, call: "Run 1 · frame, crosscheck" });
    await user.keyboard("{Escape}");
    // React Aria restores focus once the dialog has gone.
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(trigger).toHaveFocus();
    });
  });

  it("says when a call didn't load, with a retry", async () => {
    const { dialog } = await openCall({
      step: SIM,
      call: "Run 1 · frame, crosscheck",
      callFails: true,
    });
    expect(await within(dialog).findByText("This call didn't load")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
