// CR-1061's sign-off (ADR 0014 §4), as the real contract view answers it: signer departments and the
// people the requester mentioned, frozen at build; one signature per department; a mentioned person
// signs personally, and one press counts for both. Sales Operations (Aisha) and Engineering (Kenji)
// have signed; Finance (Tomás) waits.
import { at } from "./contract1061";
import { DEPARTMENTS, PEOPLE, type S } from "./fixtures";

export interface SignerWorld {
  state: string;
  user: string;
  /** No department involved and nobody mentioned: the requester's approval closed it. */
  alone?: boolean;
  /** Who the requester mentioned: Lena (who signs only personally) or Tomás (who also signs for
   * Finance). */
  tagged?: "lena.brandt" | "tomas.ferreira";
  /** Compensation is involved too, and Tomás was assigned its question: he may sign for both. */
  multi?: boolean;
  /** Joel was mentioned, then left the project: his signature isn't needed. */
  lapsed?: boolean;
  /** Nobody may sign for Finance: no sign-off person, no assignee. */
  nobody?: boolean;
  signed: S["SignIn"] | null;
}

const dep = (name: string): S["DepartmentRef"] => {
  const d = DEPARTMENTS.find((x) => x.name === name);
  if (!d) throw new Error(name);
  return d;
};
const person = (login: string): S["PersonRef"] => {
  const p = PEOPLE.find((x) => x.login === login);
  return { id: p?.id ?? `per_${login}`, display_name: p?.display_name ?? login };
};

const SALES_OPS = dep("Sales Operations");
const ENGINEERING = dep("Engineering");
const FINANCE = dep("Finance");
const COMPENSATION = dep("Compensation");

/** What each person may sign for, before anyone has. */
function eligible(w: SignerWorld): Record<string, S["DepartmentRef"][]> {
  return {
    "aisha.karim": [SALES_OPS],
    "kenji.watanabe": [ENGINEERING],
    "tomas.ferreira": w.nobody ? [] : w.multi ? [FINANCE, COMPENSATION] : [FINANCE],
  };
}

const sig = (login: string, departments: S["DepartmentRef"][], hm: string): S["Signature"] => ({
  person_id: person(login).id,
  departments: departments.map((d) => d.id),
  as_person: false,
  via: Object.fromEntries(departments.map((d) => [d.id, "sign_off" as const])),
  at: at(hm),
});

/** Tomás signs Compensation as the assignee of its question, not as its sign-off person. */
const viaOf = (ids: string[]) =>
  Object.fromEntries(
    ids.map((id) => [id, id === COMPENSATION.id ? ("assignment" as const) : ("sign_off" as const)]),
  );

function signers(w: SignerWorld): S["Signer"][] {
  if (w.alone) return [];
  const depts = w.multi
    ? [SALES_OPS, ENGINEERING, FINANCE, COMPENSATION]
    : [SALES_OPS, ENGINEERING, FINANCE];
  const out: S["Signer"][] = depts.map((d) => ({ department: d, person: null, lapsed: false }));
  if (w.tagged) out.push({ department: null, person: person(w.tagged), lapsed: false });
  if (w.lapsed) out.push({ department: null, person: person("joel.mensah"), lapsed: true });
  return out;
}

/** The signer's press: the departments they listed, and themselves when mentioned. */
const press = (w: SignerWorld, s: S["SignIn"], hm: string): S["Signature"] => ({
  ...sig(w.user, [], hm),
  departments: s.departments,
  via: viaOf(s.departments),
  as_person: w.tagged === w.user,
});

function signatures(w: SignerWorld): S["Signature"][] {
  if (w.alone) return [];
  if (w.state === "v2") return w.signed ? [press(w, w.signed, "15:06")] : [];
  const two = [
    sig("aisha.karim", [SALES_OPS], "14:52"),
    sig("kenji.watanabe", [ENGINEERING], "15:03"),
  ];
  if (w.state === "signing") return w.signed ? [...two, press(w, w.signed, "15:20")] : two;
  const rest = w.multi ? [FINANCE, COMPENSATION] : [FINANCE];
  const tomas = {
    ...sig("tomas.ferreira", rest, "15:20"),
    via: viaOf(rest.map((d) => d.id)),
    as_person: w.tagged === "tomas.ferreira",
  };
  const lena =
    w.tagged === "lena.brandt" ? [{ ...sig("lena.brandt", [], "15:22"), as_person: true }] : [];
  return [...two, tomas, ...lena];
}

/** The signers still to sign: departments with no signature, then mentioned people. */
function unsigned(w: SignerWorld, sigs: S["Signature"][]) {
  const all = signers(w);
  const depts = all.flatMap((s) =>
    s.department && !sigs.some((x) => s.department && x.departments.includes(s.department.id))
      ? [s.department]
      : [],
  );
  const people = all.flatMap((s) =>
    s.person && !s.lapsed && !sigs.some((x) => x.as_person && x.person_id === s.person?.id)
      ? [s.person]
      : [],
  );
  return { depts, people };
}

export const allSigned = (w: SignerWorld, sigs: S["Signature"][]) => {
  const { depts, people } = unsigned(w, sigs);
  return depts.length === 0 && people.length === 0;
};

function waitingOn(w: SignerWorld, version: number, sigs: S["Signature"][]): S["WaitingOn"][] {
  const { depts, people } = unsigned(w, sigs);
  const label = `v${String(version)}`;
  return [
    ...depts.map((department) => ({
      label,
      department,
      person: null,
      people: Object.entries(eligible(w))
        .filter(([, ds]) => ds.some((d) => d.id === department.id))
        .map(([login]) => person(login)),
    })),
    ...people.map((p) => ({ label, department: null, person: p, people: [p] })),
  ];
}

function canSign(w: SignerWorld, sigs: S["Signature"][]): S["SignAs"] | null {
  const { depts, people } = unsigned(w, sigs);
  const mine = (eligible(w)[w.user] ?? []).filter((d) => depts.some((x) => x.id === d.id));
  const asPerson = people.some((p) => p.id === person(w.user).id);
  return mine.length || asPerson ? { departments: mine, as_person: asPerson } : null;
}

const UNMATCHED: S["UnmatchedFloor"][] = [
  { floor: "financial_reporting", area: "risk.financial_reporting", verdict: "none" },
];

/** ContractOut's sign-off fields for this world. */
export function signOff(w: SignerWorld, version: number) {
  const sigs = signatures(w);
  return {
    signers: signers(w),
    approved_alone: Boolean(w.alone),
    unmatched_floors: w.alone ? UNMATCHED : [],
    signatures: sigs,
    waiting_on: waitingOn(w, version, sigs),
    can_sign: canSign(w, sigs),
  };
}

/** CrOut.approved_alone, at the CR's High risk. */
export const crAlone = (w: SignerWorld): S["ApprovedAlone"] | null =>
  w.alone ? { level: "High", unmatched_floors: UNMATCHED } : null;
