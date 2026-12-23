// Requester-first clarification and confirmed routing (ADR 0010, ADR 0014),
// against
// mocked API routes typed from the contract (PRD 12 §9). Each state with axe at 0 violations at
// 1440, 880 and 390 and no overflow on the phone; then the flows: create with a department and a person
// mentioned, Ask from a proposal and from the anchored picker, Assign, @ mentions in a reply, the
// approval. SHOTS_DIR saves a full-page screenshot of each state.
import { expect, test, type Page } from "@playwright/test";
import { crWorld, mockRequests, type CrWorld } from "./fixtures/requests";
import { noAxeViolations } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const CR = "/requests/?cr=CR-1042";
const LENA = "lena.brandt";
const TOMAS = "tomas.ferreira";

interface Shot {
  name: string;
  url: string;
  world: Partial<CrWorld>;
  ready: string;
  act?: (page: Page) => Promise<void>;
}

/** A picker's entrance has finished: mid-fade, axe reads blended colours. */
const settled = (page: Page) => expect(page.locator('[data-entering="true"]')).toHaveCount(0);

const BOX = "Describe a change in Commission FY27";

/** Home's composer: mention Compensation from the button, then Lena Brandt by typing "@". */
const mentionCompensationAndLena = async (page: Page) => {
  const box = page.getByRole("textbox", { name: BOX });
  await page.getByRole("button", { name: "Mention" }).click();
  await page.getByRole("option", { name: /^Compensation/ }).click();
  await expect(box).toBeFocused();
  await box.pressSequentially("Pay 8% commission on closed deals. @");
  const picker = page.getByRole("dialog", { name: "Mention a department or person" });
  await expect(picker).toBeVisible();
  await page.keyboard.type("le");
  await expect(picker.getByRole("option", { name: /Aisha Karim/ })).toHaveCount(0);
  await picker.getByRole("option", { name: /Lena Brandt/ }).click();
  await expect(page.getByRole("button", { name: "Remove Lena Brandt" })).toBeVisible();
  await expect(box).toBeFocused();
  await expect(box).toHaveValue("Pay 8% commission on closed deals. ");
  return box;
};

const SHOTS: Shot[] = [
  {
    name: "r1-composer-open",
    url: "/",
    world: { stage: "none" },
    ready: "A person you mention signs this request themselves.",
    act: async (page) => {
      await page.getByRole("button", { name: "Mention" }).click();
      await settled(page);
    },
  },
  {
    name: "r1-composer-chosen",
    url: "/",
    world: { stage: "none" },
    ready: "2 of 3 mentioned",
    act: async (page) => {
      await mentionCompensationAndLena(page);
    },
  },
  {
    name: "r1-header",
    url: CR,
    world: {
      autoRoute: ["Compensation", "Sales Operations"],
      autoRoutePeople: [{ id: "per_lena.brandt", display_name: "Lena Brandt" }],
    },
    ready: "Questions go straight to Compensation, Sales Operations and Lena Brandt",
  },
  {
    name: "r2-proposal",
    url: CR,
    world: { routing: "proposal" },
    ready: "This needs Compensation to decide. Ask Lena?",
  },
  {
    name: "r2-ask-picker",
    url: CR,
    world: { routing: "proposal" },
    ready: "A department asks its sign-off people.",
    act: async (page) => {
      await page.getByRole("button", { name: "Ask a department or person" }).click();
      await settled(page);
    },
  },
  {
    name: "r2-answering",
    url: CR,
    world: { routing: "proposal" },
    ready: "You're answering for Compensation.",
    act: async (page) => {
      await page.getByRole("button", { name: "I'll answer" }).click();
    },
  },
  {
    name: "r2-approval",
    url: CR,
    world: { routing: "stated", user: LENA },
    ready: "Approve Sofia's answer",
  },
  { name: "r3-stated", url: CR, world: { routing: "stated" }, ready: "Stated" },
  {
    name: "r3-contract",
    url: `${CR}&tab=contract`,
    world: { routing: "stated" },
    ready: "1 answer waits for their department's approval",
  },
  { name: "r4-waiting", url: CR, world: { routing: "asked" }, ready: "Waiting on 3 people" },
  {
    name: "r4-nobody",
    url: CR,
    world: { unassigned: true },
    ready: "Compensation has no one who signs off",
  },
  {
    name: "r5-mention-picker",
    url: `${CR}&tab=conversation`,
    world: { routing: "proposal" },
    ready: "Up to 3 in one reply · 1 chosen.",
    act: async (page) => {
      await page.getByRole("button", { name: "Mention" }).click();
      await page.getByRole("option", { name: /^Compensation/ }).click();
      await page.getByRole("button", { name: "Mention" }).click();
      await settled(page);
    },
  },
  {
    name: "r5-mentioned-card",
    url: CR,
    world: { mentioned: true, user: "joel.mensah" },
    ready: "Sofia mentioned HR & Legal on CR-1042",
  },
  {
    name: "r6-inbox-approval",
    url: "/inbox/",
    world: { routing: "stated", user: LENA },
    ready: "Approve Sofia's answer for Compensation",
  },
  {
    name: "r6-phone-approval",
    url: "/inbox/?q=Q-1042-05",
    world: { routing: "stated", user: LENA },
    ready: "Approve Sofia's answer",
  },
  {
    name: "r7-signer",
    url: CR,
    world: { routing: "signoff", user: LENA },
    ready: "Compensation's question. Answer it, or assign it to someone in Compensation.",
  },
  {
    name: "r7-assign-picker",
    url: CR,
    world: { routing: "signoff", user: LENA },
    ready: "Assign D4 to someone in Compensation",
    act: async (page) => {
      await page.getByRole("button", { name: "Assign", exact: true }).click();
      await page.getByRole("option", { name: /Tomás Ferreira/ }).click();
      await settled(page);
    },
  },
  {
    name: "r7-member",
    url: CR,
    world: { routing: "signoff", user: TOMAS },
    ready: "Compensation is asked D4",
  },
  {
    name: "r7-member-inbox",
    url: "/inbox/?q=Q-1042-05",
    world: { routing: "signoff", user: TOMAS },
    ready: "The options LOGIQ gave Compensation",
  },
  {
    name: "r8-approved-alone",
    url: CR,
    world: {
      approvedAlone: {
        level: "High",
        unmatched_floors: [
          { floor: "financial_reporting", area: "risk.financial_reporting", verdict: "none" },
        ],
      },
    },
    ready: "Approved by the requester alone at High risk: no department was involved",
  },
  {
    name: "r7-assignee",
    url: CR,
    world: {
      routing: "signoff",
      user: TOMAS,
      assignee: { id: "per_tomas.ferreira", display_name: "Tomás Ferreira" },
    },
    ready: "You answer it for Compensation.",
  },
];

