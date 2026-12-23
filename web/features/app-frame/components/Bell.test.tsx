// The bell, per project and grouped by request: it asks get_inbox for the tab's
// project only, shows one group per CR with its header and count, follows a project switch, and
// points to Home's picker while nothing is chosen.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { useCurrentProject } from "@/features/profile/hooks";
import { at, d4, SOFIA } from "@/test/cr1042";
import type { S } from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { noticeItem, replaced, started } from "@/test/notices";
import { renderApp } from "@/test/render";
import { Bell } from "./Bell";

const CHEK = { id: "prj_chek", slug: "this-chek", name: "This chek" };
const SNOP = { id: "prj_snop", slug: "snop-2027", name: "S&OP 2027" };

const item = (cr: string, qid: string, over: Partial<S["InboxItem"]> = {}): S["InboxItem"] => ({
  can_answer: true,
  cr_id: cr,
  project_id: CHEK.id,
  cr_title: `${cr}'s title`,
  cr_text: "",
  raised_by: SOFIA,
  raised_at: at("09:02"),
  question: { ...d4(null), id: qid, label: qid },
  ...over,
});

const ITEMS = [
  item("CR-2002", "D7"),
  item("CR-2001", "D1"),
  item("CR-2002", "D6"),
  item("CR-2001", "D2", { can_answer: false }),
  item("CR-2003", "D9"),
  item("CR-3001", "D3", { project_id: SNOP.id }),
];

/** Two projects, `chosen` in the tab; returns every project_id the bell asked for. */
function world(chosen: typeof CHEK | null) {
  serve({ projects: [CHEK, SNOP] });
  const asked: (string | null)[] = [];
  server.use(
    http.get("/api/inbox", ({ request }) => {
      const pid = new URL(request.url).searchParams.get("project_id");
      asked.push(pid);
      return HttpResponse.json(ITEMS.filter((i) => !pid || i.project_id === pid));
    }),
  );
  if (chosen) {
    window.sessionStorage.setItem(
      "iq_project",
      JSON.stringify({ login: "sofia.lindqvist", slug: chosen.slug, name: chosen.name }),
    );
  }
  return asked;
}

/** Stands in for Home's picker. */
function Switch() {
  const { select } = useCurrentProject();
  return (
    <button
      type="button"
      onClick={() => {
        select(SNOP);
      }}
    >
      Switch
    </button>
  );
}

