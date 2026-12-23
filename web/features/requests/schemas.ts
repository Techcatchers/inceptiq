// The change-request API's shapes (ADR 0004 §7), validated at the boundary with zod and tied to the
// generated types (`declared`), so a backend change fails the typecheck. Only the fields the screens
// read are listed; zod drops the rest. Money is integer cents and rates basis points: the web formats
// them and never computes one.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";
import { Step } from "./engine-schemas";
import { CrStage } from "./stage-schemas";
import { Baseline, LINEAGE } from "./lineage-schemas";
import { ReplacedCard, StartedCard } from "./notice-schemas";

export const PersonRef = declared<Schemas["PersonRef"]>()(
  z.object({ id: z.string(), display_name: z.string() }),
);
export const RiskBadge = declared<Schemas["RiskBadge"]>()(
  z.object({ level: z.number(), label: z.string(), phase: z.enum(["provisional", "final"]) }),
);
/** A department as the API names it (ADR 0014 §6). */
export const DepartmentRef = declared<Schemas["DepartmentRef"]>()(
  z.object({ id: z.string(), name: z.string() }),
);
const Stamp = declared<Schemas["Stamp"]>()(z.object({ by: PersonRef, at: z.string() }));
const Approval = declared<Schemas["Approval"]>()(
  z.object({
    by: PersonRef,
    at: z.string(),
    fingerprint: z.string(),
    /** The simulation approved, on a CR with no seeded examples (ADR 0012 §8.7); else null. */
    simulation_id: z.string().nullable(),
  }),
);

const Scalar = z.union([z.boolean(), z.number(), z.string(), z.null()]);

const Consequence = declared<Schemas["Consequence"]>()(
  z.object({
    example_id: z.string(),
    basis_cents: z.number(),
    rate_bp: z.number(),
    payout_cents: z.number(),
    /** The engine's working for this option, as on a payout. */
    steps: z.array(Step),
  }),
);
const Answer = declared<Schemas["AnswerOut"]>()(
  z.object({
    person: PersonRef,
    option_id: z.string().nullable(),
    other_text: z.string().nullable(),
    at: z.string(),
    card_version: z.number(),
  }),
);
const Decision = declared<Schemas["DecisionOut"]>()(
  z.object({
    id: z.string(),
    value: z.string(),
    /** Null when no person is on record for it. */
    by: PersonRef.nullable(),
    at: z.string(),
    reused_from: z.string().nullable(),
    /** The department whose approval a stated decision still needs (ADR 0010 §3, ADR 0014);
     * null once decided. */
    awaiting: DepartmentRef.nullable(),
  }),
);
export const Question = declared<Schemas["QuestionOut"]>()(
  z.object({
    id: z.string(),
    label: z.string(),
    key: z.string(),
    text: z.string(),
    why: z.string(),
    blocking: z.boolean(),
    status: z.string(),
    /** Whose question it is: a department, or null for the requester's own (ADR 0014 §3). */
    department: DepartmentRef.nullable(),
    /** Who a sign-off person assigned it to, who assigned it and when; null until then. */
    assignee: PersonRef.nullable(),
    assigned_by: PersonRef.nullable(),
    assigned_at: z.string().nullable(),
    routing_reason: z.string(),
    routed_to: z.array(PersonRef),
    asked_at: z.string().nullable(),
    options: z.array(
      z.object({
        id: z.string(),
        /** A close call's row name ("Run 1's reading", ADR 0012 §12.8); null on every other. */
        label: z.string().nullable(),
        text: z.string(),
        /** LOGIQ's one or two sentences on what picking it means (0.12.0); null on older ones. */
        detail: z.string().nullable().default(null),
        consequence: Consequence.nullable(),
        /** The sandbox's figure for this option (§8.7), from the CR's current simulation. */
        priced: z
          .object({
            figure: Scalar,
            unit: z.string().nullable(),
            /** A close call's: this run's figure on each case the runs read differently, at most 3. */
            cases: z
              .array(
                z.object({
                  scenario: z.string(),
                  output: z.string(),
                  figure: Scalar,
                  unit: z.string().nullable(),
                  /** False when only today's figure differs on this case: never an after-change
                   * figure. */
                  to_be: z.boolean().default(true),
                }),
              )
              .default([]),
            /** The cases the runs read differently, of those both ran. */
            differ: z.number().nullable().default(null),
            of: z.number().nullable().default(null),
          })
          .nullable(),
      }),
    ),
    my_answer: Answer.nullable(),
    /** Every current answer, so the owner can settle a dispute. */
    answers: z.array(Answer),
    decision: Decision.nullable(),
    /** Where in the code LOGIQ raised it; `url` (the lines at the snapshot commit) may be null. */
    code: z
      .object({ path: z.string(), lines: z.array(z.number()), url: z.string().nullable() })
      .nullable(),
    /** The caller may Ask a department, or tag one, now (ADR 0010 §2). */
    can_ask_department: z.boolean(),
    /** Mentioning its department in the caller's reply asks it (the owner's, ADR 0010 §2). */
    mentionable: z.boolean(),
    /** The caller signs off for its department, so may assign it to someone in it (ADR 0014 §3). */
    can_assign: z.boolean(),
  }),
);
export type Question = z.infer<typeof Question>;

