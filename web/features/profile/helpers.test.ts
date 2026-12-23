import { describe, expect, it } from "vitest";
import { BUSINESS_USERS } from "@/test/fixtures";
import type { BusinessUser } from "./api";
import {
  departmentMeta,
  findByLogin,
  firstName,
  invitedByEmail,
  joinNames,
  loginProblem,
  logoProblem,
  losesLastSignOff,
  memberships,
  noSignOff,
  projectConflict,
  projectNameRefusal,
  removeConsequences,
  signedIn,
  slugify,
  sortUsers,
} from "./helpers";

const users = BUSINESS_USERS as BusinessUser[];
const byLogin = (login: string) => {
  const found = users.find((u) => u.login === login);
  if (!found) throw new Error(login);
  return found;
};
const FINANCE = "dep_finance";
const HR = "dep_hr_legal";
const SALES_OPS = "dep_sales_operations";
const IT = "dep_it";

describe("profile helpers", () => {
  it("slugs the org's name once, accents dropped", () => {
    expect(slugify("Kestrel Components")).toBe("kestrel-components");
    expect(slugify("  Tomás & Co. ")).toBe("tomas-co");
  });

  it("checks a logo against the API's limits", () => {
    expect(logoProblem(new File(["x"], "a.svg", { type: "image/svg+xml" }))).toMatch(/PNG/);
    const big = new File([new Uint8Array(300 * 1024)], "a.png", { type: "image/png" });
    expect(logoProblem(big)).toMatch(/256 KB/);
    expect(logoProblem(new File(["x"], "a.png", { type: "image/png" }))).toBeNull();
  });

  it("puts you first, then sorts by name; departments that sign off first", () => {
    const sorted = sortUsers(users, "Tomas.Ferreira").map((u) => u.login);
    expect(sorted[0]).toBe("tomas.ferreira");
    expect(sorted.slice(1, 3)).toEqual(["aisha.karim", "joel.mensah"]);
    expect(memberships(byLogin("tomas.ferreira")).map((m) => m.department.name)).toEqual([
      "Finance",
      "Compensation",
    ]);
  });

  it("joins names in plain English", () => {
    expect(joinNames([])).toBe("");
    expect(joinNames(["Priya Shah"])).toBe("Priya Shah");
    expect(joinNames(["A", "B", "C"])).toBe("A, B and C");
  });

  it("names someone added by email, and says when they signed in", () => {
    expect(invitedByEmail(byLogin("kenji.watanabe@kestrel.example"))).toBe(true);
    expect(invitedByEmail(byLogin("lena.brandt"))).toBe(false);
    const now = new Date("2026-11-16T12:00:00");
    expect(signedIn("2026-11-16T09:12:00", now)).toMatch(/^Signed in today, \d\d:12$/);
    expect(signedIn("2026-11-12T09:12:00", now)).toBe("Signed in 12 Nov");
  });

  it("finds only departments with members and nobody who signs off", () => {
    const missing = noSignOff(sortUsers(users, "sofia.lindqvist"));
    expect(missing.map((m) => [m.department.name, m.first.login])).toEqual([
      ["HR & Legal", "joel.mensah"],
    ]);
    // Finance has Marcus (no) and Tomás (yes); IT has nobody in the project, so it isn't named.
    expect(missing.some((m) => m.department.id === FINANCE || m.department.id === IT)).toBe(false);
  });

  it("says who is in a department, counting others only when editing", () => {
    const project = "Commission FY27";
    expect(departmentMeta(FINANCE, users, { editing: null, project })).toEqual({
      text: "Tomás Ferreira signs off · 2 people",
      warn: false,
    });
    expect(departmentMeta(HR, users, { editing: null, project })).toEqual({
      text: "Nobody signs off · 1 person",
      warn: true,
    });
    expect(departmentMeta(IT, users, { editing: null, project }).text).toBe(
      "Nobody in Commission FY27 yet",
    );
    expect(departmentMeta(SALES_OPS, users, { editing: "bu_aisha.karim", project }).text).toBe(
      "Nobody else in Commission FY27",
    );
    expect(departmentMeta(FINANCE, users, { editing: "bu_marcus.delaney", project }).text).toBe(
      "Tomás Ferreira signs off · 1 other person",
    );
    expect(departmentMeta(HR, users, { editing: "bu_sofia.lindqvist", project }).text).toBe(
      "Nobody else signs off · 1 other person",
    );
  });

  it("warns when an edit turns off a department's last sign-off", () => {
    const aisha = byLogin("aisha.karim");
    const off = { department_id: SALES_OPS, signs_off: false };
    expect(losesLastSignOff(SALES_OPS, { user: aisha, users, picks: [off] })).toBe(true);
    expect(losesLastSignOff(SALES_OPS, { user: aisha, users, picks: [] })).toBe(true);
    expect(
      losesLastSignOff(SALES_OPS, { user: aisha, users, picks: [{ ...off, signs_off: true }] }),
    ).toBe(false);
    expect(losesLastSignOff(SALES_OPS, { user: null, users, picks: [] })).toBe(false);
    // Tomás is Finance's only sign-off; with a second one, turning his off loses nothing.
    const tomas = byLogin("tomas.ferreira");
    expect(losesLastSignOff(FINANCE, { user: tomas, users, picks: [] })).toBe(true);
    const two = [
      ...users,
      { ...byLogin("marcus.delaney"), id: "x", departments: tomas.departments },
    ];
    expect(losesLastSignOff(FINANCE, { user: tomas, users: two, picks: [] })).toBe(false);
  });

  it("says what removing someone does to the departments they sign off for", () => {
    expect(removeConsequences(byLogin("aisha.karim"), users)).toEqual([
      "Sales Operations will have nobody who signs off, so its questions go back to the requester.",
    ]);
    const tomas = byLogin("tomas.ferreira");
    const two = [
      ...users,
      { ...byLogin("marcus.delaney"), id: "x", departments: tomas.departments },
    ];
    expect(removeConsequences(tomas, two)).toEqual(["Marcus Delaney still signs off for Finance."]);
    expect(removeConsequences(byLogin("joel.mensah"), users)).toEqual([]);
  });

  it("accepts a username or an email, and finds a login already in the project in any case", () => {
    expect(loginProblem("  ")).toBe("Enter a username or an email address.");
    expect(loginProblem("priya shah")).toBe("That isn't a username or an email address.");
    expect(loginProblem("priya@")).toBe("That isn't a username or an email address.");
    expect(loginProblem("priya.shah")).toBeNull();
    expect(loginProblem("priya.shah@kestrel.example")).toBeNull();
    expect(findByLogin(users, " Lena.Brandt ")?.id).toBe("bu_lena.brandt");
    expect(findByLogin(users, "nobody")).toBeNull();
    expect(firstName("Priya Shah")).toBe("Priya");
    expect(firstName("kenji@kestrel.example")).toBe("kenji");
  });
});

