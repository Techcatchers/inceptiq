// The follow-up notices' words: pure,
// from the API's fields only. The web never works out a recipient, `whole`, a count or the
// follow-up's state; it words them, as LineageBanner does. A title quoted mid-sentence drops its full
// stop. Who signed the parent isn't on the card, so the started card's signers are "whoever signed".
import { leftOutWords } from "@/features/simulate/inherited";
import { possessive } from "./helpers";
import type { LeftOut, NoticeCard, ReplacedCard, StartedCard } from "./notice-schemas";
import { andList } from "./question-words";

const plural = (n: number, one: string, many = `${one}s`) => `${String(n)} ${n === 1 ? one : many}`;

/** "Pay 10% instead of 8% on deals over $500,000", for inside a sentence. */
export const quoted = (title: string) => title.trim().replace(/[.。]$/, "");

const labels = (systems: ReplacedCard["systems"]) => andList(systems.map((s) => s.label));

/** The card's heading, and the bell row's link. */
export function noticeTitle(card: NoticeCard): string {
  if (card.kind === "follow_up_started")
    return `${card.follow_up.requester.display_name} is changing your request in ${card.follow_up.cr}`;
  const verb = card.yours === "signer" ? "signed" : "approved";
  if (card.changed.length > 0)
    return `${card.by.cr} changes ${plural(card.changed.length, "scenario")} you ${verb}`;
  const who = card.yours === "signer" && card.signed_for ? card.signed_for.name : "you";
  return `${card.by.cr} changes nothing ${who} ${verb}`;
}

/** The bell row's meta line, under its link; with `archivedAt`, it follows "Archived <when> · ". */
export function noticeMeta(card: NoticeCard): { text: string; archivedAt: string | null } {
  if (card.kind === "follow_up_started") {
    const f = card.follow_up;
    if (f.archived)
      return f.archived_at
        ? { text: "the change is paused", archivedAt: f.archived_at }
        : { text: "Archived · the change is paused", archivedAt: null };
    return {
      text: `Contract v${String(card.version)} stays in force until ${f.cr}'s is approved`,
      archivedAt: null,
    };
  }
  const base = card.whole
    ? `${card.by.cr}'s contract replaces contract v${String(card.version)}`
    : `${labels(card.systems)} ${card.systems.length === 1 ? "is" : "are"} checked against ${card.by.cr}'s contract now`;
  const out = card.left_out.length;
  return { text: out ? `${base} · ${plural(out, "scenario")} left out` : base, archivedAt: null };
}

/** The Open button's words and where it goes. */
export function noticeOpen(card: NoticeCard): string {
  return card.kind === "follow_up_started"
    ? `Open ${card.follow_up.cr}`
    : `Open ${card.by.cr}'s contract v${String(card.by.version)}`;
}

/** The started card's sentence on who approves and signs, naming the departments that signed the
 * parent's version (the API's `signers`); the second half is left out when none did (approved alone). */
export function whoSigns(card: StartedCard): string {
  const first = `${card.follow_up.requester.display_name} approves its behaviour, and the departments it involves sign it.`;
  const names = card.signers.map((d) => d.name);
  if (names.length === 0) return first;
  const they = names.length === 1 ? "it signs" : "they sign";
  const who =
    names.length === 1
      ? names.join("")
      : `${names.slice(0, -1).join(", ")} or ${names.at(-1) ?? ""}`;
  return `${first} If it changes a scenario ${who} signed here, ${they} it too.`;
}

/** "Mei Chen's CR-1061, “…”, was approved for development. Its contract v1 replaces …": the parts
 * around the CR's link. */
export function replacedLead(card: ReplacedCard): { before: string; after: string } {
  const what = card.whole
    ? `this whole contract, for ${labels(card.systems)}`
    : `contract v${String(card.version)} for ${labels(card.systems)}`;
  return {
    before: `${possessive(card.requester.display_name)} `,
    after: `, “${quoted(card.by.title)}”, was approved for development. Its contract v${String(card.by.version)} replaces ${what}.`,
  };
}

/** "All 9 scenarios you signed for ERPNext stay the same.", or "8 of the 9 …". */
function sameStrong(card: ReplacedCard): string {
  const total = card.same + card.left_out.length + card.changed.length;
  const verb = card.yours === "signer" ? "signed" : "approved";
  const where = card.whole ? "" : ` for ${labels(card.systems)}`;
  const stay = card.same === 1 ? "stays" : "stay";
  if (card.same < total)
    return `${String(card.same)} of the ${String(total)} scenarios you ${verb}${where} ${stay} the same.`;
  const all = card.same === 1 ? "The scenario" : `All ${String(total)} scenarios`;
  return `${all} you ${verb}${where} ${stay} the same.`;
}

/** The Check fact: the scenarios re-asserted unchanged, in bold, then why nobody was asked. Null with
 * none the same. */
export function sameFact(card: ReplacedCard): { strong: string; rest: string } | null {
  if (card.same === 0) return null;
  const lead = `${card.by.cr}'s contract re-asserts ${card.same === 1 ? "it" : "them"} with the same figures`;
  if (card.yours === "requester") {
    const added = card.added ? `, and adds ${String(card.added)} of its own` : "";
    return { strong: sameStrong(card), rest: `${lead}${added}.` };
  }
  const who = card.signed_for ? `${card.signed_for.name} wasn't` : "you weren't";
  return { strong: sameStrong(card), rest: `${lead}, so ${who} asked to sign it.` };
}

/** The FileText fact: the systems still checked against the parent's version. Null when none. */
export function keptFact(card: ReplacedCard): string | null {
  if (card.kept.length === 0) return null;
  const how = card.yours === "signer" ? "as you signed it" : "as it was signed";
  return `${labels(card.kept)} ${card.kept.length === 1 ? "is" : "are"} still checked against contract v${String(card.version)}, which stays ${how}.`;
}

/** One CircleMinus fact: which signed scenario isn't checked any more, then why (Simulate's words
 * for the reason, reused). A moved field is named in code, between `before` and `after`. */
export function leftOutFact(
  left: LeftOut,
  cr: string,
): { strong: string; before: string; field: string | null; after: string } {
  const strong = left.title
    ? `${left.signed_id}, “${quoted(left.title)}”, isn't checked any more.`
    : `${left.signed_id} isn't checked any more.`;
  const named = ` ${cr}'s contract names it as left out.`;
  const cant = ", so the case can't run against it.";
  if (left.reason === "schema_moved")
    return left.field
      ? { strong, before: `${cr}'s record has no `, field: left.field, after: `${cant}${named}` }
      : {
          strong,
          before: `${cr}'s record no longer has a field it needs${cant}${named}`,
          field: null,
          after: "",
        };
  const why =
    left.reason === "outputs_gone"
      ? `It shares no output with ${cr}'s change.`
      : leftOutWords(left.reason).text;
  return { strong, before: `${why}${named}`, field: null, after: "" };
}

/** The PenLine fact, the requester's only: the scenarios that changed. Null when none did. */
export function changedFact(card: ReplacedCard): string | null {
  const n = card.changed.length;
  if (n === 0) return null;
  return `${andList(card.changed)} ${n === 1 ? "changes" : "change"}: see ${n === 1 ? "it" : "them"} on ${card.by.cr}'s contract.`;
}
