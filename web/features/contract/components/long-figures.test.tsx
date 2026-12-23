// CR-1063's review: wherever the Contract compares figures, two that round alike while they
// differ never read the same. The Evidence card always shows exact values (the business signs
// against them); the Left out card's runs and the inherited row's signed and asserted figures read
// exact only where they'd otherwise read alike.
import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { contract, contractWorld, simulation } from "@/test/contract-api";
import { ContractContext, type ContractView } from "../context";
import { Contract, CrSimulation } from "../schemas";
import { EvidenceCard } from "./EvidenceCard";
import { InheritsRow } from "./InheritsRow";
import { LeftOutCard } from "./LeftOutCard";

const NEAR = "791.4933282548091068274123968";
const OTHER = "791.4911111111111111111111111";
type Outputs = Record<string, boolean | number | string | null> | null | undefined;
/** Every output of a figure set to `v`. */
const all = <T extends Outputs>(o: T, v: string): T =>
  (o && Object.fromEntries(Object.keys(o).map((k) => [k, v]))) as T;

function view(over: Parameters<typeof contractWorld>[0], params = ""): ContractView {
  const w = contractWorld(over);
  const c = Contract.parse(contract(w));
  const units = { outputs: c.outputs?.map((o) => ({ ...o, unit: "units" })) };
  const s = CrSimulation.parse(simulation(w));
  return {
    id: "CR-1061",
    contract: { ...c, ...units },
    sim: {
      ...s,
      outputs: s.outputs.map((o) => ({ ...o, type: "decimal" as const, unit: "units" })),
    },
    simPending: false,
    simMissing: false,
    simError: null,
    simRetry: vi.fn(),
    cr: undefined,
    people: [],
    params: new URLSearchParams(params),
    focusOn: vi.fn(),
    setParams: vi.fn(),
    focus: null,
    clearFocus: vi.fn(),
    outlined: null,
    outline: vi.fn(),
    signing: {} as ContractView["signing"],
  };
}

const show = (v: ContractView, ui: ReactNode) =>
  render(<ContractContext value={v}>{ui}</ContractContext>);

describe("figures the Contract compares", () => {
  it("Left out: two runs that round alike read their exact values", () => {
    const v = view({});
    const left = v.contract.excluded[0]?.scenario ?? "";
    const sim = v.sim as CrSimulation;
    v.sim = {
      ...sim,
      cells: sim.cells.map((c) =>
        c.scenario === left && c.dissent?.length
          ? {
              ...c,
              to_be: all(c.to_be, NEAR),
              dissent: c.dissent.map((d) => ({ ...d, to_be: all(d.to_be, OTHER) })),
            }
          : c,
      ),
    };
    show(v, <LeftOutCard />);
    const runs = screen.getAllByRole("listitem");
    expect(runs.length).toBeGreaterThan(1);
    expect(runs[0]).toHaveTextContent(`${NEAR} units`);
    expect(runs[1]).toHaveTextContent(`${OTHER} units`);
  });

  it("Evidence: today's and the expected figures are exact, never rounded", () => {
    const v = view({ state: "signed" });
    const cell = v.contract.conformance?.cells[0];
    if (!cell) throw new Error("no conformance cell");
    v.contract = {
      ...v.contract,
      conformance: {
        ...v.contract.conformance,
        cells: [{ ...cell, as_is: all(cell.as_is, OTHER), to_be: all(cell.to_be, NEAR) }],
      } as Contract["conformance"],
    };
    v.params = new URLSearchParams(`cell=${cell.scenario}.${cell.system}`);
    show(v, <EvidenceCard />);
    const body = screen.getByText(/today returns/);
    expect(body).toHaveTextContent(`today returns Net total ${OTHER} units`);
    expect(body).toHaveTextContent(`The contract expects Net total ${NEAR} units`);
  });

  it("Inherits: what was signed and what this contract asserts read apart", () => {
    const v = view({ memory: "follows" });
    const entry = v.contract.inherits[0];
    const scenario = entry?.scenarios[0];
    if (!entry || !scenario) throw new Error("no inherited scenario");
    const signed = { ...scenario, expected: all(scenario.expected, NEAR) };
    v.contract = {
      ...v.contract,
      outcomes: v.contract.outcomes.map((o) =>
        o.scenario === scenario.id ? { ...o, outputs: all(o.outputs, OTHER) } : o,
      ),
    };
    if (!v.contract.outcomes.some((o) => o.scenario === scenario.id))
      v.contract.outcomes.push({
        ...(v.contract.outcomes[0] as Contract["outcomes"][number]),
        scenario: scenario.id,
        outputs: { [v.contract.outputs?.[0]?.name ?? ""]: OTHER },
      });
    show(
      v,
      <table>
        <tbody>
          <InheritsRow entry={entry} scenario={signed} />
        </tbody>
      </table>,
    );
    const row = within(screen.getByRole("row"));
    expect(row.getByText(`${NEAR} units`)).toBeInTheDocument();
    expect(row.getByText(`${OTHER} units`)).toBeInTheDocument();
  });
});