export const Accepted = declared<Schemas["Accepted"]>()(
  z.object({ id: z.string(), status: z.string() }),
);

export const Cr = declared<Schemas["CrOut"]>()(
  z.object({
    ...LINEAGE,
    id: z.string(),
    project_id: z.string(),
    title: z.string(),
    text: z.string(),
    owner: PersonRef,
    created_at: z.string(),
    status: z.string(),
    status_at: z.string(),
    /** LOGIQ's proposed change type; null until it proposes one. */
    change_type: z.string().nullable(),
    card_version: z.number(),
    fingerprint: z.string().nullable(),
    risk: RiskBadge.nullable(),
    counts: z.object({ questions: z.number(), answered: z.number(), needs_you: z.number() }),
    run: z.object({
      /** What LOGIQ is reading: the request, or the code. */
      stage: z.enum(["understand", "explore"]),
      state: z.enum(["idle", "running", "failed", "cancelled"]),
      error_kind: z.string().nullable(),
      /** When the running (or cancelled) run started: the chip's timer counts from it. */
      started_at: z.string().nullable(),
      cancelled: Stamp.nullable(),
      edited: Stamp.nullable(),
      /** The first approval request: the request is read-only from then on (ADR 0008 §6). */
      edit_locked_at: z.string().nullable(),
      /** For the caller: the web shows a control only when its flag says so, never re-deriving it. */
      can_cancel: z.boolean(),
      can_edit: z.boolean(),
      can_run_again: z.boolean(),
      /** LOGIQ is reading its owner's reply again (ADR 0008 §1). */
      rereading: z.boolean(),
    }),
    unavailable: z.object({
      impact: z.string().nullable(),
      change: z.string().nullable(),
      responsible: z.string().nullable(),
    }),
    behaviour_approval: Approval.nullable(),
    /** The departments whose questions go straight to their sign-off people (ADR 0010 §4, ADR
     * 0014); fixed at creation. */
    auto_route_departments: z.array(DepartmentRef),
    /** The people mentioned at creation: tagged, they sign it themselves and get their
     * department's rule questions directly (ADR 0014). */
    auto_route_people: z.array(PersonRef),
    /** Answers the requester stated that a department hasn't approved yet (ADR 0010 §3). */
    unapproved: z.array(
      z.object({
        question_id: z.string(),
        label: z.string(),
        department: DepartmentRef.nullable(),
        asked: z.array(PersonRef),
        asked_at: z.string().nullable(),
      }),
    ),
    /** The ticket this request was made from (ADR 0011 §5); null when raised here. */
    external: z.object({ system: z.string(), key: z.string(), url: z.string() }).nullable(),
    /** The current contract's version once the approval built one (ADR 0012 §8.2); else null. */
    contract_version: z.number().nullable(),
    /** The caller sees Finance's commission-expense card: the requester, and the members of the
     * department the financial-reporting risk rule matched (ADR 0008 §2, ADR 0014). */
    sees_expense: z.boolean().default(false),
    /** The requester's approval closed it alone: no department was involved (ADR 0014 §4). */
    approved_alone: z
      .object({
        level: z.string(),
        unmatched_floors: z.array(
          z.object({ floor: z.string(), area: z.string(), verdict: z.enum(["none", "ambiguous"]) }),
        ),
      })
      .nullish(),
    /** Who archived it and when; null while it isn't archived. */
    archived: Stamp.nullable(),
    /** The requester only, before it's approved for development; never an app role. */
    can_archive: z.boolean(),
    can_unarchive: z.boolean(),
    /** Contracts that closed since this CR's simulation snapshot (ADR 0015 §3): Approve waits for
     * Run again. */
    stale_baselines: z.array(Baseline).default([]),
    stage: CrStage,
  }),
);
export type Cr = z.infer<typeof Cr>;

