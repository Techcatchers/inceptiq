// Home's starter suggestions (ADR 0009 §6), validated at the boundary with zod and tied to the
// generated types (`declared`): the stored set, each citing what it touches, and the state of the
// project's last run.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

const Touch = declared<Schemas["Touch"]>()(
  z.object({
    /** `model`, `module` or `line_item` (planning), `file` or `function`. */
    kind: z.string(),
    label: z.string(),
    /** The model, repo or file it sits in. */
    parent: z.string().nullable(),
  }),
);
export type Touch = z.infer<typeof Touch>;

const Suggestion = declared<Schemas["SuggestionOut"]>()(
  z.object({
    id: z.string(),
    text: z.string(),
    change_type: z.enum(["config_value", "logic_change", "new_capability"]),
    why: z.string(),
    touches: z.array(Touch),
  }),
);
export type Suggestion = z.infer<typeof Suggestion>;

export const Suggestions = declared<Schemas["SuggestionsOut"]>()(
  z.object({
    state: z.enum(["ready", "preparing", "failed"]),
    generated_at: z.string().nullable(),
    failed_at: z.string().nullable(),
    items: z.array(Suggestion),
  }),
);
export type Suggestions = z.infer<typeof Suggestions>;
