// A CR's stage (the cr-stage-cta design): where it is among Understand, Simulate, Approve
// and Contract, for the caller, with its one next step. The API computes it per person
// (`core/cr/stage.py`); the web renders it and never derives one.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

const StageAction = declared<Schemas["StageAction"]>()(
  z.object({
    /** The button's words in full ("Approve the behaviour", "Sign contract v2"); never an ellipsis. */
    label: z.string(),
    kind: z.enum(["open", "retry", "run_again", "rerun_simulation", "edit", "stop", "unarchive"]),
    /** With kind "open": where the step is committed. "contract" is the Contract page. */
    tab: z.enum(["foryou", "simulate", "contract"]).nullable(),
    /** The anchor there: "approve", "sign", "question:<id>", "nologic", "cr:<CR id>". */
    at: z.string().nullable(),
    contract_version: z.number().nullable(),
    /** The caller's own step; false is a quiet look. */
    primary: z.boolean(),
  }),
);
export type StageAction = z.infer<typeof StageAction>;

const Step = z.enum(["understand", "simulate", "approve", "contract"]);
export type StageStep = z.infer<typeof Step>;

export const CrStage = declared<Schemas["CrStage"]>()(
  z.object({
    step: Step,
    state: z.enum(["running", "action", "waiting", "done", "failed", "stopped"]),
    label: z.string(),
    /** The state's mark: the track's current step, the now row's icon and the row's. */
    mark: z.enum([
      "turn",
      "running",
      "waiting",
      "failed",
      "stopped_run",
      "closed",
      "rejected",
      "done",
      "unheld",
    ]),
    /** One meta line, never a time: the web adds `since`. */
    detail: z.string().nullable(),
    /** Running: the start (the timer). Otherwise when this state began. */
    since: z.string().nullable(),
    /** The words before `since` ("asked", "sent"): `<detail> · <since_lead> <since>`; null puts
     * the time first, `<since> · <detail>`. */
    since_lead: z.string().nullable(),
    agent: z.enum(["LOGIQ", "PROTOLAB", "PACTIQ"]).nullable(),
    action: StageAction.nullable(),
    /** Only Edit request beside Try again, or Run again as written beside Edit request. */
    secondary: StageAction.nullable(),
    /** Always four, in order. */
    steps: z.array(z.object({ key: Step, state: z.enum(["done", "current", "ahead"]) })),
  }),
);
export type CrStage = z.infer<typeof CrStage>;
