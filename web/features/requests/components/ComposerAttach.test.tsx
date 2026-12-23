// Home's Attach on the mocked
// API: the three states the endpoint sends and a viewer's 403, the picker's grouped rows and its
// honest line when more wait than it holds, and what a send carries once a ticket fills the box, is
// edited, or has its mark removed.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveCr, server } from "@/test/msw";
import { INTEGRATIONS, JIRA_INTEGRATION } from "@/test/fixtures";
import {
  noneWaiting,
  ticket,
  tickets,
  ticketsReply,
  WAITING,
  type TicketsState,
} from "@/test/cr-tickets-api";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import type { CrWorld } from "@/test/cr-api";
import { HomePage } from "./HomePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
});

const BOX = "Describe a change in Commission FY27";
const PICKER = "Attach a ticket";
const REQ_14 = /REQ-14 Commission on renewals is paid twice/;

/** Home with these tickets waiting, and Jira among the installed integrations, so its own name is
 * there to be read (never a word of ours). */
async function home(waiting?: TicketsState) {
  const world = serveCr({ stage: "none" });
  server.use(
    http.get("/api/integrations", () => HttpResponse.json([...INTEGRATIONS, JIRA_INTEGRATION])),
    http.get("/api/projects/:pid/tickets", () => {
      const { status, body } = ticketsReply(waiting);
      return HttpResponse.json(body as object, { status });
    }),
  );
  at("/");
  const user = userEvent.setup();
  renderApp(<HomePage />);
  const box = await screen.findByRole("textbox", { name: BOX });
  return { user, box, world };
}

const attach = () => screen.getByRole("button", { name: "Attach" });
const created = (world: CrWorld) =>
  (world.sent ?? []).filter((s) => s.path.endsWith("/crs")).map((s) => s.body);

describe("Attach, in each state the API sends", () => {
  it("stays as it is with no ticket system connected", async () => {
    await home();
    await vi.waitFor(() => {
      expect(screen.getByText("Text only for now")).toBeInTheDocument();
    });
    expect(attach()).toBeDisabled();
    expect(attach()).toHaveAccessibleDescription("Text only for now");
  });

  it("says what's waiting where, naming the system from its own data", async () => {
    await home(noneWaiting());
    expect(await screen.findByText("Nothing is waiting in Jira")).toBeInTheDocument();
    expect(attach()).toBeDisabled();
    expect(screen.queryByText("Text only for now")).not.toBeInTheDocument();
  });

  it("opens the waiting tickets once the API says ready", async () => {
    const { user } = await home(tickets());
    await vi.waitFor(() => {
      expect(attach()).toBeEnabled();
    });
    expect(screen.queryByText("Text only for now")).not.toBeInTheDocument();
    await user.click(attach());
    const picker = await screen.findByRole("dialog", { name: PICKER });
    const [req, disp] = within(picker).getAllByRole("group");
    expect(req).toHaveAccessibleName("REQ · Change requests");
    expect(disp).toHaveAccessibleName("DISP · Disputes");
    expect(within(picker).getByRole("option", { name: REQ_14 })).toHaveTextContent("Priya Raman");
    // Every waiting ticket is in the list, so nothing claims to be more than it is.
    expect(within(picker).queryByText(/most recently changed/)).not.toBeInTheDocument();
    await user.type(within(picker).getByRole("searchbox"), "DISP-3");
    expect(within(picker).queryByRole("option", { name: REQ_14 })).toBeNull();
    expect(within(picker).getByRole("option", { name: /DISP-3/ })).toBeVisible();
  });

  it("says how many of how many when more wait than it was sent", async () => {
    const { user } = await home(tickets({ tickets: WAITING, waiting: 1432, limit: 2 }));
    await vi.waitFor(() => {
      expect(attach()).toBeEnabled();
    });
    await user.click(attach());
    const picker = await screen.findByRole("dialog", { name: PICKER });
    expect(
      within(picker).getByText("The 2 most recently changed, of 1,432 waiting."),
    ).toBeVisible();
  });

  it("leaves Attach alone when the list can't be read, with no error over the composer", async () => {
    await home("forbidden");
    await vi.waitFor(() => {
      expect(screen.getByText("Text only for now")).toBeInTheDocument();
    });
    expect(attach()).toBeDisabled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("a chosen ticket", () => {
  it("fills the box with the ticket's own words, keeps them editable, and sends the link", async () => {
    const { user, box, world } = await home(tickets());
    await vi.waitFor(() => {
      expect(attach()).toBeEnabled();
    });
    await user.click(attach());
    await user.click(
      within(await screen.findByRole("dialog", { name: PICKER })).getByRole("option", {
        name: REQ_14,
      }),
    );
    const filled = WAITING[0]?.request ?? "";
    await vi.waitFor(() => {
      expect(box).toHaveValue(filled);
    });
    expect(box).toHaveFocus();
    expect(screen.getByText("REQ-14")).toBeVisible();
    // Still the person's own words: typing on is kept, and the mark stays.
    await user.type(box, " Only the renewals team.");
    // The one attached is taken: picking it again would only overwrite what was typed.
    await user.click(attach());
    expect(
      within(await screen.findByRole("dialog", { name: PICKER })).getByRole("option", {
        name: REQ_14,
      }),
    ).toHaveAttribute("aria-disabled", "true");
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Don't link this request to REQ-14" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Send" }));
    await vi.waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/requests/?cr=CR-1042&tab=foryou");
    });
    expect(created(world)).toEqual([
      {
        text: `${filled} Only the renewals team.`,
        auto_route_departments: [],
        auto_route_people: [],
        ticket: { system: "jira", key: "REQ-14" },
      },
    ]);
  });

  it("sends the text with no ticket behind it once the mark is removed", async () => {
    const one = ticket({ key: "REQ-14", summary: "Pay on renewals" });
    const { user, box, world } = await home(tickets({ tickets: [one] }));
    await vi.waitFor(() => {
      expect(attach()).toBeEnabled();
    });
    await user.click(attach());
    await user.click(
      within(await screen.findByRole("dialog", { name: PICKER })).getByRole("option", {
        name: /REQ-14/,
      }),
    );
    await vi.waitFor(() => {
      expect(box).toHaveValue(one.request);
    });
    await user.click(screen.getByRole("button", { name: "Don't link this request to REQ-14" }));
    expect(screen.queryByText("REQ-14")).not.toBeInTheDocument();
    expect(box).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Send" }));
    await vi.waitFor(() => {
      expect(nav.push).toHaveBeenCalled();
    });
    expect(created(world)[0]).not.toHaveProperty("ticket");
  });
});
