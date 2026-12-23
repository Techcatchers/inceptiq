// Follow-up notices' mocked routes (ADR 0015 §13),
// registered after mockLineage so they're asked first: get_notices over a list that seen, dismiss and
// restore change as the API would, every POST recorded with its body; and the bell's inbox.
import type { Page } from "@playwright/test";
import { d4, SOFIA } from "../../test/cr1042";
import { PROJECTS, type S } from "../../test/fixtures";
import { MEI } from "../../test/notices";

const PID = PROJECTS[0]?.id ?? "prj_comp";
const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();

function question(
  cr: string,
  title: string,
  { label, minutes, ...over }: Partial<S["InboxItem"]> & { label: string; minutes: number },
): S["InboxItem"] {
  return {
    can_answer: true,
    cr_id: cr,
    project_id: PID,
    cr_title: title,
    cr_text: "",
    raised_by: SOFIA,
    raised_at: ago(minutes),
    ...over,
    question: { ...d4(null), id: `Q-${cr}`, label, asked_at: ago(minutes) },
  };
}

/** Screen 9's other groups: a question for Sales Operations, and one read only. */
export const MIXED_INBOX: S["InboxItem"][] = [
  question("CR-1058", "Count partner-sourced deals at half credit.", { label: "D2", minutes: 20 }),
  question("CR-1063", "Pay a $500 spiff on every new logo in Q1.", {
    label: "D1",
    minutes: 120,
    can_answer: false,
    raised_by: MEI,
  }),
];

export interface NoticeServed {
  /** Every POST under /api/notices, in order. */
  posts: { path: string; body: unknown }[];
}

export async function mockNotices(
  page: Page,
  o: { notices?: S["NoticeItem"][]; inbox?: S["InboxItem"][] } = {},
): Promise<NoticeServed> {
  const served: NoticeServed = { posts: [] };
  let list = structuredClone(o.notices ?? []);
  const dismissed = new Set<number>();
  await page.route(/\/api\/notices(\/[^?]*)?(\?.*)?$/, async (route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (request.method() !== "POST")
      return route.fulfill({ json: list.filter((n) => !dismissed.has(n.notice.id)) });
    const body: unknown = request.postData() ? request.postDataJSON() : null;
    served.posts.push({ path: pathname, body });
    if (pathname.endsWith("/seen")) {
      const ids = (body as S["SeenIn"]).ids;
      list = list.map((n) =>
        ids.includes(n.notice.id) ? { ...n, notice: { ...n.notice, seen: true } } : n,
      );
    }
    const m = /\/api\/notices\/(\d+)\/(dismiss|restore)$/.exec(pathname);
    if (m?.[2] === "dismiss") dismissed.add(Number(m[1]));
    if (m?.[2] === "restore") dismissed.delete(Number(m[1]));
    return route.fulfill({ status: 204 });
  });
  const inbox = o.inbox ?? [];
  await page.route(/\/api\/inbox(\?.*)?$/, (route) => route.fulfill({ json: inbox }));
  return served;
}
