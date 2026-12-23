// The tab's project (useCurrentProject): the tab's own
// choice first, then the person's last choice, then the only project, otherwise none.
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { IdentityContext } from "@/lib/auth/identity";
import { AUTH_UNAUTHORIZED_EVENT } from "@/lib/auth/session";
import { QueryProvider } from "@/lib/query";
import { http, HttpResponse } from "msw";
import { serve, server } from "@/test/msw";
import type { Project } from "./api";
import { parseChoice, resolveChoice } from "./helpers";
import { useCurrentProject } from "./hooks";

const COMP = { id: "prj_comp", slug: "comp-fy27", name: "Comp plan FY27" };
const SNOP = { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" };
const PARTNER = { id: "prj_partner", slug: "partner", name: "Partner commission" };
const TAB = "iq_project";
const LAST = "iq_project:sofia.lindqvist";
const json = (p: { slug: string; name: string }, login = "sofia.lindqvist") =>
  JSON.stringify({ login, slug: p.slug, name: p.name });

function wrapper({ children }: { children: ReactNode }) {
  return (
    <QueryProvider retry={false}>
      <IdentityContext value={{ user: "sofia.lindqvist", role: "admin" }}>
        {children}
      </IdentityContext>
    </QueryProvider>
  );
}

function signedInAs(user: string) {
  return function SignedIn({ children }: { children: ReactNode }) {
    return (
      <QueryProvider retry={false}>
        <IdentityContext value={{ user, role: "admin" }}>{children}</IdentityContext>
      </QueryProvider>
    );
  };
}

async function current(projects: Project[], user = "sofia.lindqvist") {
  serve({ projects });
  const hook = renderHook(() => useCurrentProject(), { wrapper: signedInAs(user) });
  await waitFor(() => {
    expect(hook.result.current.pending).toBe(false);
  });
  return hook;
}

describe("useCurrentProject", () => {
  it("takes the tab's own choice before the last choice", async () => {
    window.sessionStorage.setItem(TAB, json(SNOP));
    window.localStorage.setItem(LAST, json(COMP));
    const { result } = await current([COMP, SNOP]);
    expect(result.current.project).toEqual(SNOP);
    expect(result.current.needsChoice).toBe(false);
  });

  it("starts a new tab from the person's last choice, and keeps it in the tab", async () => {
    window.localStorage.setItem(LAST, json(SNOP));
    const { result } = await current([COMP, SNOP]);
    expect(result.current.project).toEqual(SNOP);
    expect(window.sessionStorage.getItem(TAB)).toBe(json(SNOP));
  });

  it("chooses the only project, and stores it", async () => {
    const { result } = await current([COMP]);
    expect(result.current.project).toEqual(COMP);
    expect(result.current.needsChoice).toBe(false);
    await waitFor(() => {
      expect(window.localStorage.getItem(LAST)).toBe(json(COMP));
    });
    expect(window.sessionStorage.getItem(TAB)).toBe(json(COMP));
  });

  it("needs a choice only with more than one project", async () => {
    const many = await current([COMP, SNOP]);
    expect(many.result.current.project).toBeNull();
    expect(many.result.current.needsChoice).toBe(true);
    many.unmount();
    const none = await current([]);
    expect(none.result.current.project).toBeNull();
    expect(none.result.current.needsChoice).toBe(false);
  });

  it("names a stored choice that's gone, and clears it", async () => {
    window.localStorage.setItem(
      LAST,
      JSON.stringify({ slug: "comp-fy26", name: "Comp plan FY26" }),
    );
    const { result } = await current([COMP, SNOP]);
    expect(result.current.project).toBeNull();
    expect(result.current.needsChoice).toBe(true);
    expect(result.current.gone).toBe("Comp plan FY26");
    await waitFor(() => {
      expect(window.localStorage.getItem(LAST)).toBeNull();
    });
    expect(result.current.gone).toBe("Comp plan FY26");
  });

  it("select writes the tab and the last choice", async () => {
    const { result } = await current([COMP, SNOP]);
    act(() => {
      result.current.select(SNOP);
    });
    expect(result.current.project).toEqual(SNOP);
    expect(window.sessionStorage.getItem(TAB)).toBe(json(SNOP));
    expect(window.localStorage.getItem(LAST)).toBe(json(SNOP));
  });

  it("never starts from someone else's last choice", async () => {
    window.localStorage.setItem("iq_project:other.person", json(SNOP, "other.person"));
    const { result } = await current([COMP, SNOP]);
    expect(result.current.project).toBeNull();
    expect(result.current.needsChoice).toBe(true);
  });

  it("ignores a tab's choice made as someone else", async () => {
    window.sessionStorage.setItem(TAB, json(SNOP, "other.person"));
    const { result } = await current([COMP, SNOP]);
    expect(result.current.project).toBeNull();
    expect(result.current.needsChoice).toBe(true);
    expect(window.sessionStorage.getItem(TAB)).toBeNull();
  });

  it("clears the tab's choice on a 401, so the next sign-in starts from that person's own", async () => {
    window.sessionStorage.setItem(TAB, json(SNOP));
    const sofia = await current([COMP, SNOP]);
    expect(sofia.result.current.project).toEqual(SNOP);
    act(() => {
      window.dispatchEvent(new Event(AUTH_UNAUTHORIZED_EVENT));
    });
    expect(window.sessionStorage.getItem(TAB)).toBeNull();
    sofia.unmount();
    const lena = await current([COMP, SNOP], "lena.brandt");
    expect(lena.result.current.project).toBeNull();
    expect(lena.result.current.needsChoice).toBe(true);
  });

  it("keeps the stored choice when projects don't load", async () => {
    serve({ projects: [] });
    window.sessionStorage.setItem(TAB, json(COMP));
    server.use(
      http.get("/api/projects", () => HttpResponse.json({ detail: "Down." }, { status: 503 })),
    );
    const { result } = renderHook(() => useCurrentProject(), { wrapper });
    await waitFor(() => {
      expect(result.current.error).not.toBeNull();
    });
    expect(window.sessionStorage.getItem(TAB)).toBe(json(COMP));
  });
});

describe("resolveChoice", () => {
  it("prefers the stored project, then the only one", () => {
    expect(resolveChoice([COMP, SNOP], { slug: "snop-2027", name: "S&OP 2027" }).project).toEqual(
      SNOP,
    );
    expect(resolveChoice([PARTNER], { gone: "Old" })).toEqual({
      project: PARTNER,
      gone: null,
      write: { slug: "partner", name: "Partner commission" },
    });
    expect(resolveChoice([COMP, SNOP], null)).toEqual({ project: null, gone: null, write: null });
    expect(resolveChoice([COMP, SNOP], { gone: "Old" })).toEqual({
      project: null,
      gone: "Old",
      write: null,
    });
  });

  it("parses only what it stored", () => {
    expect(parseChoice(null)).toBeNull();
    expect(parseChoice("comp-fy27")).toBeNull(); // the old plain slug
    expect(parseChoice("[]")).toBeNull();
    expect(parseChoice('{"gone":"Old"}')).toEqual({ gone: "Old" });
    expect(parseChoice(json(COMP))).toEqual({ slug: "comp-fy27", name: "Comp plan FY27" });
  });
});
