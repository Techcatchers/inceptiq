// Follow-up notices (ADR 0015 §13), tied to the
// generated types (`declared`): For you's two notice cards on the parent, and the bell's entries
// (the same shapes plus `seen`). Who gets one, `whole`, the counts and the follow-up's state are the
// API's; the web only words them (notice-words.ts).
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

const PersonRef = declared<Schemas["PersonRef"]>()(
  z.object({ id: z.string(), display_name: z.string() }),
);
const DepartmentRef = declared<Schemas["DepartmentRef"]>()(
  z.object({ id: z.string(), name: z.string() }),
);
const System = declared<Schemas["KeptSystem"]>()(
  z.object({ system: z.string(), label: z.string() }),
);

const NoticeFollowUp = declared<Schemas["NoticeFollowUp"]>()(
  z.object({
    cr: z.string(),
    title: z.string(),
    requester: PersonRef,
    created_at: z.string(),
    /** Archived still counts as open: the card reads "Paused". */
    archived: z.boolean(),
    archived_by: PersonRef.nullable(),
    archived_at: z.string().nullable(),
  }),
);

const LeftOut = declared<Schemas["LeftOut"]>()(
  z.object({
    /** The parent's scenario: "S9". */
    signed_id: z.string(),
    title: z.string().nullable(),
    reason: z.enum(["schema_moved", "outputs_gone", "no_record", "cap"]),
    /** The field that moved, for `schema_moved`. */
    field: z.string().nullable(),
  }),
);
export type LeftOut = z.infer<typeof LeftOut>;

const STARTED = {
  kind: z.literal("follow_up_started"),
  /** The parent's `followed_up` event: the notice's ID. */
  id: z.number(),
  at: z.string(),
  /** The parent's version it changes. */
  version: z.number(),
  follow_up: NoticeFollowUp,
  /** The departments that signed the version it changes; empty when it was approved alone. */
  signers: z.array(DepartmentRef),
};

const REPLACED = {
  kind: z.literal("contract_replaced"),
  /** The parent's `contract_replaced` event: the notice's ID. */
  id: z.number(),
  at: z.string(),
  /** The parent's version replaced. */
  version: z.number(),
  /** The replacing CR's closed version. */
  by: z.object({ cr: z.string(), version: z.number(), title: z.string(), closed_at: z.string() }),
  /** The replacing CR's requester. */
  requester: PersonRef,
  whole: z.boolean(),
  systems: z.array(System),
  /** Still checked against the parent's version ([] when whole). */
  kept: z.array(System),
  yours: z.enum(["requester", "signer"]),
  /** The department the caller signed for; null for a tagged person or the requester. */
  signed_for: DepartmentRef.nullable(),
  same: z.number(),
  /** Signed IDs that changed: only ever on the requester's notice. */
  changed: z.array(z.string()),
  left_out: z.array(LeftOut),
  /** The replacing contract's own new scenarios. */
  added: z.number(),
};

/** For you's cards, first on the parent (the focus card). */
export const StartedCard = declared<Schemas["FollowUpStartedCard"]>()(z.object(STARTED));
export const ReplacedCard = declared<Schemas["ContractReplacedCard"]>()(z.object(REPLACED));
export type StartedCard = z.infer<typeof StartedCard>;
export type ReplacedCard = z.infer<typeof ReplacedCard>;
export type NoticeCard = StartedCard | ReplacedCard;

const Notice = z.discriminatedUnion("kind", [
  declared<Schemas["StartedNotice"]>()(z.object({ ...STARTED, seen: z.boolean() })),
  declared<Schemas["ReplacedNotice"]>()(z.object({ ...REPLACED, seen: z.boolean() })),
]);

/** The bell's entry: the parent CR (its group) and the notice. */
export const NoticeItem = declared<Schemas["NoticeItem"]>()(
  z.object({ cr_id: z.string(), cr_title: z.string(), project_id: z.string(), notice: Notice }),
);
export type NoticeItem = z.infer<typeof NoticeItem>;
