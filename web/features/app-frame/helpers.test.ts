import { describe, expect, it } from "vitest";
import { isCurrent } from "./helpers";

describe("app frame helpers", () => {
  it("marks a destination current on its href, with or without the trailing slash", () => {
    expect(isCurrent("/", "/")).toBe(true);
    expect(isCurrent("/", "/integrations/")).toBe(false);
    expect(isCurrent("/integrations/", "/integrations/")).toBe(true);
    expect(isCurrent("/integrations/", "/integrations")).toBe(true);
    expect(isCurrent("/integrations/", "/integrations-archive/")).toBe(false);
    expect(isCurrent("/integrations/", "/settings/profile/")).toBe(false);
  });
});
