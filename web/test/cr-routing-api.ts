// The CR-1042 world's ADR 0010 and ADR 0014 routes, for test/cr-api.ts: D4 requester-first, and
// Compensation's question. `proposal`: LOGIQ proposes Compensation to Sofia, who Asks
// (ask_department) or answers it herself; `asked`: its people have it; `stated`: Sofia answered it for
// Compensation, Lena is asked to approve; `signoff`: with Compensation's sign-off person, Lena, who
// may assign it to Tomás (`assignee`). Plus the departments and people mentioned on Home (`autoRoute`,
// `autoRoutePeople`), Joel's
// Mentioned card, and every body the routes received (`sent`), for the specs to assert on.
import { at, CR_ID, d4, D4_DECISION, LENA, PID, SOFIA } from "./cr1042";
import { conversation, entry } from "./cr1042-tabs";
import { PEOPLE, type S } from "./fixtures";
import { DEPARTMENT_REFS, dept } from "./departments";

type Reply = { status: number; body?: unknown };

export interface RoutingWorld {
  user: string;
  /** `decided`: Lena approved Sofia's stated answer, choosing another. */
  routing?: "proposal" | "asked" | "stated" | "decided" | "signoff";
  /** The requester's approval closed it alone (ADR 0014 §4), with the floors that matched nobody. */
  approvedAlone?: S["ApprovedAlone"];
  /** On `signoff`: who Lena assigned D4 to. */
  assignee?: S["PersonRef"];
  /** The departments chosen on Home, by name (ADR 0010 §4). */
  autoRoute?: string[];
  /** The people mentioned on Home (ADR 0014). */
  autoRoutePeople?: S["PersonRef"][];
  /** Sofia mentioned HR and Legal in a reply that asked nothing of it. */
  mentioned?: boolean;
  /** Bodies the create, message, department and answer routes received, oldest first. */
  sent?: { path: string; body: unknown }[];
  /** Replies posted with routing on, as Conversation shows them. */
  said?: S["Entry"][];
}

const SOFIA_LOGIN = "sofia.lindqvist";
const LENA_LOGIN = "lena.brandt";
const TOMAS_LOGIN = "tomas.ferreira";
const D4 = "Q-1042-05";
const ref = (login: string): S["PersonRef"] => {
  const p = PEOPLE.find((x) => x.login === login);
  return { id: p?.id ?? login, display_name: p?.display_name ?? login };
};
const FINANCE = [LENA, ref("tomas.ferreira"), ref("marcus.delaney")];
const AISHA = ref("aisha.karim");

const sofiaAnswer: S["AnswerOut"] = {
  person: SOFIA,
  option_id: "accelerator",
  other_text: null,
  at: at("10:20"),
  card_version: 3,
};

/** D4 as the scenario has it, for the signed-in person. */
export function d4Routed(w: RoutingWorld): S["QuestionOut"] {
  const base = d4(null);
  const owner = w.user === SOFIA_LOGIN;
  if (w.routing === "proposal")
    return {
      ...base,
      status: "proposed",
      routed_to: [SOFIA],
      can_ask_department: owner,
      mentionable: owner,
    };
  if (w.routing === "asked") return { ...base, routed_to: FINANCE, can_ask_department: owner };
  if (w.routing === "signoff") {
    const assignee = w.assignee ?? null;
    return {
      ...base,
      routed_to: assignee ? [assignee] : [LENA],
      assignee,
      assigned_by: assignee ? LENA : null,
      assigned_at: assignee ? at("10:12") : null,
      can_assign: w.user === LENA_LOGIN,
    };
  }
  if (w.routing === "decided") {
    const lena = { ...sofiaAnswer, person: LENA, option_id: "cap", at: at("10:45") };
    const decision = { ...D4_DECISION.decision, value: "A cap: no commission above 100% of quota" };
    return {
      ...base,
      status: "confirmed",
      routed_to: [LENA],
      my_answer: owner ? sofiaAnswer : null,
      answers: [sofiaAnswer, lena],
      decision: { ...decision, at: at("10:45") },
    };
  }
  return {
    ...base,
    status: "stated",
    routed_to: [LENA],
    asked_at: at("10:41"),
    my_answer: owner ? sofiaAnswer : null,
    answers: [sofiaAnswer],
    decision: {
      id: "D-0154",
      value: "An accelerator: 1.5× the rate above 100% of quota",
      by: SOFIA,
      at: at("10:20"),
      reused_from: null,
      awaiting: dept("Compensation"),
    },
  };
}

const asked = (
  q: Pick<S["Asked"], "question_id" | "label" | "text" | "department">,
  who: S["PersonRef"][],
  when: string,
): S["Asked"] => ({ ...q, asked: who, asked_at: at(when), waiting_for: "answer" });

