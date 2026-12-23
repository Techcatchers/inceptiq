import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { formatFigure } from "@/lib/numbers";
import { simulation, simWorld } from "@/test/simulate-api";
import { figures } from "../helpers";
import { CrSimulation } from "../schemas";
import { runFigures } from "../two-runs";
import type { Shown } from "../helpers";
import { FigureList } from "./FigureList";

const figureList = (shown: Shown[]) => <FigureList shown={shown} />;

const LONG = "791.4933282548091068274123968";

describe("FigureList", () => {
  it("shows a 28-digit figure rounded, the exact value to screen readers and on hover, no tab stop", async () => {
    render(<div>{figureList([{ system: null, ...formatFigure(LONG, "units") }])}</div>);
    const figure = screen.getByText("791.49 units");
    // Read as text, once: the tooltip is hidden from screen readers.
    expect(figure).toHaveTextContent(`791.49 units, exactly ${LONG} units`);
    await userEvent.tab();
    expect(document.body).toHaveFocus();
    // React Aria opens a tooltip on hover once the pointer is the modality: a click first.
    await userEvent.click(document.body);
    await userEvent.hover(figure);
    const tip = await screen.findByRole("tooltip");
    expect(tip).toHaveTextContent(`${LONG} units`);
    expect(tip.firstElementChild).toHaveAttribute("aria-hidden", "true");
  });

  it("shows Python's scientific zero as 0, with nothing more to see and no tab stop", async () => {
    const { container } = render(
      <div>{figureList([{ system: "ERPNext", ...formatFigure("0E-26", "units") }])}</div>,
    );
    expect(container).toHaveTextContent("ERPNext 0 units");
    expect(container).not.toHaveTextContent("0E-26");
    await userEvent.tab();
    expect(document.body).toHaveFocus();
  });
});

/** CR-1063's SIM-0048 shape on CR-1061's two-run row: an intermediate decimal declared first, then
 * the rounded result as an int, the same on both runs (none differ). */
function safetyStock() {
  const sim = CrSimulation.parse(simulation(simWorld({ twoRun: "ok" })));
  const out = (std: string, stock: number) => ({
    std_dev_demand_during_lt: std,
    safety_stock_units: stock,
  });
  return {
    ...sim,
    outputs: [
      { name: "std_dev_demand_during_lt", type: "decimal" as const, unit: "units" },
      { name: "safety_stock_units", type: "int" as const, unit: "units" },
    ],
    cells: sim.cells.map((c) => ({
      ...c,
      differs: [],
      dissent: [],
      as_is: out("0E-26", 0),
      to_be: out("492950.3048152948304829184756", 1523217),
    })),
  };
}

describe("a row with two outputs, none differing", () => {
  it("shows both, each named, in declared order, the result after the intermediate", () => {
    const sim = safetyStock();
    const f = figures(sim, sim.cells, "S1");
    const { container } = render(
      <table>
        <tbody>
          <tr>
            <td data-testid="today">{figureList(f.today)}</td>
            <td data-testid="after">{figureList(f.after)}</td>
          </tr>
        </tbody>
      </table>,
    );
    const lines = (id: string) =>
      [...screen.getByTestId(id).children].map((l) => l.textContent.split(", exactly")[0]);
    expect(lines("today")).toEqual([
      "Std dev demand during lt 0 units",
      "Safety stock units 0 units",
    ]);
    expect(lines("after")).toEqual([
      "Std dev demand during lt 492,950.3 units",
      "Safety stock units 1,523,217 units",
    ]);
    expect(container).not.toHaveTextContent("0E-26");
    const cell = sim.cells.find((c) => c.scenario === "S1");
    if (!cell) throw new Error("cell");
    expect(runFigures(sim, cell, 2).map((r) => `${r.label} ${r.text}`)).toEqual([
      "Std dev demand during lt 492,950.3 units",
      "Safety stock units 1,523,217 units",
    ]);
  });
});
