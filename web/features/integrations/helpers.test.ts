import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { adminNames } from "@/features/profile/helpers";
import { ANAPLAN, AS_EDITOR, CONNECTION, ENDED, PEOPLE } from "@/test/fixtures";
import type { Connection } from "./api";
import {
  access,
  accessKind,
  capsFromManifest,
  connectError,
  connectReads,
  connectHref,
  connectionHref,
  count,
  defaultPick,
  flowSteps,
  health,
  isReconnectNeeded,
  lastRead,
  scopedReads,
  modelGroups,
  personName,
  nounsOf,
  placeOf,
  readsAs,
  readsOf,
  readStatus,
  requestLine,
  resourceLabel,
  resourceRows,
  updatedTarget,
  uses,
  viewFrom,
} from "./helpers";

// The fixtures are the API's declared shape; zod's output adds the parsed `sync`.
const as = (c: typeof CONNECTION) => c as Connection;
const github = as(CONNECTION);
const ended = as(ENDED);
const anaplan = as(ANAPLAN);
const view = (query: string) => viewFrom(new URLSearchParams(query));

describe("viewFrom", () => {
  it("reads the overview, a filter and a connection from the URL", () => {
    expect(view("")).toEqual({ kind: "overview", filter: "all" });
    expect(view("filter=crm")).toEqual({ kind: "overview", filter: "crm" });
    expect(view("filter=nope")).toEqual({ kind: "overview", filter: "all" });
    expect(view("connection=c1")).toEqual({ kind: "connection", id: "c1", updated: false });
    expect(view("connection=c1&updated=1")).toMatchObject({ updated: true });
    expect(view("connect=salesforce")).toEqual({ kind: "overview", filter: "all" });
  });

  it("reads a connect flow and the callback's return", () => {
    expect(view("connect=anaplan")).toMatchObject({ plugin: "anaplan", step: "signin" });
    expect(view("connect=github")).toMatchObject({ plugin: "github", step: "signin" });
    expect(view("connect=github&project=p1")).toMatchObject({ step: "scope", projectId: "p1" });
    expect(view("connect=anaplan&project=p1")).toMatchObject({ step: "scope", projectId: "p1" });
    expect(view("connect=github&step=done")).toMatchObject({ step: "done", error: null });
    expect(view("connect=github&project=p1&error=denied")).toMatchObject({
      step: "signin",
      error: "denied",
    });
    expect(view("connect=github&updated=1")).toEqual({ kind: "updated" });
  });

  it("builds the links back", () => {
    expect(connectHref("anaplan", "signin")).toBe("/integrations/?connect=anaplan&step=signin");
    expect(connectHref("github")).toBe("/integrations/?connect=github");
    expect(connectionHref("c 1")).toBe("/integrations/?connection=c%201");
    expect(connectionHref("c1", true)).toBe("/integrations/?connection=c1&updated=1");
  });
});

describe("flowSteps", () => {
  it("gives every plugin the same three steps", () => {
    const gh = flowSteps("github", {
      step: "scope",
      failed: false,
      projectName: "Commission FY27",
    });
    expect(gh.map((s) => [s.title, s.state])).toEqual([
      ["Sign in with GitHub", "done"],
      ["Repos for Commission FY27", "current"],
      ["Connected", "todo"],
    ]);
    const an = flowSteps("anaplan", {
      step: "signin",
      failed: true,
      projectName: "Commission FY27",
    });
    expect(an.map((s) => [s.title, s.state])).toEqual([
      ["Sign in with Anaplan", "error"],
      ["Models for Commission FY27", "todo"],
      ["Connected", "todo"],
    ]);
  });
});

describe("connectError", () => {
  it("names the vendor and the way forward for each code", () => {
    expect(connectError("github", "denied")).toMatchObject({
      title: "You declined on GitHub",
      retry: "Try again on GitHub",
    });
    expect(connectError("github", "pending")).toMatchObject({ retry: null });
    expect(connectError("anaplan", "state").title).toBe("The sign-in couldn't finish");
    expect(connectError("anaplan", "unverified").retry).toBe("Start again");
    expect(connectError("github", "not_installed").body).toContain("install it");
    expect(connectError("github", "<script>").title).toBe("Connecting GitHub failed");
  });
});