const Asked = z.object({
  question_id: z.string(),
  label: z.string(),
  text: z.string(),
  /** Whose question it is; null for the requester's own. */
  department: DepartmentRef.nullable(),
  asked: z.array(PersonRef),
  asked_at: z.string().nullable(),
  /** `approval`: the department approves an answer the requester stated. */
  waiting_for: z.enum(["answer", "approval"]),
});
export type Asked = z.infer<typeof Asked>;

const Card = z.discriminatedUnion("kind", [
  z.object({ kind: z.literal("question"), question: Question }),
  z.object({
    kind: z.literal("waiting"),
    answered: z.number(),
    total: z.number(),
    open: z.array(Asked),
    /** The contract's signers still to sign (ADR 0014 §4): a department, with who may sign for
     * it, or a tagged person. */
    unsigned: z.array(
      z.object({
        version: z.number(),
        department: DepartmentRef.nullable(),
        person: PersonRef.nullable(),
        people: z.array(PersonRef),
      }),
    ),
  }),
  z.object({ kind: z.literal("answered"), question: Question }),
  z.object({ kind: z.literal("decided"), label: z.string(), decision: Decision }),
  z.object({ kind: z.literal("run_failed"), error_kind: z.string(), at: z.string() }),
  /** A contract closed since this CR simulated (ADR 0015 §3): Approve and the close wait for Run
   * again. `yours` when the caller is the owner. */
  /** For the requester: PROTOLAB's simulation finished but didn't hold, so nothing to approve yet. */
  z.object({
    kind: z.literal("unheld"),
    simulation_id: z.string(),
    at: z.string(),
    reason: z.enum(["too_few_runs", "no_agreement"]),
    finished: z.number(),
    runs: z.number(),
  }),
  z.object({
    kind: z.literal("stale_snapshot"),
    baselines: z.array(Baseline),
    owner: PersonRef,
    yours: z.boolean(),
  }),
  /** For the requester: a department in play with nobody who signs off (ADR 0014 §4). */
  z.object({
    kind: z.literal("no_sign_off"),
    department: DepartmentRef,
    question_labels: z.array(z.string()),
    /** An involved department nobody can sign for, as well as (or instead of) questions. */
    unsigned: z.boolean(),
  }),
  /** For someone in a department who isn't asked: what it's asked, read only (ADR 0014 §3). */
  z.object({
    kind: z.literal("department"),
    department: DepartmentRef,
    question_labels: z.array(z.string()),
    assignee: PersonRef.nullable(),
  }),
  z.object({
    kind: z.literal("mentioned"),
    by: PersonRef,
    /** The department mentioned, or the person (the caller themselves). */
    department: DepartmentRef.nullable(),
    person: PersonRef.nullable(),
    text: z.string(),
    at: z.string(),
  }),
  z.object({ kind: z.literal("risk"), risk: RiskBadge, reason: z.string() }),
  z.object({
    kind: z.literal("approve_behaviour"),
    decided: z.number(),
    total: z.number(),
    example_id: z.string(),
    approval: Approval.nullable(),
  }),
  z.object({
    kind: z.literal("sign"),
    version: z.number(),
    fingerprint: z.string(),
    /** The caller's signer departments with no signature yet, and whether they sign as a tagged
     * person too. */
    departments: z.array(DepartmentRef),
    as_person: z.boolean(),
  }),
  z.object({
    kind: z.literal("contract"),
    version: z.number(),
    status: z.enum(["in_sign_off", "signed", "superseded"]),
    signed: z.number(),
    signers: z.number(),
    my_signature: z.string().nullable(),
    signed_at: z.string().nullable(),
  }),
  /** Follow-up notices (ADR 0015 §13): first on the parent, its focus card. */
  StartedCard,
  ReplacedCard,
  z.object({ kind: z.literal("nothing") }),
]);
export type Card = z.infer<typeof Card>;

