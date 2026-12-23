// Who a question is with, in plain words (ADR 0010 §6, ADR 0014 §3), for the question card, the inbox
// and Conversation. People and departments by name; never a role slug. The card's view comes from the
// question's status and who is looking: the API sends people, the department and the caller's flags,
// and the web owns the words.
import { formatAt, formatWhen } from "@/lib/dates";
import { outputLabel } from "@/features/contract/helpers";
import { formatFigure } from "@/lib/numbers";
import { firstName, names, possessive } from "./helpers";
import type { Card, Question } from "./schemas";

/** "Finance", "Finance and Sales Ops", "Finance, Sales Ops and IT". */
export function andList(words: readonly string[]): string {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words.at(-1) ?? ""}`;
}

/**
 * - `own`: the requester's to answer (intent, or a department of theirs);
 * - `proposal`: the requester's, with a department suggested (ADR 0010 §2);
 * - `department`: the requester, on a question already with a department or a person;
 * - `stated`: the requester, on the answer they stated for a department;
 * - `signer`: a sign-off person of its department, who answers or assigns it (ADR 0014 §3);
 * - `assignee`: the person a sign-off person assigned it to;
 * - `holder`: someone else it was routed to (a person asked by name);
 * - `approval`: someone asked to approve the requester's stated answer;
 * - `member`: someone in its department it isn't with: they see it, and can't answer it.
 */
export type QuestionView =
  | "own"
  | "proposal"
  | "department"
  | "stated"
  | "signer"
  | "assignee"
  | "holder"
  | "approval"
  | "member";

/** The requester's own views. */
function ownerView(q: Question, me: string): QuestionView {
  if (q.status === "proposed") return "proposal";
  if (q.status === "stated") return "stated";
  return q.routed_to.some((p) => p.id !== me) ? "department" : "own";
}

export function viewOf(q: Question, me: string | null, owner: string | undefined): QuestionView {
  if (me && me === owner) return ownerView(q, me);
  if (q.status === "stated") return "approval";
  if (me && q.assignee?.id === me) return "assignee";
  if (q.can_assign) return "signer";
  // Someone in the department it isn't with sees it read only; until we know who's looking, or on a
  // question with no department, it's theirs as the API sent it.
  const mine = !me || q.routed_to.some((p) => p.id === me);
  return mine || !q.department ? "holder" : "member";
}

/** The question's department by name; null for the requester's own. */
export const forWhom = (q: Question) => q.department?.name ?? null;

/** "Priya", "Priya and Tomás", "Priya, Tomás and Marcus": first names in a sentence. */
export const firstNames = (people: { display_name: string }[]) =>
  andList(people.map((p) => firstName(p.display_name)));

/** The requester's stated answer on a question: the one its stated decision came from. */
export function statedAnswer(q: Question) {
  const by = q.decision?.by?.id;
  return q.answers.find((a) => a.person.id === by) ?? null;
}

/** Conversation's line after a question: "asks you; needs Finance", "asks you, for Finance", "asked
 * Priya Shah · Finance". */
export function askedLine(
  q: Question,
  me: string | null,
  owner: { id: string; display_name: string } | undefined,
): string {
  const role = forWhom(q);
  const ownerIsMe = Boolean(me && me === owner?.id);
  const requester = ownerIsMe ? "you" : firstName(owner?.display_name ?? "the requester");
  if (q.status === "proposed") return `asks ${requester}${role ? `; needs ${role}` : ""}`;
  const others = q.routed_to.filter((p) => p.id !== owner?.id);
  if (others.length > 0) return withOthers(others, me, role);
  if (q.routed_to.length > 0 || !role) return `asks ${requester}`;
  return `for ${role}; nobody in ${role} signs off yet`;
}

/** A question with people other than the requester: "asks you, for …" or "asked Priya Shah · …". */
function withOthers(
  others: { id: string; display_name: string }[],
  me: string | null,
  role: string | null,
) {
  const tail = role ? ` · ${role}` : "";
  if (me && others.some((p) => p.id === me)) return `asks you${role ? `, for ${role}` : ""}`;
  return `asked ${names(others)}${tail}`;
}

type Asked = Extract<Card, { kind: "waiting" }>["open"][number];

export interface WaitGroup {
  /** Who it waits on: one person, or everyone a department's question went to. */
  people: { id: string; display_name: string }[];
  key: string;
  /** The department of the first question waiting on them; null for the requester's own. */
  department: { name: string } | null;
  /** When they were first asked; null when no time is on record. */
  since: string | null;
  questions: Asked[];
}

const earliest = (a: string | null, b: string | null) => (!a ? b : !b ? a : a < b ? a : b);

/** The owner's waiting list (ADR 0010 §6): one group per person (or the people one question went to
 * together) asked for an answer, oldest first, and the approvals asked of departments. Nobody asked
 * is the Assign card's, not this list's. */
export function groupWaiting(open: Asked[]): { groups: WaitGroup[]; approvals: Asked[] } {
  const groups = new Map<string, WaitGroup>();
  for (const q of open.filter((o) => o.waiting_for === "answer" && o.asked.length > 0)) {
    const key = q.asked.map((p) => p.id).join();
    const group = groups.get(key);
    if (group) {
      group.questions.push(q);
      group.since = earliest(group.since, q.asked_at);
    } else {
      groups.set(key, {
        people: q.asked,
        key,
        department: q.department,
        since: q.asked_at,
        questions: [q],
      });
    }
  }
  const order = (g: WaitGroup) => g.since ?? "~"; // no time sorts last
  return {
    groups: [...groups.values()].sort((a, b) => order(a).localeCompare(order(b))),
    approvals: open.filter((o) => o.waiting_for === "approval" && o.asked.length > 0),
  };
}

/** "Approve Sofia's answer for Finance", "LOGIQ asks you, for Finance", or "LOGIQ asks you". */
function inboxTitle(view: QuestionView, role: string | null, by: string | null): string {
  if (by) return `Approve ${possessive(by)} answer for ${role ?? "the request"}`;
  const yours = view === "own" || view === "proposal" || !role;
  return yours ? "LOGIQ asks you" : `LOGIQ asks you, for ${role}`;
}

/** An inbox card's words (ADR 0010 §6): its title, its link's verb, the department a proposal needs,
 * and an approval's stated answer. */
export function inboxWords(q: Question, me: string | null, owner: string) {
  const view = viewOf(q, me, owner);
  const role = forWhom(q);
  const stated = view === "approval" ? statedAnswer(q) : null;
  const by = stated ? firstName(stated.person.display_name) : null;
  return {
    title: inboxTitle(view, role, by),
    verb: view === "proposal" ? "Open" : by ? "Review" : "Answer",
    needs: view === "proposal" ? role : null,
    stated: by && q.decision ? { by, value: q.decision.value } : null,
  };
}

// -- the routing strip's words, where it only says something (ADR 0010 §6) ----------------------

/** The strip's icon: a department, a dashed circle (stated), a clock (waiting), a split (a close
 * call), or a person. */
export type StripIcon = "building" | "dashed" | "clock" | "split" | { person: string };
export interface StripWords {
  icon: StripIcon;
  title: string;
  meta: string;
}

const LATER = "approves it once the request is clear, before the contract is final.";

// A close call between PROTOLAB's two runs (ADR 0012 §12.8).

/** A close call's key: `reading.<system id>` (`core/cr/options.py` READING). */
export const isCloseCall = (key: string) => key.startsWith("reading.");

// No "within 2 points": the API sends no score here, and a close call may come from no evaluation.
const CLOSE_CALL: StripWords = {
  icon: "split",
  title: "A close call between PROTOLAB's two runs.",
  meta: "Their figures differ and no score settles it, so you decide. Figures are from the sandbox.",
};

type Value = boolean | number | string | null;

/** A sandbox output's exact value with its unit, never rounded. */
function exactFigure(value: Value, unit: string | null): string {
  const f = formatFigure(value, unit, { output: true });
  return f.exact ?? f.text;
}
interface Priced {
  figure: Value;
  unit: string | null;
  cases: { scenario: string; output: string; figure: Value; unit: string | null; to_be: boolean }[];
  differ: number | null;
  of: number | null;
}

/** A reading's sandbox figures, as the API priced them: "2 of 7 cases change · Payout $19,200.00 on
 * S3 · today $1,800.00 on S5", naming an output where it changes; a case where only today's figure
 * differs (`to_be` false) says "today", so it never reads as after the change. A row priced before
 * `cases` existed reads "$19,200.00 on the first case the runs differ on". Each figure is exact,
 * never rounded: the business chooses between these readings (CR-1063). */
export function readingFigure(priced: Priced) {
  if (priced.cases.length === 0)
    return `${exactFigure(priced.figure, priced.unit)} on the first case the runs differ on`;
  const parts =
    priced.differ !== null && priced.of !== null
      ? [`${String(priced.differ)} of ${String(priced.of)} cases change`]
      : [];
  priced.cases.forEach((c, i) => {
    const named = priced.cases[i - 1]?.output !== c.output ? `${outputLabel(c.output)} ` : "";
    const today = c.to_be ? "" : "today ";
    parts.push(`${named}${today}${exactFigure(c.figure, c.unit)} on\u00a0${c.scenario}`); // "on S3" never splits
  });
  return parts.join(" · ");
}

/** The requester on a question already with a department: who it waits on, since when. */
function waitingWords(q: Question, owner: string | undefined, words: string): StripWords {
  const others = q.routed_to.filter((p) => p.id !== owner);
  const waiting = firstNames(others);
  const since = q.asked_at ? ` since ${formatWhen(q.asked_at)}` : "";
  const first = others.length > 1 ? "any of them answers" : `${waiting} answers`;
  return {
    icon: "clock",
    title: `Waiting on ${waiting}${since}. You can answer it yourself.`,
    meta: `Your answer counts for this request now. ${words} ${LATER} If ${first} first, theirs decides.`,
  };
}

/** A holder asked to approve the requester's stated answer. */
function approvalWords(q: Question): StripWords | null {
  const stated = statedAnswer(q);
  if (!stated) return null;
  const dept = forWhom(q) ?? "the request";
  return {
    icon: { person: stated.person.display_name },
    title: `${firstName(stated.person.display_name)} answered this for ${dept}. Approve it, or choose another answer.`,
    meta: `Answered ${formatAt(stated.at)}. Until you approve it, it counts for this request only.`,
  };
}

/** The strip for the requester answering for a department (`proposal` after I'll answer, or
 * `stated`), the requester on a department's question, and a holder's approval; `approver` is who
 * approves the requester's answer ("Priya", or the department). Null for the other views. */
export function stripWords(
  q: Question,
  view: QuestionView,
  a: { owner: string | undefined; approver: string },
): StripWords | null {
  const words = forWhom(q) ?? "the request";
  if (view === "proposal" || view === "stated")
    return {
      icon: "dashed",
      title: `You're answering for ${words}.`,
      meta: `Your answer counts for this request now. ${a.approver} ${LATER}`,
    };
  if (view === "department") return waitingWords(q, a.owner, words);
  if (view === "approval") return approvalWords(q);
  return isCloseCall(q.key) ? CLOSE_CALL : null;
}

