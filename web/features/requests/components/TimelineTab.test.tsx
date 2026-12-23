// The Timeline, against its scenes on MSW
// (test/timeline-scenes.ts): everyone sees the stages and the steps with their times; an admin also
// sees the costs and opens a step to its models and calls; an untimed step draws no call.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Scene } from "@/test/timeline-scenes";
import { NOW } from "@/test/timeline-scenes";
import { PEOPLE } from "@/test/fixtures";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";
import { must } from "@/test/timeline-build";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const ADMIN = "sofia.lindqvist";
const EDITOR = "lena.brandt";
const text = (el: Element | null | undefined) => el?.textContent.replace(/\s/g, " ") ?? "";

async function openTimeline(timeline: Scene | "fail", user = ADMIN) {
  serveCr({ timeline, user });
  at("/requests/?cr=CR-1042&tab=timeline");
  renderApp(<CrPage />, { user, role: PEOPLE.find((p) => p.login === user)?.app_role });
  return timeline === "fail"
    ? screen.findByText("The timeline didn't load")
    : screen.findByRole("heading", { name: "Events" });
}

const events = () => screen.getByRole("list", { name: "Events, newest first" });

describe("the Timeline", () => {
  // Only Date is faked, so the queries and clicks run on real timers.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(NOW));
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("totals where the time went for an admin, the cost included", async () => {
    await openTimeline("failed");
    // Each duration twice: as shown, and in words for screen readers.
    expect(text(screen.getByText("Open for").closest("dl"))).toBe(
      "Open for8 h 29 min8 hours 29 minutesModel work26 min 41 s26 minutes 41 secondsWaiting on people8 h 2 min8 hours 2 minutesEst. model cost$4.46 at list prices",
    );
    expect(screen.getByText(/INCEPTIQ's own work between calls/)).toBeInTheDocument();
  });

  it("says Took once the clock stopped (approved for development), not Open for", async () => {
    serveCr({ timeline: "closed", user: ADMIN });
    at("/requests/?cr=CR-1042&tab=timeline");
    renderApp(<CrPage />, { user: ADMIN, role: "admin" });
    await screen.findByRole("heading", { name: "Events" });
    expect(screen.getByText("Took")).toBeInTheDocument();
    expect(screen.queryByText("Open for")).toBeNull();
    // The closing stage has its status and relative time, and no time of its own.
    const [, closing] = within(events()).getAllByRole("listitem");
    expect(text(closing)).toMatch(/^15 hours ago/);
    expect(text(closing)).toContain("Approved for development");
    expect(text(closing)).not.toMatch(/so far|\d+ h \d+ min|\d+ min/);
  });

  it("shows a repeated relative time once, keeping it for screen readers and on hover", async () => {
    await openTimeline("failed");
    const times = within(events()).getAllByText("8 hours ago", { selector: "time" });
    expect(times.length).toBeGreaterThan(1);
    expect(times[0]).not.toHaveClass("sr-only");
    expect(times.slice(1).every((t) => t.classList.contains("sr-only"))).toBe(true);
    expect(times[0]).toHaveAttribute("title", "24 Nov 2026, 22:14");
  });

  it("gives each stage its time, its wait and its mark, and each step its time and cost", async () => {
    await openTimeline("failed");
    const [step, review] = within(events()).getAllByRole("listitem");
    expect(text(review)).toMatch(
      /In business review.*waiting on someone to try again.*8 h 5 min.*so far/,
    );
    expect(
      within(must(review)).getByRole("img", { name: "Waiting on people" }),
    ).toBeInTheDocument();
    expect(review).toHaveClass("bg-surface");
    const button = within(must(step)).getByRole("button", { name: /^PROTOLAB didn't finish/ });
    expect(button).toHaveAccessibleName(
      "PROTOLAB didn't finish · 11 minutes 34 seconds · est. $1.68",
    );
    expect(text(step)).toContain(
      "Stopped: the model service refused INCEPTIQ's sign-in, so its last 3 calls failed. Check the model credentials, then Try again.",
    );
    expect(screen.getByText("1 reply refused, the run went on")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show 7 earlier events" })).toBeInTheDocument();
  });

  it("opens a step to its models and its calls on the step's clock, announcing it", async () => {
    await openTimeline("failed");
    const user = userEvent.setup();
    const button = screen.getByRole("button", { name: /^PROTOLAB didn't finish/ });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const table = screen.getByRole("table", { name: "Models for PROTOLAB didn't finish" });
    expect(within(table).getAllByRole("row").map(text).slice(1)).toEqual([
      "workhorse3 calls · 1 refused · 2 failed2 min 45 s2 minutes 45 seconds40,00020,000$0.59",
      "crosscheck2 calls · 1 failed8 min 56 s8 minutes 56 seconds40,00020,000$1.09",
    ]);
    const calls = screen.getByRole("list", { name: "Calls for PROTOLAB didn't finish" });
    expect(within(calls).getAllByRole("listitem").map(text)).toEqual([
      expect.stringMatching(/^Run 1 · frameworkhorse.*2 min 38 s.*, refused$/),
      expect.stringMatching(/^Run 1 · framecrosscheck.*8 min 49 s/),
      expect.stringMatching(/^Run 1 · logicworkhorse.*6 s.*, failed$/),
      expect.stringMatching(/^Run 1 · logicworkhorse.*6 s.*, failed$/),
      expect.stringMatching(/^Run 2 · casescrosscheck.*6 s.*, failed$/),
    ]);
    expect(
      within(calls).getByRole("button", {
        name: "Run 1 · frame, crosscheck: view input and output",
      }),
    ).toBeInTheDocument();
  });

  it("shows an untimed step's total alone: each model's time not recorded, and no call drawn", async () => {
    await openTimeline("waits");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /earlier events/ }));
    const untimed = screen.getByRole("button", {
      name: /^PROTOLAB simulated · 27 minutes 13 seconds/,
    });
    await user.click(untimed);
    const table = screen.getByRole("table", { name: "Models for PROTOLAB simulated" });
    expect(within(table).getAllByText("not recorded")).toHaveLength(3);
    const item = must(untimed.closest("li"));
    expect(within(item).queryByRole("list", { name: /^Calls for/ })).toBeNull();
    expect(within(item).queryByText(/on the step's own clock/)).toBeNull();
    expect(text(item)).toContain(
      "Each call's own end wasn't recorded for this step, so only its total time shows: 27 min 13 s",
    );
    expect(screen.getByText(/Steps whose calls weren't timed one by one/)).toBeInTheDocument();
  });

  it("shows a running simulation, never as queued, with no models or calls until it finishes", async () => {
    await openTimeline("running");
    const [first] = within(events()).getAllByRole("listitem");
    expect(text(first)).toContain(
      "PROTOLAB is simulating · 10 min 13 s10 minutes 13 seconds so far",
    );
    expect(text(first)).toContain("Running · any calls are recorded when it finishes");
    expect(text(first)).not.toMatch(/queued|no model called/i);
    expect(within(must(first)).queryByRole("table")).toBeNull();
    expect(within(must(first)).queryByRole("button")).toBeNull();
  });

  it("lists the runs' calls while the evaluator scores, and opens them", async () => {
    await openTimeline("evaluating");
    const user = userEvent.setup();
    const [first] = within(events()).getAllByRole("listitem");
    expect(text(first)).toContain(
      "Evaluating which run to pick · the evaluator's calls are recorded when it finishes",
    );
    await user.click(within(must(first)).getByRole("button", { name: /^PROTOLAB is simulating/ }));
    const calls = screen.getByRole("list", { name: "Calls for PROTOLAB is simulating" });
    expect(within(calls).getAllByRole("listitem")).toHaveLength(3);
    expect(
      within(calls).getByRole("button", {
        name: "Run 2 · cases, crosscheck: view input and output",
      }),
    ).toBeInTheDocument();
  });

  it.each(["lena.brandt", "marcus.delaney"])(
    "shows %s (not an admin) every step and its time, and no cost or calls",
    async (login) => {
      await openTimeline("failed", login);
      expect(screen.getByText(/^PROTOLAB didn't finish/)).toBeInTheDocument();
      expect(
        screen.getByText(/Sofia Lindqvist, who raised it, can try again from the stage bar/),
      ).toBeInTheDocument();
      expect(screen.getByText(/^Open for/)).toBeInTheDocument();
      const page = document.body.textContent;
      expect(page).not.toMatch(/\$|est\.|model cost|list prices/i);
      expect(screen.queryByRole("button", { name: /PROTOLAB|view input/ })).toBeNull();
    },
  );

  it("says when nothing has happened yet", async () => {
    await openTimeline("empty");
    expect(screen.getByText("Nothing has happened on this request yet.")).toBeInTheDocument();
  });

  it("says when the timeline didn't load, with a retry", async () => {
    await openTimeline("fail", EDITOR);
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