const projects = [
  { id: "prj_comp", slug: "comp-fy27", name: "Commission FY27" },
  { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" },
];

describe("projectNameRefusal", () => {
  it("refuses empty, over 60 characters, and a name the org has in any case", () => {
    expect(projectNameRefusal(projects, "")).toBe("Enter a name for the project.");
    expect(projectNameRefusal(projects, "x".repeat(61))).toBe("Use at most 60 characters.");
    expect(projectNameRefusal(projects, "x".repeat(60))).toBeNull();
    expect(projectNameRefusal(projects, "s&op 2027")).toBe(
      "There's already a project called S&OP 2027. Choose another name.",
    );
  });
  it("lets a renamed project keep its own name in another case", () => {
    expect(projectNameRefusal(projects, "commission fy27", "prj_comp")).toBeNull();
    expect(projectNameRefusal(projects, "S&OP 2027", "prj_comp")).not.toBeNull();
  });
});

describe("projectConflict", () => {
  const taken = "There's already a project called ";
  it("reads a clash the client can see, in the listed project's name", () => {
    expect(projectConflict(projects, "s&op 2027", { detail: `${taken}S&OP 2027` })).toBe(
      `${taken}S&OP 2027. Choose another name.`,
    );
    // A rename: the project's own name in another case isn't the clash the server means.
    const own = { detail: "create the org first", except: "prj_comp" };
    expect(projectConflict(projects, "commission fy27", own)).toBe("Create the org first.");
  });
  it("reads a name another admin took since the list, in the words just typed", () => {
    expect(projectConflict(projects, "Quota FY27", { detail: `${taken}Quota FY27` })).toBe(
      `${taken}Quota FY27. Choose another name.`,
    );
  });
  it("keeps any other reason, as a sentence, never claiming the name is taken", () => {
    expect(projectConflict(projects, "Quota FY27", { detail: "create the org first" })).toBe(
      "Create the org first.",
    );
    expect(
      projectConflict(projects, "Quota FY27", { detail: "The database is unavailable." }),
    ).toBe("The database is unavailable.");
    expect(projectConflict(projects, "Quota FY27", { detail: "  " })).toBe(
      "The request was refused, and the server didn't say why.",
    );
  });
});