/** Ask refused with a 409, from the question read again: "Priya Shah answered D1 at 17:05, so it
 * isn't waiting any more." */
export function notWaiting(q: Question, owner: string | undefined): string {
  const [latest] = q.answers
    .filter((x) => x.person.id !== owner)
    .sort((x, y) => y.at.localeCompare(x.at));
  if (!latest) return `${q.label} isn't waiting on you any more.`;
  return `${latest.person.display_name} answered ${q.label} ${formatAt(latest.at)}, so it isn't waiting any more.`;
}

interface Mention {
  department: { name: string } | null;
  person: { display_name: string } | null;
  asked: string[];
}

/** Who a reply mentioned: a department or a person by name; an older reply named roles, and reads as
 * "a department" (events are never rewritten, ADR 0014 §1). */
export const mentionName = (m: Mention) =>
  m.department?.name ?? m.person?.display_name ?? "a department";

/** After "Mentioned Finance" on a reply: " · asked Priya Shah D1 and D4" (who those questions went
 * to), or " · nothing was waiting on them, so Finance was told". */
export function mentionWords(m: Mention, questions: Question[], owner: string | undefined): string {
  if (m.asked.length === 0) {
    const told = m.person ? `${m.person.display_name} was told` : `${mentionName(m)} was told`;
    return ` · nothing was waiting on them, so ${told}`;
  }
  const people = new Map(
    questions
      .filter((q) => m.asked.includes(q.label))
      .flatMap((q) => q.routed_to)
      .filter((p) => p.id !== owner)
      .map((p) => [p.id, p] as const),
  );
  const who = people.size > 0 ? `${names([...people.values()])} ` : "";
  return ` · asked ${who}${andList(m.asked)}`;
}

