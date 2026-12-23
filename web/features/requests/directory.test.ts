import { describe, expect, it } from "vitest";
import { BUSINESS_USERS, DEPARTMENTS } from "@/test/fixtures";
import { departmentsLine, directory, signersOf, signsOffLine } from "./directory";

const dir = directory(BUSINESS_USERS, { departments: DEPARTMENTS, project: "Commission FY27" });

describe("the project's directory (ADR 0014)", () => {
  it("lists only departments someone in the project holds, signers first", () => {
    expect(dir.project).toBe("Commission FY27");
    expect(dir.departments.map((d) => d.name)).not.toContain("IT");
    const finance = dir.departments.find((d) => d.name === "Finance");
    expect(finance?.signers.map((p) => p.display_name)).toEqual(["Tomás Ferreira"]);
    expect(finance?.members.map((p) => p.display_name)).toEqual([
      "Tomás Ferreira",
      "Marcus Delaney",
    ]);
  });

  it("says who signs off, or that it comes back to the requester", () => {
    const hr = dir.departments.find((d) => d.name === "HR & Legal");
    expect(hr && signsOffLine(hr)).toBe("Nobody signs off: it comes back to you");
    const two = {
      id: "x",
      name: "X",
      signers: [
        { id: "a", display_name: "A" },
        { id: "b", display_name: "B" },
      ],
      members: [],
    };
    expect(signsOffLine(two)).toBe("A and B sign off");
  });

  it("lists people by name with their departments", () => {
    const tomas = dir.people.find((p) => p.login === "tomas.ferreira");
    expect(tomas && departmentsLine(tomas)).toBe("Compensation, Finance · signs off");
    expect(dir.people[0]?.display_name).toBe("Aisha Karim");
  });

  it("finds a question's sign-off people, leaving some out", () => {
    const q = { department: { id: "dep_finance" } };
    expect(signersOf(dir, q).map((p) => p.display_name)).toEqual(["Tomás Ferreira"]);
    expect(signersOf(dir, q, ["per_tomas.ferreira"])).toEqual([]);
    expect(signersOf(dir, { department: null })).toEqual([]);
    expect(signersOf(null, q)).toEqual([]);
  });
});
