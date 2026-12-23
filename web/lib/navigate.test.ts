import { describe, expect, it, vi } from "vitest";
import { leaveFor } from "./navigate";

describe("leaveFor", () => {
  it("goes to an https: URL", () => {
    const go = vi.fn();
    leaveFor("https://github.com/apps/inceptiq/installations/new?state=s", go);
    expect(go).toHaveBeenCalledWith("https://github.com/apps/inceptiq/installations/new?state=s");
  });

  it.each(["http://github.com/apps/x", "javascript:alert(1)", "/integrations/", "not a url"])(
    "refuses %s",
    (url) => {
      const go = vi.fn();
      expect(() => {
        leaveFor(url, go);
      }).toThrow();
      expect(go).not.toHaveBeenCalled();
    },
  );
});
