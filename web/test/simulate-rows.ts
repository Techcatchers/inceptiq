// CR-1061's simulation rows by the world's state, as the API sends them (split from simulate-api.ts,
// which holds the world and the routes): the ok run, shaped by the world's flags, and its running,
// failed, refused-frame and no-logic variants.
import type { S } from "./fixtures";
import type { SimWorld } from "./simulate-api";
import { at, okSimulation, ROWS, type SimOut } from "./simulate1061";
import { preDraft } from "./simulate-predraft";

const keptRows = (n: number) =>
  Array.from(
    { length: n },
    (_, i) =>
      [
        `K-${(0xa1b2c3d0 + i).toString(16)}`,
        "normal" as const,
        i ? "Kept from Try your own" : "Northgate Clinics, kept from Try your own",
        `kept:${SOFIA_UUID}`,
        1425000,
      ] satisfies (typeof ROWS)[number],
  );

/** Only the owner (an admin here) may run PROTOLAB again. */
const OWNER = "sofia.lindqvist";
const SOFIA_UUID = "5f0c1e2a-7b3d-4c8e-9a1f-2d6b8e4c0a11";

/** Run 2's ERPNext draft refused by check 6: the run stays ok, the draft is dropped. */
function refuseDraft(sim: SimOut): SimOut {
  const runs = sim.runs.map((r, i) =>
    i === 1
      ? {
          ...r,
          failures: ["draft_refused"],
          code: r.code.map((c) => (c.system === "erp" ? { ...c, draft: null } : c)),
        }
      : r,
  );
  return { ...sim, runs };
}

/** Run 1's ERPNext patch with a malformed hunk header. */
function badPatch(sim: SimOut): SimOut {
  const draft = {
    kind: "code" as const,
    target_ref: "erp",
    text: "@@ pay 250 extra\n+bonus = 0.15",
  };
  const runs = sim.runs.map((r, i) =>
    i === 0 ? { ...r, code: r.code.map((c) => (c.system === "erp" ? { ...c, draft } : c)) } : r,
  );
  return { ...sim, runs };
}

function shaped(w: SimWorld, sim: SimOut): SimOut {
  const out = shapedRun(w, sim);
  return w.branches ? branches(out) : out;
}

function shapedRun(w: SimWorld, sim: SimOut): SimOut {
  const drafted = w.preDraft ? preDraft(sim) : w.badPatch ? badPatch(sim) : sim;
  const out = { ...(w.draftRefused ? refuseDraft(drafted) : drafted), can_rerun: w.user === OWNER };
  if (w.bare) {
    const systems = out.systems.map((s) => ({
      ...s,
      roles: s.roles.filter((r) => r !== "new_structure"),
      drafts: s.drafts.filter((d) => d.kind === "code" || d.kind === "planning_formula"),
    }));
    return { ...out, systems, proposed: [], flow: null };
  }
  if (!w.consumer) return out;
  const systems = out.systems.map((s) =>
    s.id === "ana"
      ? { ...s, roles: ["consumer" as const], drafts: [], after: [], structure: null }
      : s,
  );
  // A consumer gets no draft from any run either.
  const runs = out.runs.map((r) => ({
    ...r,
    code: r.code.map((c) => (c.system === "ana" ? { ...c, draft: null } : c)),
  }));
  return { ...out, systems, runs, proposed: out.proposed.filter((p) => p.system !== "ana") };
}

/** PROTOLAB 0.4.0's lines (not in the API's types yet): ERPNext's branch for orders in euros, which
 * rests on D2 and on `eur_orders`, a param nobody decided. */
function branches(sim: SimOut): SimOut {
  const euros = {
    text: "No loyalty discount: the cap is in dollars, so the order keeps today's price.",
    when: "When the order is in euros",
    decisions: ["D2"],
    params: ["eur_orders"],
  };
  const systems = sim.systems.map((s) =>
    s.id === "erp" ? { ...s, after: [...(s.after ?? []), euros] } : s,
  );
  const params = [
    ...sim.params,
    { name: "eur_orders", value: "no discount", source: { assumed: ["no discount"] } },
  ];
  return { ...sim, systems, params };
}

/** SIM-0027's runs: Run 1's code for today stopped on every record (a KeyError), Run 2 was refused
 * for reading a proposed object, Run 3 ran. `agree`: all three ran, agreeing on nothing. */