const D4_ROW = {
  question_id: D4,
  label: "D4",
  text: "What happens to the rate once a rep's quarter passes quota?",
  department: dept("Compensation"),
};
const D1_ROW = {
  question_id: "Q-1042-01",
  label: "D1",
  text: "A deal booked in Q4 closes in Q1. Which policy pays its commission?",
  department: dept("Compensation"),
};
const D2_ROW = {
  question_id: "Q-1042-02",
  label: "D2",
  text: "DL-4471 was cut to $225,000 after it closed. Which amount pays commission?",
  department: dept("Sales Operations"),
};

function waiting(open: S["Asked"][]): S["WaitingCard"] {
  return { kind: "waiting", answered: 3, total: 5, open, unsigned: [] };
}

/** get_cr's ADR 0010 fields. */
function routingCr(w: RoutingWorld, cr: S["CrOut"]): S["CrOut"] {
  const unapproved: S["Unapproved"][] =
    w.routing === "stated"
      ? [
          {
            question_id: D4,
            label: "D4",
            department: dept("Compensation"),
            asked: [LENA],
            asked_at: at("10:41"),
          },
        ]
      : [];
  const auto_route_departments = (w.autoRoute ?? []).map(dept);
  return {
    ...cr,
    auto_route_departments,
    auto_route_people: w.autoRoutePeople ?? [],
    unapproved,
    approved_alone: w.approvedAlone ?? null,
  };
}

/** Sofia's For you in each scenario. */
const OWNER_CARDS: Record<
  NonNullable<RoutingWorld["routing"]>,
  (q: S["QuestionOut"]) => S["ForYou"]["cards"]
> = {
  proposal: (q) => [
    { kind: "question", question: q },
    waiting([asked(D2_ROW, [AISHA], "09:30"), asked(D4_ROW, [SOFIA], "09:41")]),
  ],
  asked: () => [waiting([asked(D4_ROW, FINANCE, "10:02"), asked(D1_ROW, FINANCE, "10:03")])],
  stated: (q) => [
    { kind: "answered", question: q },
    waiting([{ ...asked(D4_ROW, [LENA], "10:41"), waiting_for: "approval" }]),
  ],
  decided: (q) => [{ kind: "answered", question: q }],
  signoff: () => [waiting([asked(D4_ROW, [LENA], "10:02")])],
};

/** On `signoff`: Lena's and Tomás's For you. Tomás is in Compensation: a department card until it's
 * assigned to him. Null for anyone else. */
function signoffForYou(w: RoutingWorld, q: S["QuestionOut"]): S["ForYou"] | null {
  if (w.routing !== "signoff" || w.user === SOFIA_LOGIN) return null;
  if (w.user === TOMAS_LOGIN && !w.assignee) {
    const department = dept("Compensation");
    const card: S["DepartmentCard"] = {
      kind: "department",
      department,
      question_labels: ["D4"],
      assignee: null,
    };
    return { acting_as: "Compensation", cards: [card] };
  }
  return { acting_as: "Compensation", cards: [{ kind: "question", question: q }] };
}

/** For you in each scenario; null where the rest of the world answers. */
function routingForYou(w: RoutingWorld): S["ForYou"] | null {
  if (w.mentioned && w.user === "joel.mensah") {
    const text = "Does HR need to see the new accelerator before it goes out?";
    const card: S["MentionedCard"] = {
      kind: "mentioned",
      by: SOFIA,
      department: dept("HR & Legal"),
      person: null,
      text,
      at: at("10:05"),
    };
    return { acting_as: "HR & Legal", cards: [card] };
  }
  const q = d4Routed(w);
  if (w.user === SOFIA_LOGIN && w.routing) {
    const cards = OWNER_CARDS[w.routing](q);
    return { acting_as: "requirement owner", cards };
  }
  if (w.routing === "stated" && w.user === LENA_LOGIN)
    return { acting_as: "Compensation", cards: [{ kind: "question", question: q }] };
  return signoffForYou(w, q);
}

/** The inbox: Lena's approval, or Sofia's proposal; null where the rest of the world answers. */
function routingInbox(w: RoutingWorld, title: string): S["InboxItem"][] | null {
  const mine =
    (w.routing === "stated" && w.user === LENA_LOGIN) ||
    (w.routing === "proposal" && w.user === SOFIA_LOGIN) ||
    (w.routing === "signoff" && w.user !== SOFIA_LOGIN);
  if (!w.routing) return null;
  if (!mine) return [];
  const item = { cr_id: CR_ID, project_id: PID, cr_title: title, cr_text: "", raised_by: SOFIA };
  // Tomás sees Compensation's D4 read only until it's assigned to him (ADR 0014 §3).
  const can_answer = w.routing !== "signoff" || Boolean(w.assignee);
  return [{ ...item, can_answer, raised_at: at("09:02"), question: d4Routed(w) }];
}