describe("a connection's state", () => {
  it("says its health, worst first", () => {
    expect(health(github)).toEqual({ tone: "ok", label: "Healthy" });
    expect(health(ended)).toEqual({ tone: "warn", label: "Needs reconnecting" });
    expect(health({ ...github, health: "failed" }).label).toBe("Can't read");
    expect(health({ ...github, missing: ["kestrel-co/hrms"] }).label).toBe("Needs attention");
    expect(health({ ...github, enabled: false }).label).toBe("Not enabled");
    expect(health({ ...github, health: null }).label).toBe("Not checked yet");
  });

  it("never shows a token time: refreshes, or ended", () => {
    expect(access(github)).toEqual({ value: "Refreshes automatically", sub: "read-only" });
    expect(access(ended)).toEqual({ value: "Ended", sub: "couldn't refresh" });
    expect(accessKind(["contents:read", "pull_requests:write"])).toBe("can write");
    expect(accessKind(["openid", "offline_access"])).toBe("read-only");
    expect(accessKind(["read:jira-work", "offline_access"])).toBe("read-only");
    expect(accessKind(["read:jira-work", "write:jira-work"])).toBe("can write");
  });

  it("says who it reads as, to admins only", () => {
    expect(readsAs(github)).toBe("sofia-kestrel · on kestrel-co");
    expect(readsAs(anaplan)).toBe("sofia.lindqvist@kestrel.example · tenant Kestrel Components");
    expect(readsAs({ ...github, tenant: null })).toBe("sofia-kestrel");
    expect(readsAs(as(AS_EDITOR(CONNECTION)))).toBeNull();
  });

  it("placeOf says where the sign-in reads, from tenant only, in the plugin's word", () => {
    // GitHub sends the accounts the app is installed on.
    expect(placeOf(github)).toBe("on kestrel-co");
    // Two-account install (the plugin's case: sorted, comma-joined).
    expect(placeOf({ ...github, tenant: "kestrel-co, kestrel-labs" })).toBe(
      "on kestrel-co, kestrel-labs",
    );
    // A row stored before GitHub sent it: nothing derived from the repos; unknown until a reconnect.
    expect(placeOf({ ...github, tenant: null })).toBeNull();
    expect(placeOf(anaplan)).toBe("tenant Kestrel Components");
    expect(placeOf({ ...anaplan, tenant: null })).toBeNull();
  });

  it("counts what the project uses", () => {
    expect(uses(github)).toBe("2 repos");
    expect(uses({ ...github, scope: { all: true, resources: [] } })).toBe("3 repos");
    // Non-admins are sent the in-scope resources: "all" counts them, until the grant is read.
    expect(uses(as(AS_EDITOR({ ...CONNECTION, scope: { all: true, resources: [] } })))).toBe(
      "3 repos",
    );
    expect(uses({ ...github, resources: null, scope: { all: true, resources: [] } })).toBe(
      "All granted repos",
    );
    expect(uses({ ...github, scope: { all: false, resources: [] } })).toBe("None yet");
    expect(count(1, nounsOf("anaplan"))).toBe("1 model");
  });
});

describe("resources", () => {
  it("lists what's used, with its last read, and anything no longer granted", () => {
    const rows = resourceRows({ ...github, missing: ["kestrel-co/gone"] });
    const row = (i: number) => {
      const found = rows[i];
      if (!found) throw new Error(`no row ${String(i)}`);
      return found;
    };
    expect(rows.map((r) => r.ref)).toEqual([
      "kestrel-co/comp-sync",
      "kestrel-co/erpnext",
      "kestrel-co/gone",
    ]);
    expect(readStatus(row(0), github)).toEqual({ tone: "ok", label: "Up to date" });
    expect(readStatus(row(0), ended)).toEqual({ tone: "warn", label: "Out of date" });
    expect(readStatus(row(2), github).label).toBe("Not granted");
    expect(resourceLabel(row(0), "github")).toEqual({ name: null, where: "develop" });
    expect(lastRead(github)).toBe("2026-11-13T10:52:44Z");
    expect(lastRead({ ...github, sync: { resources: {} } })).toBeNull();
    const failed = { status: "failed" as const, finished_at: "2026-11-14T15:05:00Z" };
    expect(lastRead({ ...github, sync: { resources: { r: failed } } })).toBeNull();
  });

  it("counts only the reads of what's in the scope now", () => {
    // A model left the scope but its last failure is still stored (seen on a real tenant).
    const left = { status: "failed" as const, finished_at: "2026-11-14T10:26:12Z" };
    const c = { ...github, sync: { resources: { ...github.sync.resources, "w/left": left } } };
    expect(scopedReads(c).some((r) => r.status === "failed")).toBe(false);
    expect(scopedReads(c)).toHaveLength(Object.keys(github.sync.resources).length);
  });

  it("says each read's state", () => {
    const row = (status: "queued" | "running" | "failed") => ({
      ref: "r",
      resource: null,
      missing: false,
      read: { status },
    });
    expect(readStatus(row("queued"), github)).toEqual({ tone: "running", label: "Reading…" });
    expect(readStatus(row("running"), github)).toEqual({ tone: "running", label: "Reading…" });
    expect(readStatus(row("failed"), github).label).toBe("Failed");
    expect(readStatus({ ...row("failed"), read: null }, github).label).toBe("Not read yet");
  });

  it("groups Anaplan's models, the sandbox first and preselected", () => {
    const groups = modelGroups(anaplan.resources ?? []);
    expect(groups.map((g) => [g.workspace, g.recommended, g.models.length])).toEqual([
      ["Kestrel Sandbox", true, 2],
      ["Kestrel Planning", false, 2],
    ]);
    expect(defaultPick("anaplan", anaplan.resources ?? [])).toEqual([
      "KestrelSandbox/CompPlansandbox",
      "KestrelSandbox/Forecastsandbox",
    ]);
    expect(defaultPick("github", github.resources ?? [])).toEqual([]);
    const [first] = anaplan.resources ?? [];
    const label = resourceLabel(
      { ref: "r", resource: first ?? null, missing: false, read: null },
      "anaplan",
    );
    expect(label).toEqual({ name: "Comp Plan", where: "Kestrel Planning" });
    expect(defaultPick("github", (github.resources ?? []).slice(0, 1))).toEqual([
      "kestrel-co/comp-sync",
    ]);
  });
});