function unheld(sim: SimOut, agree: boolean): SimOut {
  const failures: S["RunFailure"][] = [
    {
      kind: "execution",
      words: "A call failed, or its trace or figures didn't hold, after its retry",
      half: "as_is",
      records: 8,
      of: 8,
      error_class: "KeyError",
    },
    {
      kind: "schema_invalid",
      words: "Its reply wasn't in the shape asked for, after its retry",
      half: "as_is",
      check: "as_is_reads_proposed",
      object: "loyalty_tier.customer",
    },
  ];
  const runs = sim.runs.map((r, i) => {
    const failure = agree ? undefined : failures[i];
    if (!failure) return r;
    const detail = "A call failed, or its trace or figures didn't hold, after its retry";
    const systems =
      i === 0
        ? [
            {
              system: "erp",
              ok: false,
              checks: [{ check: "execution" as const, ok: false, detail }],
              today: [],
              after: [],
              cites: [],
              params_read: [],
            },
          ]
        : [];
    return { ...r, ok: false, failures: [failure.kind], failure, systems };
  });
  const params = [
    ...sim.params,
    { name: "repeat_min_orders", value: 1, source: { decision: "D1", by_option: null } },
    { name: "returns_count", value: false, source: { decision: "D2", by_option: null } },
  ];
  return {
    ...sim,
    id: "SIM-0027",
    sandbox_calls: 360,
    held: { held: false, reason: agree ? "no_agreement" : "too_few_runs" },
    runs,
    params,
    proposed: [],
    flow: null,
  };
}

function disagree(sim: SimOut): SimOut {
  const cells = sim.cells.map((c) =>
    c.scenario === "S1" && c.system === "erp"
      ? {
          ...c,
          agreement: "majority" as const,
          votes: 2,
          dissent: [{ run: 2, as_is: c.as_is, to_be: c.as_is }], // Run 2: 1-based
        }
      : c,
  );
  return { ...sim, id: "SIM-0006", cells, asked: ["D1"] };
}

function refused(sim: SimOut): SimOut {
  const runs = sim.runs.map((r, i) => (i === 2 ? { ...r, ok: false, failures: ["execution"] } : r));
  const cells = sim.cells.map((c) =>
    // Run 3 refused on the plan: the two that ran agree, except where no run agreed anyway.
    c.system === "ana" && c.agreement !== "disagree"
      ? { ...c, agreement: "agreed" as const, ran: 2, votes: 2, dissent: [] }
      : c,
  );
  return { ...sim, runs, cells };
}

export function simulation(w: SimWorld): SimOut {
  const ok = okSimulation([...ROWS, ...keptRows(w.kept)], w.kept ? "SIM-0008" : "SIM-0007");
  const base = shaped(w, ok);
  if (w.state.startsWith("unheld")) return unheld(base, w.state === "unheld-agree");
  switch (w.state) {
    case "disagree":
      return disagree(base);
    case "refused":
      return refused(base);
    case "running":
      // A running row, as the API sends it: nothing from the frame or the runs yet.
      return {
        ...base,
        id: "SIM-0009",
        state: "running",
        at: at("14:58"),
        statement: null,
        record_schema: null,
        outputs: [],
        params: [],
        scenarios: [],
        systems: [],
        cells: [],
        runs: [],
        proposed: [],
        flow: null,
        last_ok_id: w.everOk ? ok.id : null,
      };
    case "error":
      return {
        ...base,
        id: "SIM-0009",
        state: "error",
        at: at("15:02"),
        error_kind: "provider_error",
        cells: [],
        runs: [],
        last_ok_id: w.everOk ? ok.id : null,
      };
    case "refused-frame":
      // The frame refused twice: nothing ran. An admin gets its last problems (the API's gate).
      return {
        ...base,
        id: "SIM-0009",
        state: "schema_invalid",
        at: at("15:02"),
        error_kind: "frame_invalid",
        cells: [],
        runs: [],
        last_ok_id: w.everOk ? ok.id : null,
        refusals: w.refusals,
      };
    case "no_logic":
      return {
        ...base,
        id: "SIM-0009",
        state: "no_logic",
        at: at("15:11"),
        scenarios: [],
        cells: [],
        runs: [],
        finding: {
          kind: "no_logic",
          read: [
            "erpnext at a41c9e2: 12 functions ranked for the request. None reads reviews or a rating.",
            "IQ Comp Plan, IQ Revenue Plan: 40 line items ranked. None mentions reviews.",
          ],
        },
      };
    default:
      return base;
  }
}
