import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { CodeCompare, type CodeRun } from "./code-compare";

const RUNS: CodeRun[] = [
  {
    label: "Run 1 · sets the figures",
    today: "def f(): return 0",
    after: "def f(): return p",
    hash: "c91f3a0e7b",
  },
  { label: "Run 2", today: "def g(): return 0", after: "def g(): return q", hash: "5e07b4d11a" },
];

function Picked() {
  const [run, setRun] = useState(0);
  return <CodeCompare system="ERPNext" runs={RUNS} run={run} onRun={setRun} />;
}

describe("the code compare", () => {
  it("shows each run's generated code as one diff, today against after, in one pane", async () => {
    const user = userEvent.setup();
    render(<Picked />);
    expect(screen.queryByRole("region", { name: /Cited source/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    const diff = screen.getByRole("region", {
      name: "Generated function for ERPNext, today against after",
    });
    expect(within(diff).getByText("Removed:").parentElement).toHaveTextContent("def f(): return 0");
    expect(within(diff).getByText("Added:").parentElement).toHaveTextContent("def f(): return p");
    expect(within(diff).getByText("Removed:").closest(".flex")).toHaveClass("bg-danger-tint");
    expect(screen.getByText("c91f3a0")).toBeInTheDocument();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Run, for ERPNext's sandbox code" }),
      "1",
    );
    expect(within(diff).getByText("Removed:").parentElement).toHaveTextContent("def g(): return 0");
    expect(within(diff).getByText("Added:").parentElement).toHaveTextContent("def g(): return q");
    expect(screen.getByText("5e07b4d")).toBeInTheDocument();
  });
});