describe("the bell", () => {
  it("asks for the tab's project only, and names it", async () => {
    const asked = world(CHEK);
    renderApp(<Bell />);
    expect(
      await screen.findByRole("button", { name: "Updates in This chek, 5 waiting" }),
    ).toBeInTheDocument();
    expect(asked).toEqual(["prj_chek"]);
  });

  it("groups by CR, newest activity first, each with its header and count", async () => {
    world(CHEK);
    const user = userEvent.setup();
    renderApp(<Bell />);
    await user.click(await screen.findByRole("button", { name: /5 waiting/ }));
    const dialog = screen.getByRole("dialog", { name: "Updates in This chek, 5 waiting" });
    const headers = within(dialog).getAllByRole("heading", { level: 3 });
    expect(headers.map((h) => h.textContent)).toEqual([
      "CR-2002 CR-2002's title",
      "CR-2001 CR-2001's title",
      "CR-2003 CR-2003's title",
    ]);
    expect(within(dialog).getByRole("link", { name: "CR-2001 CR-2001's title" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-2001&tab=foryou",
    );
    const groups = within(dialog)
      .getAllByRole("listitem")
      .filter((li) => li.querySelector("h3"));
    expect(groups.map((g) => within(g).getByText(/waiting$/).textContent)).toEqual([
      "2 waiting",
      "2 waiting",
      "1 waiting", // a single question still has its CR's header
    ]);
    const second = groups[1] as HTMLElement;
    expect(
      within(second).getByRole("link", { name: "A question for Compensation" }),
    ).toHaveAttribute("href", "/inbox/?q=D1");
    expect(within(second).getByRole("link", { name: "Compensation is asked D2" })).toBeVisible();
    expect(within(second).getByText("Read only ·")).toBeVisible();
    expect(within(dialog).queryByText(/CR-3001/)).not.toBeInTheDocument();
  });

  it("follows a project switch", async () => {
    const asked = world(CHEK);
    const user = userEvent.setup();
    renderApp(
      <>
        <Bell />
        <Switch />
      </>,
    );
    await screen.findByRole("button", { name: /This chek, 5 waiting/ });
    await user.click(screen.getByRole("button", { name: "Switch" }));
    expect(
      await screen.findByRole("button", { name: "Updates in S&OP 2027, 1 waiting" }),
    ).toBeInTheDocument();
    expect(asked).toEqual(["prj_chek", "prj_snop"]);
  });

  it("with no project chosen, shows no count and points to Home's picker", async () => {
    const asked = world(null);
    const user = userEvent.setup();
    renderApp(<Bell />);
    await user.click(await screen.findByRole("button", { name: "Updates" }));
    expect(await screen.findByText("Choose a project on Home to see its updates.")).toBeVisible();
    expect(screen.getByRole("link", { name: "Choose a project" })).toHaveAttribute(
      "href",
      "/?choose=project",
    );
    expect(screen.queryByText("Nothing waiting for you")).not.toBeInTheDocument();
    expect(asked).toEqual([]);
  });
});

/** One project with these questions and notices; returns every POST under /api/notices. */
function noticeWorld(questions: S["InboxItem"][], notices: S["NoticeItem"][]) {
  serve({ projects: [CHEK] });
  const posts: { path: string; body: unknown }[] = [];
  server.use(
    http.get("/api/inbox", () => HttpResponse.json(questions)),
    http.get("/api/notices", () =>
      HttpResponse.json(notices.map((n) => ({ ...n, project_id: CHEK.id }))),
    ),
    http.post("/api/notices/*", async ({ request }) => {
      const body: unknown = await request.json().catch(() => null);
      posts.push({ path: new URL(request.url).pathname, body });
      return new HttpResponse(null, { status: 204 });
    }),
  );
  window.sessionStorage.setItem(
    "iq_project",
    JSON.stringify({ login: "sofia.lindqvist", slug: CHEK.slug, name: CHEK.name }),
  );
  return posts;
}

describe("the bell's notices", () => {
  it("an unseen notice is a dot only while nothing waits, named; opening marks it seen", async () => {
    const posts = noticeWorld([], [noticeItem(started())]);
    const user = userEvent.setup();
    renderApp(<Bell />);
    const trigger = await screen.findByRole("button", {
      name: "Updates in This chek, 1 new notice",
    });
    expect(trigger.querySelector("span.rounded-full")).not.toBeNull();
    expect(trigger).not.toHaveTextContent(/\d/);
    await user.click(trigger);
    const dialog = screen.getByRole("dialog");
    expect(
      within(dialog).getByRole("link", { name: "Mei Chen is changing your request in CR-1061" }),
    ).toHaveAttribute("href", "/requests/?cr=CR-1042&tab=foryou&at=notice-501");
    expect(within(dialog).queryByText(/waiting/)).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("link", { name: "See all" })).not.toBeInTheDocument();
    await vi.waitFor(() => {
      expect(posts).toEqual([{ path: "/api/notices/seen", body: { ids: [501] } }]);
    });
    await user.keyboard("{Escape}");
    const after = await screen.findByRole("button", { name: "Updates in This chek" });
    expect(after.querySelector("span.rounded-full")).toBeNull();
  });

  it("with questions waiting, the number counts questions only; notices join their CR's group", async () => {
    noticeWorld([item("CR-1042", "D4")], [noticeItem(replaced())]);
    const user = userEvent.setup();
    renderApp(<Bell />);
    await user.click(
      await screen.findByRole("button", { name: "Updates in This chek, 1 waiting, 1 new notice" }),
    );
    const dialog = screen.getByRole("dialog");
    const [group] = within(dialog)
      .getAllByRole("listitem")
      .filter((li) => li.querySelector("h3"));
    if (!group) throw new Error("no group");
    expect(within(group).getByText("1 waiting")).toBeVisible();
    expect(within(group).getByRole("link", { name: /^A question for/ })).toBeVisible();
    expect(
      within(group).getByRole("link", { name: "CR-1061 changes nothing Sales Operations signed" }),
    ).toHaveAccessibleDescription("ERPNext is checked against CR-1061's contract now");
  });

  it("Dismiss holds the row with Undo, and Undo restores it with a POST", async () => {
    const posts = noticeWorld([], [noticeItem(replaced(), true)]);
    const user = userEvent.setup();
    renderApp(<Bell />);
    await user.click(await screen.findByRole("button", { name: "Updates in This chek" }));
    await user.click(
      screen.getByRole("button", {
        name: "Dismiss: CR-1061 changes nothing Sales Operations signed",
      }),
    );
    const undo = await screen.findByRole("button", { name: "Undo" });
    expect(undo).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent("Notice dismissed.");
    await user.click(undo);
    expect(await screen.findByRole("link", { name: /changes nothing/ })).toBeVisible();
    await vi.waitFor(() => {
      expect(
        screen.getByRole("button", {
          name: "Dismiss: CR-1061 changes nothing Sales Operations signed",
        }),
      ).toHaveFocus(); // Undo puts focus back on the row, never the page
    });
    expect(posts.map((p) => p.path)).toEqual([
      "/api/notices/502/dismiss",
      "/api/notices/502/restore",
    ]);
  });

  it("a notices error is its own line; the questions still show", async () => {
    noticeWorld([item("CR-1042", "D4")], []);
    server.use(
      http.get("/api/notices", () =>
        HttpResponse.json({ detail: "The database is unavailable." }, { status: 503 }),
      ),
    );
    const user = userEvent.setup();
    renderApp(<Bell />);
    await user.click(await screen.findByRole("button", { name: /1 waiting/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Notices didn't load: The database is unavailable.",
    );
    expect(screen.getByRole("link", { name: /^A question for/ })).toBeVisible();
  });

  it("empty: says notices show here too", async () => {
    noticeWorld([], []);
    const user = userEvent.setup();
    renderApp(<Bell />);
    await user.click(await screen.findByRole("button", { name: "Updates in This chek" }));
    expect(await screen.findByText("Nothing waiting for you")).toBeVisible();
    expect(
      screen.getByText(/and so does news of a change to a contract you raised or signed/),
    ).toBeVisible();
  });
});