const WIDTHS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "880", width: 880, height: 900 },
  { label: "390", width: 390, height: 844 },
];

for (const shot of SHOTS) {
  for (const size of WIDTHS) {
    test(`${shot.name} at ${size.label}: renders with 0 axe violations`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockRequests(page, crWorld(shot.world));
      await page.goto(shot.url);
      if (shot.act) await shot.act(page);
      await expect(page.getByText(shot.ready).filter({ visible: true }).first()).toBeVisible();
      await noAxeViolations(page);
      if (size.width < 400) {
        const overflows = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflows, `overflows horizontally at ${size.label}`).toBe(false);
      }
      const dir = process.env.SHOTS_DIR;
      if (dir)
        await page.screenshot({ path: `${dir}/${shot.name}-${size.label}.png`, fullPage: true });
    });
  }
}

const sentTo = (world: CrWorld, end: string) =>
  (world.sent ?? []).filter((s) => s.path.endsWith(end)).map((s) => s.body);

test("create sends a mentioned department and person; removing a chip drops it", async ({
  page,
}) => {
  const world = crWorld({ stage: "none" });
  await mockRequests(page, world);
  await page.goto("/");
  const box = await mentionCompensationAndLena(page);
  await page.getByRole("button", { name: "Mention" }).click();
  await page.getByRole("option", { name: /Aisha Karim/ }).click();
  await expect(page.getByText("3 of 3 mentioned")).toBeVisible();
  await page.getByRole("button", { name: "Remove Aisha Karim" }).click();
  await expect(box).toBeFocused();
  await expect(page.getByText("2 of 3 mentioned")).toBeVisible();
  await box.press("Enter");
  await expect(page).toHaveURL(/cr=CR-1042/);
  expect(sentTo(world, "/crs")).toEqual([
    {
      text: "Pay 8% commission on closed deals.",
      auto_route_departments: ["dep_compensation"],
      auto_route_people: ["per_lena.brandt"],
    },
  ]);
});

