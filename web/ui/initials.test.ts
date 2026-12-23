import { describe, expect, it } from "vitest";
import { initialsFor } from "./initials";

describe("initialsFor", () => {
  it("handles dotted, underscored, dashed and single-word handles", () => {
    expect(initialsFor("jane.doe")).toBe("JD");
    expect(initialsFor("jane_doe")).toBe("JD");
    expect(initialsFor("jane-doe")).toBe("JD");
    expect(initialsFor("admin")).toBe("AD");
  });

  it("strips the email domain first", () => {
    expect(initialsFor("jane.doe@acme.com")).toBe("JD");
  });

  it("is safe on empty input", () => {
    expect(initialsFor("")).toBe("?");
    expect(initialsFor("@acme.com")).toBe("?");
  });
});