export const ForYou = declared<Schemas["ForYou"]>()(
  /** "requirement owner" or a department's name: whose For you this is. */
  z.object({ acting_as: z.string().nullable(), cards: z.array(Card) }),
);
export type ForYou = z.infer<typeof ForYou>;

const Actor = z.object({
  kind: z.enum(["person", "agent"]),
  id: z.string(),
  name: z.string(),
  role: z.string().nullable(),
});
export type Actor = z.infer<typeof Actor>;

export const Entry = declared<Schemas["Entry"]>()(
  z.object({
    id: z.number(),
    type: z.string(),
    at: z.string(),
    actor: Actor,
    status: z.string().nullable(),
    text: z.string(),
    understood: z.string().nullable(),
    cant_tell: z.array(z.string()),
    questions: z.array(Question),
    answers: z.array(
      z.object({ label: z.string(), text: z.string(), by: PersonRef, at: z.string() }),
    ),
    /** Each department or person the requester mentioned in this reply, and the labels of the
     * questions that asked them (empty when it asked nothing). Older replies carry roles only. */
    mentions: z.array(
      z.object({
        department: DepartmentRef.nullable().default(null),
        person: PersonRef.nullable().default(null),
        roles: z.array(z.string()),
        asked: z.array(z.string()),
      }),
    ),
    /** The plugin a reply arrived through (a ticket's comment or edit); null when typed here. */
    source_system: z.string().nullable(),
    /** Whether LOGIQ re-read this reply; null on entries that aren't replies (ADR 0011 §5). */
    read: z.boolean().nullable(),
  }),
);
export type Entry = z.infer<typeof Entry>;

export const PersonOnCr = declared<Schemas["PersonOnCr"]>()(
  z.object({
    person: PersonRef.nullable(),
    /** Why they're on it: the requester, a code owner, a department's member, or tagged. */
    kind: z.enum(["requirement-owner", "code-owner", "department", "tagged"]),
    department: DepartmentRef.nullable(),
    signs_off: z.boolean(),
    raci: z.enum(["responsible", "accountable", "consulted", "by_policy", "not_involved"]),
    reason: z.string(),
    signs: z.boolean(),
    involved: z.boolean(),
  }),
);
export type PersonOnCr = z.infer<typeof PersonOnCr>;

export const Risk = declared<Schemas["RiskOut"]>()(
  z.object({
    level: z.number(),
    label: z.string(),
    phase: z.enum(["provisional", "final"]),
    impact: z.number(),
    likelihood: z.number(),
    score: z.number(),
    drivers: z.array(z.object({ factor: z.string(), score: z.number(), evidence: z.string() })),
    /** `area`: the department a floor brings in, by its area of the business (ADR 0014 §4). */
    floors: z.array(
      z.object({
        floor: z.string(),
        at_least: z.string(),
        reason: z.string(),
        area: z.string().nullish(),
      }),
    ),
    unmeasured: z.array(z.string()),
    duration_estimate: z.string(),
    at: z.string(),
  }),
);
export type Risk = z.infer<typeof Risk>;

export const TimelineEvent = declared<Schemas["EventOut"]>()(
  z.object({
    id: z.number(),
    type: z.string(),
    at: z.string(),
    actor: Actor,
    reason: z.string().nullable(),
    from_status: z.string().nullable(),
    to_status: z.string().nullable(),
    /** On older `department_asked` events: the department's roles (events are never rewritten). */
    roles: z.array(z.string()).nullable(),
    /** On `department_asked` and `question_assigned`: the department, or the person asked. */
    department: DepartmentRef.nullable().default(null),
    person: PersonRef.nullable().default(null),
    /** On `department_asked`, `reminded` and `reroute_suggested`: the question's label. */
    question_label: z.string().nullable(),
    /** On the contract events: the contract's version. */
    version: z.number().nullable(),
  }),
);
export type TimelineEvent = z.infer<typeof TimelineEvent>;

export const InboxItem = declared<Schemas["InboxItem"]>()(
  z.object({
    /** False for a department's question the caller can see but not answer (ADR 0014 §3). */
    can_answer: z.boolean(),
    cr_id: z.string(),
    cr_title: z.string(),
    cr_text: z.string(),
    raised_by: PersonRef,
    raised_at: z.string(),
    question: Question,
  }),
);
export type InboxItem = z.infer<typeof InboxItem>;