test("Ask from a proposal asks the department's sign-off people", async ({ page }) => {
  const world = crWorld({ routing: "proposal" });
  await mockRequests(page, world);
  await page.goto(CR);
  await page.getByRole("button", { name: "Ask Lena" }).click();
  await expect(page.getByText("Waiting on 3 people")).toBeVisible();
  await expect(page.getByText("This needs Compensation to decide.")).toHaveCount(0);
  expect(sentTo(world, "/department")).toEqual([{ department_id: "dep_compensation" }]);
});

test("Ask a person from the anchored picker; Esc gives focus back", async ({ page }) => {
  const world = crWorld({ routing: "proposal" });
  await mockRequests(page, world);
  await page.goto(CR);
  const link = page.getByRole("button", { name: "Ask a department or person" });
  await link.click();
  const picker = page.getByRole("dialog", { name: "Ask a department or person" });
  await expect(picker.getByRole("searchbox")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(picker).toHaveCount(0);
  await expect(link).toBeFocused();
  await link.click();
  await page.keyboard.type("aisha");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await picker.getByRole("button", { name: "Ask Aisha" }).click();
  await expect.poll(() => sentTo(world, "/department")).toEqual([{ person_id: "per_aisha.karim" }]);
});

test("Assign floats over the card, chosen by typing, and hands the question over", async ({
  page,
}) => {
  const world = crWorld({ routing: "signoff", user: LENA });
  await mockRequests(page, world);
  await page.goto(CR);
  const card = page.locator("form").filter({ hasText: "Compensation's question" }).first();
  const assign = page.getByRole("button", { name: "Assign", exact: true });
  await expect(assign).toBeVisible();
  const before = await card.boundingBox();
  await assign.click();
  const picker = page.getByRole("dialog", { name: "Assign D4 to someone in Compensation" });
  await expect(
    picker.getByRole("searchbox", { name: "Filter people in Compensation" }),
  ).toBeFocused();
  // The picker floats: the card keeps its height while it's open.
  expect((await card.boundingBox())?.height).toBe(before?.height);
  await page.keyboard.press("Escape");
  await expect(picker).toHaveCount(0);
  await expect(assign).toBeFocused();
  await assign.click();
  await page.keyboard.type("tom");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await picker.getByRole("button", { name: "Assign to Tomás" }).click();
  await expect(
    page.getByText("Assigned D4 to Tomás Ferreira. Tomás answers it for Compensation."),
  ).toBeAttached();
  expect(sentTo(world, "/assign")).toEqual([{ person_id: "per_tomas.ferreira" }]);
});

test("a reply sends a department and a person; typing @ opens the list, filtered", async ({
  page,
}) => {
  const world = crWorld({ routing: "proposal" });
  await mockRequests(page, world);
  await page.goto(`${CR}&tab=conversation`);
  const reply = page.getByRole("textbox", { name: "Reply" });
  await reply.fill("Compensation, can you look?");
  await reply.press("Enter");
  await expect(reply).toHaveValue("");
  await page.getByRole("button", { name: "Mention" }).click();
  await page.getByRole("option", { name: /^Compensation/ }).click();
  await expect(reply).toBeFocused();
  await reply.pressSequentially("Over to @");
  const picker = page.getByRole("dialog", { name: "Mention a department or person" });
  await expect(picker).toBeVisible();
  await page.keyboard.type("le");
  await expect(picker.getByRole("option", { name: /Aisha Karim/ })).toHaveCount(0);
  await picker.getByRole("option", { name: /Lena Brandt/ }).click();
  await expect(page.getByRole("button", { name: "Remove Lena Brandt" })).toBeVisible();
  await expect(reply).toBeFocused();
  await expect(reply).toHaveValue("Over to ");
  await reply.press("Enter");
  await expect(reply).toHaveValue("");
  expect(sentTo(world, "/messages")).toEqual([
    { text: "Compensation, can you look?", mentions: [] },
    {
      text: "Over to",
      mentions: [{ department_id: "dep_compensation" }, { person_id: "per_lena.brandt" }],
    },
  ]);
});

test("someone other than the requester has no Mention button", async ({ page }) => {
  await mockRequests(page, crWorld({ user: LENA }));
  await page.goto(`${CR}&tab=conversation`);
  await expect(page.getByRole("textbox", { name: "Reply" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Mention" })).toHaveCount(0);
});

test("the approval sends the requester's answer as preselected", async ({ page }) => {
  const world = crWorld({ routing: "stated", user: LENA });
  await mockRequests(page, world);
  await page.goto(CR);
  await page.getByRole("button", { name: "Approve Sofia's answer" }).click();
  await expect.poll(() => sentTo(world, "/answers")).toEqual([{ option_id: "accelerator" }]);
});
