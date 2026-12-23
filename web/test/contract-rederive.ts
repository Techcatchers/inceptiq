// Run checks' act 6 (ADR 0012 §6, step 5) for CR-1061's mocked API, as the real one answers: from
// `signed`, ERPNext is at a newer commit in the index, so run_conformance answers 202 with the contract
// as it stands and `conformance.rederiving: [{system: "erp", commit}]`; get_contract keeps listing it for the world's
// `reads`, then serves the re-derived contract (ERPNext's source at the new commit). With nothing newer
// (`fixed`), 200 from stored data with `rederiving: []`.
import { at } from "./contract1061";
import type { S } from "./fixtures";

/** How ERPNext's re-derivation lands: its cells pass, its logic was refused, the symbols the contract
 * cites are gone at the new commit, (the plan's) a proposed line item exists but differs (breaking the
 * decision it came from, or none: `differs_bare`), or the job stores nothing (a failed sync). */
type Landing = "fixed" | "refused" | "refs_gone" | "differs" | "differs_bare" | "nothing";

export interface RederiveWorld {
  state: string;
  /** get_contract reads that still list ERPNext after the 202; Infinity never finishes. Default 1. */
  reads?: number;
  lands?: Landing;
  /** Reads left while the job runs; undefined when none is queued. */
  pending?: number;
}

const NEW_COMMIT = "b72e0d1f4c9a8e3d2b1a0f9e8d7c6b5a4f3e2d1c";

/** run_conformance: 202 when ERPNext is newer in the index (`signed`), else 200. */
export function runChecks(w: RederiveWorld): 200 | 202 {
  if (w.state !== "signed") return 200;
  w.pending = w.reads ?? 1;
  return 202;
}

/** One get_contract read: the job finishes once its reads are spent. */
export function tick(w: RederiveWorld) {
  if (w.pending === undefined) return;
  if (w.pending > 0) {
    w.pending -= 1;
    return;
  }
  w.pending = undefined;
  if (w.lands !== "nothing") w.state = "fixed";
}

const unrun =
  (reason: "refused" | "refs_gone") =>
  (c: S["ConformanceCell"]): S["ConformanceCell"] =>
    c.system === "erp"
      ? { ...c, status: "not_run", reason, breaks: [], cites: [], as_is: null, traces: {} }
      : c;

/** As `with_diffs` writes it: the waiting cell fails with the diff, breaking the proposed item's
 * decisions. */
const differs =
  (breaks: string[]) =>
  (c: S["ConformanceCell"]): S["ConformanceCell"] =>
    c.status === "waits_structure"
      ? {
          ...c,
          status: "fail",
          waits_for: [],
          breaks,
          diff: ["Loyalty Eligible?: format boolean, found text"],
        }
      : c;

const LAND: Record<Landing, (c: S["ConformanceCell"]) => S["ConformanceCell"]> = {
  fixed: (c) => c,
  refused: unrun("refused"),
  refs_gone: unrun("refs_gone"),
  differs: differs(["D3"]),
  differs_bare: differs([]),
  nothing: (c) => c,
};

/** The contract with `rederiving` as the job stands, and, once re-derived, as the job landed. */
export function rederived(w: RederiveWorld, c: S["ContractOut"]): S["ContractOut"] {
  if (!c.conformance) return c;
  const rederiving = w.pending === undefined ? [] : [{ system: "erp", commit: NEW_COMMIT }];
  if (w.state !== "fixed") return { ...c, conformance: { ...c.conformance, rederiving } };
  return {
    ...c,
    systems: c.systems.map((s) => (s.id === "erp" ? { ...s, source: `code@${NEW_COMMIT}` } : s)),
    conformance: {
      cells: c.conformance.cells.map(LAND[w.lands ?? "fixed"]),
      rederived: [{ system: "erp", commit: NEW_COMMIT, code_hashes: [], at: at("15:40") }],
      rederiving,
    },
    conformance_at: at("15:40"),
  };
}
