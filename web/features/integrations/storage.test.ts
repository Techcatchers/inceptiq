import { afterEach, describe, expect, it } from "vitest";
import { rememberReturn, takeReturn } from "./storage";

afterEach(() => {
  window.sessionStorage.clear();
});

const back = (path: string) => {
  rememberReturn(path);
  return takeReturn();
};

describe("takeReturn", () => {
  it("gives back an in-app path once", () => {
    expect(back("/integrations/?connection=c1")).toBe("/integrations/?connection=c1");
    expect(takeReturn()).toBeNull();
    expect(back("/")).toBe("/");
    expect(back("/settings/profile/")).toBe("/settings/profile/");
  });

  it.each([
    "//evil.example",
    "/\\evil.example",
    "https://evil.example/",
    "javascript:alert(1)",
    "/elsewhere/",
  ])("refuses %s", (path) => {
    expect(back(path)).toBeNull();
  });

  it("is null when nothing was remembered", () => {
    expect(takeReturn()).toBeNull();
  });
});