function answer(w: RoutingWorld, body: S["AnswerIn"]): Reply {
  if (w.routing === "stated" && w.user === LENA_LOGIN) {
    const saved = { ...sofiaAnswer, person: LENA, option_id: body.option_id ?? null };
    w.routing = undefined;
    return { status: 200, body: d4({ ...saved, other_text: body.other_text ?? null }) };
  }
  if (w.routing === "proposal" && w.user === SOFIA_LOGIN) {
    w.routing = "stated";
    return { status: 200, body: d4Routed(w) };
  }
  return { status: 403, body: { detail: "D4 isn't waiting on you." } };
}

/** Lena assigns D4 to someone in Compensation (ADR 0014 §3). */
function assign(w: RoutingWorld, body: S["AssignIn"]): Reply {
  if (w.routing !== "signoff" || w.user !== LENA_LOGIN)
    return { status: 403, body: { detail: "Only a sign-off person assigns it." } };
  const person = PEOPLE.find((p) => p.id === body.person_id);
  if (!person) return { status: 422, body: { detail: "They aren't in Compensation." } };
  w.assignee = { id: person.id, display_name: person.display_name ?? person.login };
  return { status: 200, body: d4Routed(w) };
}

function department(w: RoutingWorld): Reply {
  if (w.user !== SOFIA_LOGIN)
    return { status: 403, body: { detail: "Only the requirement owner asks a department." } };
  if (w.routing !== "proposal" && w.routing !== "asked")
    return { status: 409, body: { detail: "Lena Brandt answered D4 at 10:05." } };
  w.routing = "asked";
  return { status: 200, body: d4Routed(w) };
}

/** A reply with mentions: a mention of Compensation asks D4 while it's proposed (as Ask does), a
 * person mentioned is told, and the reply shows in Conversation with what each mention asked. */
function mention(w: RoutingWorld, body: S["ReplyIn"]): null {
  const compensation = dept("Compensation");
  const mentions = body.mentions.map((m) => {
    const department = DEPARTMENT_REFS.find((d) => d.id === m.department_id) ?? null;
    const known = PEOPLE.find((p) => p.id === m.person_id);
    const person = known ? { id: known.id, display_name: known.display_name ?? known.login } : null;
    const asks = w.routing === "proposal" && department?.id === compensation.id;
    return { department, person, roles: [], asked: asks ? ["D4"] : [] };
  });
  if (mentions.some((m) => m.asked.length > 0)) w.routing = "asked";
  const sofia = { kind: "person" as const, id: SOFIA.id, name: SOFIA.display_name, role: null };
  const said = entry([90 + (w.said?.length ?? 0), "10:50", null, body.text], sofia, { mentions });
  w.said = [...(w.said ?? []), said];
  return null; // the rest of the world answers the post itself
}

function conversationOf(w: RoutingWorld): Reply {
  const swap = (q: S["QuestionOut"]) => (q.id === D4 ? d4Routed(w) : q);
  const entries = conversation(false).map((e) => ({ ...e, questions: e.questions.map(swap) }));
  return { status: 200, body: [...entries, ...(w.said ?? [])] };
}

/** D4's own routes: Ask, Assign and, with routing on, answers. */
function questionReply(w: RoutingWorld, path: string, body: unknown): Reply | null {
  if (path === `/api/questions/${D4}/department`) return department(w);
  if (path === `/api/questions/${D4}/assign`) return assign(w, body as S["AssignIn"]);
  if (w.routing && path === `/api/questions/${D4}/answers`) return answer(w, body as S["AnswerIn"]);
  return null;
}

/** ADR 0010's routes, and a record of every body sent; null to fall through to the rest. */
function routingReply(
  w: RoutingWorld,
  { method, path, body }: { method: string; path: string; body: unknown },
): Reply | null {
  if (method === "POST") w.sent = [...(w.sent ?? []), { path, body }];
  const d4Route = method === "POST" ? questionReply(w, path, body) : null;
  if (d4Route) return d4Route;
  if (!w.routing) return null;
  if (method === "POST" && path === `/api/crs/${CR_ID}/messages`)
    return mention(w, body as S["ReplyIn"]);
  if (method === "GET" && path === `/api/crs/${CR_ID}/conversation`) return conversationOf(w);
  return null;
}

/** The hooks test/cr-api.ts calls: get_cr's fields, For you, the inbox, and the routes. */
export const routing = {
  cr: routingCr,
  forYou: routingForYou,
  inbox: routingInbox,
  reply: routingReply,
};
