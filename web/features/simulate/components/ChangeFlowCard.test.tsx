// How the change flows' own states, on the card alone: nothing to show yet (an old simulation), and a
// system PROTOLAB didn't describe in words, before the API sends a code path (the switch hides).
import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/render";
import { ChangeFlowCard, type ChangeFlowProps } from "./ChangeFlowCard";

const props = (over: Partial<ChangeFlowProps>): ChangeFlowProps => ({
  rule: [],
  paths: [],
  trace: [],
  roles: new Map(),
  scenarios: [],
  tags: { open: { href: "/", label: "Open" }, notes: new Map(), params: [], scenarios: [] },
  run: "run 1",
  url: { params: new URLSearchParams(), set: vi.fn() },
  draftAction: () => null,
  ...over,
});

describe("the change flow card's states", () => {
  it("says what will show for a run that carries neither the rule nor the code path", () => {
    renderApp(
      <ChangeFlowCard
        {...props({ rule: [{ id: "erp", label: "ERPNext", roles: [], today: [], after: [] }] })}
      />,
    );
    expect(screen.getByText("Nothing to show yet")).toBeInTheDocument();
    expect(
      screen.getByText("The rule and the code path show here once PROTOLAB's run carries them."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
  });

  it("shows The rule alone with no code path, and says when a system has no lines", () => {
    renderApp(
      <ChangeFlowCard
        {...props({
          rule: [
            {
              id: "erp",
              label: "ERPNext",
              roles: ["change_target"],
              today: [{ text: "Applies the rule." }],
              after: [],
            },
            { id: "ana", label: "IQ Revenue Plan", roles: ["consumer"], today: [], after: [] },
          ],
        })}
      />,
    );
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "IQ Revenue Plan" })).toBeInTheDocument();
    expect(screen.getByText("Consumer · must match")).toBeInTheDocument();
    expect(
      screen.getAllByText(
        "PROTOLAB didn't describe this system's logic in words. The code path and the trace still show it.",
      ),
    ).toHaveLength(3);
    expect(
      screen.getByText(/In run 1's words for the code it ran in ERPNext and IQ Revenue Plan\.$/),
    ).toBeInTheDocument();
  });
});
