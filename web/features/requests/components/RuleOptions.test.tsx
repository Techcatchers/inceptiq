// A LOGIQ question's options (0.12.0): with no engine figure, each says in LOGIQ's
// words what picking it means, never "No figure for this one"; an older option with no words shows
// its answer alone.
import { screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { renderApp } from "@/test/render";
import { d4, SOFIA } from "@/test/cr1042";
import { Question } from "../schemas";
import { QuestionCard } from "./QuestionCard";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const ALONGSIDE = "The pseudocode sits beside each system's own assertion, so both are kept.";

describe("a question's options", () => {
  it("say what picking each one means, and never that there's no figure", async () => {
    serveCr();
    const base = d4(null);
    const [first, second] = base.options;
    const question = Question.parse({
      ...base,
      options: [
        { ...first, text: "Alongside today's assertions", consequence: null, detail: ALONGSIDE },
        { ...second, text: "Instead of them", consequence: null, detail: null },
      ],
    });
    renderApp(<QuestionCard question={question} crId="CR-1042" owner={SOFIA} />);
    const row = (await screen.findByRole("radio", { name: /^Alongside today's/ })).closest("label");
    expect(within(row ?? document.body).getByText(ALONGSIDE)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /^Instead of them$/ })).toBeInTheDocument();
    expect(screen.queryByText(/No figure for this one/)).not.toBeInTheDocument();
  });
});
