// ADR 0015's Change this, for the CR loop's screens (the approved change-this design,
// screens 1 to 12): CR-1042's contract v2, signed two days ago, changed in CR-1061, and CR-1058,
// whose snapshot went stale when CR-1042 closed. Synthetic only; shaped as lib/api/schema.d.ts says.
import { SOFIA } from "./cr1042";
import { stageAt, act } from "./stage";
import type { S } from "./fixtures";

const ago = (hours: number) => new Date(Date.now() - hours * 3_600_000).toISOString();

const V2_CLOSED = ago(48);

export const FOLLOWS: S["Follows"] = {
  cr: "CR-1042",
  version: 2,
  title: "Pay 8% commission on closed deals, net of customer credits, from next quarter",
  closed_at: V2_CLOSED,
};

const followUp = (over: Partial<S["FollowedBy"]> = {}): S["FollowedBy"] => ({
  cr: "CR-1061",
  status: "in_business_review",
  archived: false,
  open: true,
  requester: SOFIA,
  created_at: ago(3),
  archived_by: null,
  archived_at: null,
  ...over,
});

export const OPEN_FOLLOW_UP = followUp();
export const ARCHIVED_FOLLOW_UP = followUp({
  archived: true,
  archived_by: SOFIA,
  archived_at: ago(1),
});
export const WITHDRAWN_FOLLOW_UP = followUp({ cr: "CR-1059", status: "withdrawn", open: false });

const replacedAt = new Date(Date.now() - 40 * 60_000).toISOString();
const erpnext: S["ReplacedSystem"] = {
  system: "erpnext",
  label: "ERPNext",
  cr: "CR-1061",
  version: 1,
  at: replacedAt,
};
export const REPLACED_PART: S["Replaced"] = {
  whole: false,
  at: replacedAt,
  systems: [erpnext],
  kept: [{ system: "iq_comp_plan", label: "IQ Comp Plan" }],
};
export const REPLACED_WHOLE: S["Replaced"] = {
  whole: true,
  at: replacedAt,
  systems: [erpnext, { ...erpnext, system: "iq_comp_plan", label: "IQ Comp Plan" }],
  kept: [],
};

export const PREFILL: S["ChangePrefill"] = {
  text: "Pay 8% commission on closed deals, net of customer credits, from next quarter.",
  auto_route_departments: ["dep_finance"],
  auto_route_people: [],
  version: 2,
  closed_at: V2_CLOSED,
};

/** CR-1042 approved for development, contract v2 signed: Change this is the requester's. */
export const SIGNED_STAGE: S["CrStage"] = stageAt({
  step: "contract",
  state: "done",
  mark: "done",
  label: "Contract v2 signed",
  detail: "Approved for development · Finance and Sales Ops signed",
  since: V2_CLOSED,
  agent: "PACTIQ",
  action: act("Open contract v2", { tab: "contract", contract_version: 2 }),
});

/** Impact's "Changes what CR-1042 signed" (`ImpactOut.signed`). */
export const SIGNED: S["SignedOut"] = {
  ...FOLLOWS,
  cases: 9,
  systems: [
    {
      system: "erpnext",
      label: "ERPNext",
      kind: "code",
      roles: ["change_target"],
      cites: [
        {
          ref: "erpnext/controllers/selling_controller.py::calculate_commission",
          name: "calculate_commission",
          where: "erpnext/controllers/selling_controller.py",
        },
      ],
      cases: 9,
    },
    {
      system: "iq_comp_plan",
      label: "IQ Comp Plan",
      kind: "planning",
      roles: ["consumer"],
      cites: [{ ref: "COMP02/Commission Payout", name: "Commission Payout", where: "COMP02" }],
      cases: 0,
    },
    {
      system: "hubspot",
      label: "HubSpot",
      kind: null,
      roles: ["data_source", "reads_something_new"],
      cites: [{ ref: "deal.amount", name: "deal_amount", where: "deals" }],
      cases: null,
    },
  ],
};

/** The stale stage row (from the backend): Run again for the owner, the wait for anyone else. */
export const staleStage = (owner: boolean): S["CrStage"] =>
  stageAt({
    step: "simulate",
    state: owner ? "action" : "waiting",
    label: owner
      ? "CR-1042 was approved since you simulated"
      : "Waiting on Sofia Lindqvist to run PROTOLAB again",
    detail: owner
      ? "Run again to include its cases · Approve waits until then"
      : "CR-1042 was approved since this request was simulated",
    agent: "PROTOLAB",
    action: owner ? act("Run again", { kind: "rerun_simulation", primary: true }) : null,
  });

export const staleCard = (yours: boolean): S["StaleCard"] => ({
  kind: "stale_snapshot",
  baselines: [FOLLOWS],
  owner: SOFIA,
  yours,
});

/** A simulation that finished but didn't hold. */
export const unheldStage = (owner: boolean): S["CrStage"] =>
  stageAt({
    step: "simulate",
    state: owner ? "action" : "waiting",
    mark: owner ? "unheld" : "waiting",
    label: owner
      ? "The simulation didn't hold"
      : "Waiting on Sofia Lindqvist to run the simulation again",
    detail: "1 of 3 runs finished · SIM-0027",
    since: ago(3),
    since_lead: "ended",
    agent: "PROTOLAB",
    action: owner
      ? act("Run again", { kind: "rerun_simulation", tab: "simulate", primary: true })
      : null,
  });

export const UNHELD_CARD: S["UnheldCard"] = {
  kind: "unheld",
  simulation_id: "SIM-0027",
  at: ago(3),
  reason: "too_few_runs",
  finished: 1,
  runs: 3,
};
