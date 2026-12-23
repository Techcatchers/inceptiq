// The contract's events on the Timeline (ADR 0012 §8.6), in words: the version and the signer's
// department come from the event, never a figure of the web's.
import type { TimelineEvent } from "./schemas";

/** Who a signature was for: the department; an older event named a role, and says nothing here. */
const signedFor = (event: TimelineEvent) => event.department?.name ?? null;

/** The Timeline's routing events in words: a department or person asked ("Sofia Lindqvist asked
 * Finance about D1"), or a question assigned; null for any other event. An older event named roles,
 * and reads as "a department" (events are never rewritten, ADR 0014 §1). */
export function routedText(event: TimelineEvent): string | null {
  const label = event.question_label;
  if (event.type === "department_asked") {
    const who = event.department?.name ?? event.person?.display_name ?? "a department";
    return `${event.actor.name} asked ${who}${label ? ` about ${label}` : ""}`;
  }
  if (event.type !== "question_assigned") return null;
  return `${event.actor.name} assigned ${label ?? "a question"} to ${event.person?.display_name ?? "someone"}`;
}

/** "contract v2", or "the contract" when the event carries no version. */
const contractName = (event: TimelineEvent) =>
  event.version === null ? "the contract" : `contract v${String(event.version)}`;

/** The contract's and kept records' events (ADR 0012 §8.6, §4) in words, and a message for anything else. */
export function laterEventText(event: TimelineEvent): string {
  const name = contractName(event);
  const forWho = signedFor(event);
  switch (event.type) {
    case "contract_built":
      return `${event.actor.name} built ${name}`;
    case "contract_signed":
      return `${event.actor.name} signed ${name}${forWho ? ` for ${forWho}` : ""}`;
    case "contract_superseded":
      return `${name.charAt(0).toUpperCase()}${name.slice(1)} was replaced: the behaviour changed`;
    case "conformance_run":
      return event.reason ?? `Checks run on ${name}`;
    case "record_kept": // ADR 0012 §4 Keep: the record joins the CR's scenarios
      return `${event.actor.name} kept a record as a scenario`;
    case "record_removed":
      return `${event.actor.name} removed a kept record`;
    default:
      return `Message from ${event.actor.name}`;
  }
}
