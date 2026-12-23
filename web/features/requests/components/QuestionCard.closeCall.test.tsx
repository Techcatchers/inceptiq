// For you's question card on a close call between PROTOLAB's two runs (ADR 0012 §12.8):
// the split strip, each run's reading with the
// sandbox's figure, "Neither: say how" and the footer's link to Simulate. Any other question renders
// as before.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { renderApp } from "@/test/render";
import { CLOSE_CALL } from "@/test/close-call";
import { d4, SOFIA } from "@/test/cr1042";
import { Question } from "../schemas";
import { QuestionCard } from "./QuestionCard";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

describe("the close-call question card", () => {
  it("frames the question as a close call between the two runs", async () => {
    serveCr();
    const user = userEvent.setup();
    renderApp(<QuestionCard question={Question.parse(CLOSE_CALL)} crId="CR-1042" owner={SOFIA} />);
    expect(
      await screen.findByText("A close call between PROTOLAB's two runs."),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Their figures differ and no score settles it, so you decide. Figures are from the sandbox.",
      ),
    ).toBeInTheDocument();
    const run1 = screen.getByRole("radio", { name: /^Run 1's reading/ });
    const row = run1.closest("label") ?? document.body;
    expect(within(row).getByText(CLOSE_CALL.options[0]?.text ?? "")).toBeInTheDocument();
    expect(
      within(row).getByText(
        "2 of 8 cases change · Payout $19,200.00 on S3 · today $1,800.00 on S5",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /^Run 2's reading/ })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /^Neither: say how/ })).toBeInTheDocument();
    expect(
      screen.getByText("PROTOLAB runs again with your answer as a decision."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: /^Other/ })).not.toBeInTheDocument();
    // The footer: whose it is, and both runs' scores for its system on Simulate's Evaluation.
    expect(await screen.findByText(/Asked you, the requester/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Simulate" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1042&tab=simulate&view=evaluation#e-erpnext",
    );
    expect(screen.queryByText(/Ask a department/)).not.toBeInTheDocument();
    // Why it matters names the sandbox, not the engine.
    await user.click(screen.getByRole("button", { name: /Why it matters/ }));
    expect(await screen.findByText(CLOSE_CALL.why)).toBeInTheDocument();
    expect(screen.queryByText(/Figures come from the engine/)).not.toBeInTheDocument();
    // Answer is the one primary; a run's reading is the normal answer of its option.
    expect(screen.getAllByRole("button", { name: "Send answer" })).toHaveLength(1);
  });

  it("leaves every other question as it was", async () => {
    serveCr();
    renderApp(
      <QuestionCard
        question={Question.parse({ ...d4(null), department: null, can_ask_department: true })}
        crId="CR-1042"
        owner={SOFIA}
      />,
    );
    // The requester's footer keeps its picker, once the page knows who is looking.
    expect(
      await screen.findByRole("button", { name: "Ask a department or person" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /^Other/ })).toBeInTheDocument();
    expect(screen.getByText("Write the rule in your own words.")).toBeInTheDocument();
    expect(
      screen.getByRole("radio", { name: /^An accelerator: 1\.5× the rate above 100% of quota/ }),
    ).toBeInTheDocument();
    expect(screen.queryByText("A close call between PROTOLAB's two runs.")).not.toBeInTheDocument();
    expect(screen.queryByText(/Neither: say how/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Asked you, the requester/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Simulate" })).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: /Why it matters/ }));
    expect(await screen.findByText(/Figures come from the engine\./)).toBeInTheDocument();
  });
});
