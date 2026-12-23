// CR-1061 on the CR page's Simulate tab, with its approve card: test/simulate-api.ts's world, plus the
// routes the page adds around it. The project's examples (none is normal, so the tab is the generic
// one), `/behaviour` (counted: a generic CR never asks), Impact (404: the header's read), the approval
// (core/cr/approval.py's refusals in its order: 403, still simulating, a stale pin, an open guess),
// the CR once approved (its approval and contract v1, in sign-off, or approved for development once
// signed or with no signer role; or, `superseded`, approved with no live contract: core/cr/stage_rows.py's
// row 14a), and that contract (test/contract-api.ts's).
// One function both MSW (Vitest) and page.route (Playwright) call, as simReply is.
import { contract, contractWorld } from "./contract-api";
import type { S } from "./fixtures";
import {
  simCr,
  simReply,
  simulation,
  type Reply,
  type SimRequest,
  type SimWorld,
} from "./simulate-api";
import { STALE_TEXT } from "./simulate-inherited";
import { at, SIM_CR } from "./simulate1061";
import { act, stageAt } from "./stage";

export interface ApproveWorld {
  /** Every approval body sent. */
  approvals: unknown[];
  /** Reads of `/behaviour`. */
  behaviourReads: number;
  /** The next approval answers this, whatever it sends. */
  refuse: Reply | null;
  /** No department involved and nobody mentioned: the contract closes as it's built. */
  noSigners: boolean;
  /** Every signer has signed: the contract is signed and the CR approved for development. */
  signed: boolean;
  /** The approval, once one landed. */
  approved: { at: string; simulation_id: string } | null;
  /** Approved, then the version was superseded with the fingerprint unchanged (a signer joined): no
   * contract is live, and the stage asks the owner to approve again, with this reason as its detail.
   * The next approval builds the next version. */
  superseded: string | null;
  /** CR-1058 closes between the CR's read and Approve: a 409, and the CR reads it stale after. */
  staleRace?: boolean;
}

export const approveWorld = (over: Partial<ApproveWorld> = {}): ApproveWorld => ({
  approvals: [],
  behaviourReads: 0,
  refuse: null,
  noSigners: false,
  signed: false,
  approved: null,
  superseded: null,
  ...over,
});

const SOFIA = { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" };

/** The params the behaviour rests on, one of each source kind; D1 is open while LOGIQ asks it. */
function params(sim: SimWorld): S["Param"][] {
  const d1: S["ParamSource"] =
    sim.state === "disagree"
      ? { question: "D1", by_option: { one: 1, two: 2 } }
      : { decision: "D1", by_option: null };
  return [
    { name: "discount_rate_bp", value: 500, source: { request: "5% loyalty discount" } },
    { name: "cap_cents", value: 50000, source: { request: "capped at $500 per order" } },
    { name: "repeat_min_orders", value: 1, source: d1 },
    { name: "returns_count", value: false, source: { decision: "D2", by_option: null } },
    { name: "rounding_places", value: 2, source: { cite: "pricing_rule.py", lines: [437, 438] } },
    // PROTOLAB 0.4.0's branch for euro orders rests on a param nobody decided (simulate-rows).
    ...(sim.branches
      ? [{ name: "eur_orders", value: "no discount", source: { assumed: ["no discount"] } }]
      : []),
  ];
}

function cr(sim: SimWorld, a: ApproveWorld): S["CrOut"] {
  const base = simCr(sim);
  if (!a.approved) return base;
  if (a.superseded)
    return {
      ...base,
      status: "awaiting_approvals",
      behaviour_approval: {
        by: SOFIA,
        at: a.approved.at,
        fingerprint: base.fingerprint ?? "",
        simulation_id: a.approved.simulation_id,
      },
      contract_version: null,
      stage: stageAt({
        step: "approve",
        state: "action",
        label: "The behaviour needs your approval again",
        detail: a.superseded,
        agent: "PACTIQ",
        action: act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true }),
      }),
    };
  return {
    ...base,
    status: a.noSigners || a.signed ? "approved_for_dev" : "awaiting_approvals",
    behaviour_approval: {
      by: SOFIA,
      at: a.approved.at,
      fingerprint: base.fingerprint ?? "",
      simulation_id: a.approved.simulation_id,
    },
    contract_version: 1,
  };
}

/** core/cr/approval.py's order: not the owner, still simulating, a stale pin, an open guess. */
function approve(sim: SimWorld, a: ApproveWorld, body: unknown): Reply {
  a.approvals.push(body);
  if (a.refuse) return a.refuse;
  // ADR 0015 §3: a contract closed since the snapshot (the race: the CR read before it did).
  if (a.staleRace) {
    sim.stale = true;
    return { status: 409, body: { type: "stale_snapshot", detail: STALE_TEXT } };
  }
  if (sim.user !== "sofia.lindqvist")
    return { status: 403, body: { detail: "Only the requirement owner approves" } };
  if (sim.state === "running")
    return { status: 409, body: { detail: "PROTOLAB is still simulating" } };
  const current = simulation(sim);
  const seen = body as S["ApprovalIn"];
  if (seen.simulation_id !== current.id || seen.fingerprint !== simCr(sim).fingerprint)
    return { status: 409, body: { detail: "The behaviour changed: review it again" } };
  if (current.asked.length > 0)
    return { status: 409, body: { detail: "PROTOLAB asked D1: it needs an answer first" } };
  a.approved = { at: at("14:40"), simulation_id: current.id };
  a.superseded = null;
  return { status: 200, body: { kind: "simulation", simulation_id: current.id } };
}

const BASE = `/api/crs/${SIM_CR}`;
type Handler = (sim: SimWorld, a: ApproveWorld, body: unknown) => Reply;

/** The simulation read, with its params: one of each source kind (none while running). */
function withParams(sim: SimWorld, reply: Reply | null): Reply | null {
  if (reply?.status !== 200) return reply;
  const read = reply.body as S["CrSimulationOut"];
  return { status: 200, body: { ...read, params: read.state === "running" ? [] : params(sim) } };
}

const ROUTES: Record<string, Handler> = {
  "GET /api/projects/prj_comp/examples": () => ({ status: 200, body: [] }),
  [`GET ${BASE}`]: (sim, a) => ({ status: 200, body: cr(sim, a) }),
  [`GET ${BASE}/impact`]: () => ({ status: 404, body: { detail: "Not explored" } }),
  [`GET ${BASE}/contract`]: (_sim, a) =>
    a.approved
      ? {
          status: 200,
          body: contract(
            contractWorld({ state: a.signed ? "signed" : "signing", alone: a.noSigners }),
          ),
        }
      : { status: 404, body: { detail: "No contract yet" } },
  [`GET ${BASE}/behaviour`]: (_sim, a) => {
    a.behaviourReads += 1;
    return { status: 404, body: { detail: "Not every blocking decision is in" } };
  },
  [`POST ${BASE}/behaviour/approval`]: approve,
};

/** The reply for one request, or null for a route neither world serves. */
export function approveReply(sim: SimWorld, a: ApproveWorld, req: SimRequest): Reply | null {
  const path = req.path.replace(/\/$/, "");
  const own = ROUTES[`${req.method} ${path}`];
  if (own) return own(sim, a, req.body);
  const reply = simReply(sim, req);
  if (req.method === "GET" && path === `${BASE}/simulation`) return withParams(sim, reply);
  return reply;
}