describe("words", () => {
  it("names people and admins", () => {
    expect(personName(PEOPLE, "sofia.lindqvist")).toBe("Sofia Lindqvist");
    expect(personName(PEOPLE, "nobody")).toBe("nobody");
    expect(adminNames(PEOPLE)).toBe("Sofia Lindqvist");
    const two = [
      ...PEOPLE,
      {
        ...PEOPLE[0],
        id: "per_jo",
        login: "jo",
        display_name: "Jo Park",
        app_role: "admin" as const,
        identities: {},
        last_seen_at: null,
      },
    ];
    expect(adminNames(two)).toBe("Sofia Lindqvist and Jo Park");
    expect(adminNames([])).toBeNull();
  });

  it("maps capabilities onto the five slots", () => {
    const caps = capsFromManifest(["export_config", "writeback.jira_comment"]);
    expect(caps.find((c) => c.name === "Config")?.value).toBe("Yes");
    expect(caps.find((c) => c.name === "Writeback")?.value).toBe("jira comment");
    expect(caps.find((c) => c.name === "Probe")?.value).toBeNull();
  });

  it("words a reconnect request only from the API's record", () => {
    const at = new Date().toISOString();
    const asked = { ...ended, reconnect_request: { by: "aisha.karim", at } };
    const who = { people: PEOPLE, me: "aisha.karim", isAdmin: false };
    expect(requestLine(ended, who)).toBeNull();
    expect(requestLine(asked, who)).toMatch(/^You asked Sofia Lindqvist at \d\d:\d\d\.$/);
    expect(requestLine(asked, { ...who, me: "lena.brandt" })).toMatch(/^Aisha Karim asked at /);
    expect(requestLine(asked, { ...who, me: null, isAdmin: true })).toMatch(
      /^Aisha Karim asked for a reconnect at /,
    );
    const old = { ...ended, reconnect_request: { by: "x", at: "2026-11-10T08:20:00Z" } };
    expect(requestLine(old, who)).toMatch(/^x asked at 10 Nov, /);
  });

  it("knows a reconnect_needed problem", () => {
    expect(isReconnectNeeded(new ApiError(409, "x", "reconnect_needed"))).toBe(true);
    expect(isReconnectNeeded(new ApiError(409, "x"))).toBe(false);
  });

  it("sends a return from GitHub's settings to the project's GitHub page", () => {
    expect(updatedTarget([github])).toBe("/integrations/?connection=con_github&updated=1");
    expect(updatedTarget([anaplan])).toBe("/integrations/");
  });
});

describe("unknown or unconfigured plugin", () => {
  it("speaks of an unknown plugin's items, and has no connect descriptor for it", () => {
    expect(nounsOf("not-a-plugin")).toEqual({ one: "item", many: "items", what: "data" });
    expect(readsOf("not-a-plugin")).toBeUndefined();
    expect(() => connectReads("not-a-plugin")).toThrow(/No connect descriptor/);
  });

  it("connectError names the plugin id when the catalog has no entry for it", () => {
    const err = connectError("not-a-plugin", "denied");
    expect(err.title).toContain("not-a-plugin");
  });

  it("viewFrom ignores a plugin id outside CONNECTABLE and shows the overview", () => {
    expect(viewFrom(new URLSearchParams("connect=servicenow"))).toEqual({
      kind: "overview",
      filter: "all",
    });
    expect(viewFrom(new URLSearchParams("connect=salesforce&project=p1"))).toEqual({
      kind: "overview",
      filter: "all",
    });
  });
});
