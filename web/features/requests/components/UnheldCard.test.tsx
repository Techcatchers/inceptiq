// For you's card for a simulation that didn't hold (screen 9): the API's counts in words, Run again
// pointed at the top, a link to Simulate, and no button.
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/render";
import { UnheldCard } from "./UnheldCard";

const CARD = {
  kind: "unheld" as const,
  simulation_id: "SIM-0027",
  at: new Date(Date.now() - 3 * 3_600_000).toISOString(),
  reason: "too_few_runs" as const,
  finished: 1,
  runs: 3,
};

describe("UnheldCard", () => {
  it("says how many runs finished and where Run again is, with no button", () => {
    renderApp(<UnheldCard card={CARD} crId="CR-1061" focus />);
    expect(screen.getByText("The simulation didn't hold")).toBeInTheDocument();
    expect(
      screen.getByText(/Only 1 of PROTOLAB's 3 runs finished, so there's nothing to approve yet\./),
    ).toHaveTextContent("Run again is at the top of the page.");
    expect(screen.getByRole("link", { name: "See why on Simulate" })).toHaveAttribute(
      "href",
      expect.stringContaining("tab=simulate"),
    );
    expect(screen.getByText("SIM-0027")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("says why when the runs finished but none agreed", () => {
    renderApp(
      <UnheldCard
        card={{ ...CARD, reason: "no_agreement", finished: 3 }}
        crId="CR-1061"
        focus={false}
      />,
    );
    expect(screen.getByText(/no case had two of them agree/)).toBeInTheDocument();
  });
});
