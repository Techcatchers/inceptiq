import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { contract, contractWorld } from "@/test/contract-api";
import { Contract } from "../schemas";
import { PicksCard } from "./PicksCard";

const twoRun = () => Contract.parse(contract(contractWorld({ twoRun: true })));

describe("How the figures were chosen", () => {
  it("lists each system's run, how it was chosen and why, by alias only", () => {
    render(<PicksCard contract={twoRun()} />);
    const runs = screen.getByRole("list", { name: "The runs" });
    expect(runs).toHaveTextContent("Run 2crosscheck· picked for ERPNext");
    expect(runs).toHaveTextContent("Run 1workhorse· picked for nothing");
    for (const name of ["Claude", "Gemini", "Opus", "Sonnet"])
      expect(runs).not.toHaveTextContent(name);
    const table = screen.getByRole("table", { name: /how it was chosen/ });
    const erp = within(table).getByRole("row", { name: /^ERPNext/ });
    expect(erp).toHaveTextContent("Runs differed · the evaluator");
    expect(erp).toHaveTextContent("scored 11.5 to 7, of 12");
  });

  it("says which close call was left out, from the API's left_out", () => {
    render(<PicksCard contract={twoRun()} />);
    expect(screen.getByRole("row", { name: /^IQ Revenue Plan/ })).toHaveTextContent(
      "Close call: the runs read it differently and nobody chose",
    );
    expect(screen.getByText(/^IQ Revenue Plan: a close call nobody chose/)).toBeInTheDocument();
  });

  it("names who chose an answered close call, and drops the note with no close call", () => {
    const base = twoRun();
    const answered = {
      ...base,
      picks: base.picks.map((p) =>
        p.system === "ana"
          ? {
              ...p,
              run: 2,
              by: "answer" as const,
              left_out: false,
              answered_by: { id: "p", display_name: "Mei Tanaka" },
            }
          : p,
      ),
    };
    const { unmount } = render(<PicksCard contract={answered} />);
    expect(screen.getByRole("row", { name: /^IQ Revenue Plan/ })).toHaveTextContent(
      "Close call · Mei Tanaka chose · D3",
    );
    expect(screen.getByText(/a close call's cases would be left out/)).toBeInTheDocument();
    unmount();
    render(
      <PicksCard contract={{ ...base, picks: base.picks.filter((p) => p.system === "erp") }} />,
    );
    expect(screen.queryByText(/close call/i)).not.toBeInTheDocument();
  });
});