// -- department questions, for the people in the department (ADR 0014 §3) -------------------------

/** "Priya Shah or Tomás Ferreira". */
const orList = (people: { display_name: string }[]) => {
  const all = people.map((p) => p.display_name);
  return all.length > 1 ? `${all.slice(0, -1).join(", ")} or ${all.at(-1) ?? ""}` : (all[0] ?? "");
};

/** A sign-off person's strip: answer it, or assign it; who else signs off decides with them. */
export function signerWords(q: Question, others: { display_name: string }[]): StripWords {
  const dept = forWhom(q) ?? "your department";
  const also =
    others.length > 0
      ? `${names(others)} ${others.length > 1 ? "sign" : "signs"} off for ${dept} too; whoever answers first decides for ${dept}.`
      : `Whoever answers it decides for ${dept}.`;
  return {
    icon: "building",
    title: `${dept}'s question. Answer it, or assign it to someone in ${dept}.`,
    meta: also,
  };
}

/** The assignee's strip: who assigned it and when (if on record), that they answer it for the
 * department, and may sign for it. */
export function assigneeWords(q: Question, crId: string | undefined): StripWords {
  const dept = forWhom(q) ?? "its department";
  const cr = crId ?? "the request";
  return {
    icon: "building",
    title:
      q.assigned_by && q.assigned_at
        ? `${q.assigned_by.display_name} assigned this to you · ${formatWhen(q.assigned_at)}. You answer it for ${dept}.`
        : `This was assigned to you. You answer it for ${dept}.`,
    meta: `Answering ${q.label} decides it for ${dept}, and you can sign ${cr} for ${dept} at sign-off. One signature counts for ${dept}.`,
  };
}

/** Someone in the department it isn't with: who it waits on; they see it, and can't answer it. */
export function memberWords(q: Question, signers: { display_name: string }[]): StripWords {
  const dept = forWhom(q) ?? "its department";
  const asked = q.asked_at ? `Asked ${formatWhen(q.asked_at)}. ` : "";
  const title = q.assignee
    ? `Waiting for ${q.assignee.display_name}, who answers it for ${dept}.`
    : signers.length > 0
      ? `Waiting for ${dept}'s sign-off: ${orList(signers)} answers it, or assigns it to someone in ${dept}.`
      : `Waiting for ${dept}: nobody signs off for it yet.`;
  return {
    icon: "clock",
    title,
    meta: `${asked}You're in ${dept}, so you can see it; only a sign-off person, or whoever they assign, answers.`,
  };
}
