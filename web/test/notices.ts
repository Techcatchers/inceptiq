// Follow-up notices (ADR 0015 §13): CR-1042's
// contract v2, changed in Mei Chen's CR-1061, then replaced for ERPNext (or whole). Each card as For
// you sends it, and as the bell's NoticeItem (plus `seen`). Synthetic; shaped as lib/api/schema.d.ts.
import { dept } from "./departments";
import { PROJECTS, type S } from "./fixtures";

const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();

export const MEI: S["PersonRef"] = { id: "per_mei.chen", display_name: "Mei Chen" };
const SALES_OPS = dept("Sales Operations");
const FINANCE = dept("Finance");
const T61 = "Pay 10% instead of 8% on deals over $500,000.";
const ERPNEXT = { system: "erpnext", label: "ERPNext" };
const COMP_PLAN = { system: "iq_comp_plan", label: "IQ Comp Plan" };

export const started = (
  over: Partial<S["NoticeFollowUp"]> = {},
  signers: S["DepartmentRef"][] = [FINANCE, SALES_OPS],
): S["FollowUpStartedCard"] => ({
  kind: "follow_up_started",
  id: 501,
  at: ago(180),
  version: 2,
  signers,
  follow_up: {
    cr: "CR-1061",
    title: T61,
    requester: MEI,
    created_at: ago(180),
    archived: false,
    archived_by: null,
    archived_at: null,
    ...over,
  },
});

export const ARCHIVED = started({ archived: true, archived_by: MEI, archived_at: ago(60) });

/** Sales Operations' signer, ERPNext replaced, IQ Comp Plan kept, every scenario the same. */
export const replaced = (
  over: Partial<S["ContractReplacedCard"]> = {},
): S["ContractReplacedCard"] => ({
  kind: "contract_replaced",
  id: 502,
  at: ago(40),
  version: 2,
  by: { cr: "CR-1061", version: 1, title: T61, closed_at: ago(40) },
  requester: MEI,
  whole: false,
  systems: [ERPNEXT],
  kept: [COMP_PLAN],
  yours: "signer",
  signed_for: SALES_OPS,
  same: 9,
  changed: [],
  left_out: [],
  added: 3,
  ...over,
});

/** The whole contract replaced, S9 left out: its record has no `credit_posted_on`. */
export const WHOLE = replaced({
  whole: true,
  systems: [ERPNEXT, COMP_PLAN],
  kept: [],
  same: 8,
  left_out: [
    {
      signed_id: "S9",
      title: "Credit posted on the payout date",
      reason: "schema_moved",
      field: "credit_posted_on",
    },
  ],
});

/** The parent's requester at the close (decision 4): what she approved. */
export const FOR_REQUESTER = replaced({ yours: "requester", signed_for: null });

/** The bell's entry for a card, on CR-1042, in the fixtures' project. */
export const noticeItem = (
  card: S["FollowUpStartedCard"] | S["ContractReplacedCard"],
  seen = false,
): S["NoticeItem"] => ({
  cr_id: "CR-1042",
  cr_title: "Pay 8% commission on closed deals, net of customer credits, from next quarter.",
  project_id: PROJECTS[0]?.id ?? "prj_comp",
  notice: { ...card, seen },
});
