// Requester-first clarification and confirmed routing (ADR 0010, ADR 0014) on the mocked API: the
// CR header's line (Home's mentions are in ComposerMentions.test.tsx), the proposal and Ask (a
// department or a person), I'll answer, the approval, the stated state on For you and the Contract
// tab, mentions in a reply, the Mentioned card, and the inbox. Assign and the department's views
// are in Assign.test.tsx.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { DECISIONS, D4_DECISION, LENA as LENA_REF, SOFIA } from "@/test/cr1042";
import { CrPage } from "./CrPage";
import { DecisionList } from "./DecisionList";
import { InboxPage } from "./InboxPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
});

const CR = "/requests/?cr=CR-1042";
const LENA = { user: "lena.brandt", role: "editor" as const };
const JOEL = { user: "joel.mensah", role: "editor" as const };
const sentTo = (sent: { path: string; body: unknown }[] | undefined, end: string) =>
  (sent ?? []).filter((s) => s.path.endsWith(end)).map((s) => s.body);

describe("the CR page, requester first", () => {
  it("names the departments in the header when some were chosen", async () => {
    serveCr({ autoRoute: ["Compensation", "Sales Operations"] });
    at(CR);
    renderApp(<CrPage />);
    expect(
      await screen.findByText("Questions go straight to Compensation and Sales Operations"),
    ).toBeInTheDocument();
  });

  it("names the people mentioned on Home in the header too, after the departments", async () => {
    serveCr({ autoRoute: ["Compensation"], autoRoutePeople: [LENA_REF] });
    at(CR);
    renderApp(<CrPage />);
    expect(
      await screen.findByText("Questions go straight to Compensation and Lena Brandt"),
    ).toBeInTheDocument();
  });

  it("proposes Compensation to the requester; Ask asks its sign-off people and says who", async () => {
    const world = serveCr({ routing: "proposal" });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const strip = await screen.findByText("This needs Compensation to decide. Ask Lena?");
    expect(strip).toBeInTheDocument();
    expect(screen.getAllByText("asks you")[0]).toBeInTheDocument();
    // The options wait for "I'll answer".
    expect(screen.queryByRole("radio", { name: /An accelerator/ })).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Its answer sets a commission rule, and Lena Brandt signs off for Compensation.",
      ),
    ).toBeInTheDocument();
    const ask = screen.getByRole("button", { name: "Ask Lena" });
    expect(ask).toHaveAccessibleDescription(strip.textContent);
    await user.click(ask);
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/department")).toEqual([{ department_id: "dep_compensation" }]);
    });
    expect(await screen.findByText("Asked Lena Brandt and 2 others about D4.")).toBeInTheDocument();
    // The card leaves: For you now waits on Finance's people, together.
    expect(await screen.findByText("Waiting on 3 people")).toBeInTheDocument();
    expect(screen.getByText("Lena Brandt, Tomás Ferreira and Marcus Delaney")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remind Compensation" })).toBeInTheDocument();
  });

  it("asks a department or a person from the anchored picker", async () => {
    const world = serveCr({ routing: "proposal" });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Ask a department or person" }));
    const picker = await screen.findByRole("dialog", { name: "Ask a department or person" });
    expect(
      within(picker).getByRole("option", { name: /^Compensation\s*Suggested/ }),
    ).toHaveAttribute("aria-selected", "true");
    expect(within(picker).getByRole("option", { name: /^HR & Legal/ })).toHaveTextContent(
      "Nobody signs off: it comes back to you",
    );
    expect(within(picker).getByRole("group", { name: "People in Commission FY27" })).toBeVisible();
    expect(
      within(picker).queryByRole("option", { name: /Sofia Lindqvist/ }),
    ).not.toBeInTheDocument();
    await user.click(within(picker).getByRole("option", { name: /Aisha Karim/ }));
    await user.click(within(picker).getByRole("button", { name: "Ask Aisha" }));
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/department")).toEqual([{ person_id: "per_aisha.karim" }]);
    });
  });

  it("lets the requester answer it themselves: stated, and shown so", async () => {
    const world = serveCr({ routing: "proposal" });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "I'll answer" }));
    expect(screen.getByText("You're answering for Compensation.")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /An accelerator/ }));
    await user.click(screen.getByRole("button", { name: "Send answer" }));
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/answers")).toEqual([{ option_id: "accelerator" }]);
    });
    expect(await screen.findByText("Stated")).toBeInTheDocument();
    expect(
      screen.getByText(
        (_, el) => el?.textContent === "Stated by you · not yet approved by Compensation",
        { selector: "p" },
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/^Lena Brandt was asked to approve it .*10:41\.$/)).toBeInTheDocument();
    expect(
      screen.getByText(
        (_, el) =>
          /^Lena Brandt \(Compensation\) to approve your answer to D4/.test(el?.textContent ?? ""),
        { selector: "p" },
      ),
    ).toBeInTheDocument();
  });

  it("lists what still waits for a department's approval on the Contract tab", async () => {
    serveCr({ routing: "stated" });
    at(`${CR}&tab=contract`);
    renderApp(<CrPage />);
    expect(
      await screen.findByText("1 answer waits for their department's approval"),
    ).toBeInTheDocument();
    expect(screen.getByText("Lena Brandt · Compensation")).toBeInTheDocument();
  });

  it("asks the holder to approve the requester's stated answer, preselected", async () => {
    const world = serveCr({ routing: "stated", user: LENA.user });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />, LENA);
    expect(await screen.findByText("Compensation")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Sofia answered this for Compensation. Approve it, or choose another answer.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /An accelerator.*Sofia's answer/ })).toBeChecked();
    await user.click(screen.getByRole("radio", { name: /A cap/ }));
    expect(screen.getByRole("button", { name: "Send this answer instead" })).toBeInTheDocument();
    expect(screen.getByText(/Your answer replaces Sofia's/)).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /An accelerator/ }));
    await user.click(screen.getByRole("button", { name: "Approve Sofia's answer" }));
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/answers")).toEqual([{ option_id: "accelerator" }]);
    });
  });

  it("tells a mentioned department's people, asking nothing of them", async () => {
    serveCr({ mentioned: true, user: JOEL.user });
    at(CR);
    renderApp(<CrPage />, JOEL);
    expect(await screen.findByText("Sofia mentioned HR & Legal on CR-1042")).toBeInTheDocument();
    expect(screen.getByText(/You're in HR & Legal\. Nothing is asked of you/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Reply in the Conversation" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1042&tab=conversation",
    );
  });
});

describe("the owner's waiting list", () => {
  it("reminds every question in a group, not only the first", async () => {
    const world = serveCr({ routing: "asked" });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText(/· 2 questions/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remind Compensation" }));
    expect(await screen.findByText("Reminder sent")).toBeInTheDocument();
    expect((world.sent ?? []).map((s) => s.path).filter((p) => p.endsWith("/reminders"))).toEqual([
      "/api/questions/Q-1042-05/reminders",
      "/api/questions/Q-1042-01/reminders",
    ]);
  });

  it("opens a question already with a department, where the requester can answer it", async () => {
    serveCr({ routing: "asked" });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const question = await screen.findByRole("button", {
      name: "What happens to the rate once a rep's quarter passes quota?",
    });
    expect(question).toHaveAttribute("aria-expanded", "false");
    await user.click(question);
    expect(question).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByText(
        /^Waiting on Lena, Tomás and Marcus since .*\. You can answer it yourself\.$/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send my answer" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Ask a department or person" })).toBeInTheDocument();
  });

  it("shows a stated decision in Simulate's list, with nobody in the who column", () => {
    const stated = {
      ...D4_DECISION,
      decision: {
        ...D4_DECISION.decision,
        by: SOFIA,
        awaiting: { id: "dep_compensation", name: "Compensation" },
      },
    };
    serveCr({});
    renderApp(<DecisionList decisions={[...DECISIONS, stated]} />);
    expect(
      screen.getByText(
        (_, el) => el?.textContent === "Stated by Sofia · not yet approved by Compensation",
        { selector: "p" },
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "D4 counts for this request now. Its department approves it before the contract is final.",
      ),
    ).toBeInTheDocument();
  });
});

describe("a department that has decided", () => {
  it("leaves the requester no Change my answer once Finance decided it", async () => {
    serveCr({ routing: "decided" });
    at(CR);
    renderApp(<CrPage />);
    expect(await screen.findByText("Lena Brandt decided it.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Change my answer" })).not.toBeInTheDocument();
  });
});

describe("mentions in a reply", () => {
  it("sends the departments and people picked; the text itself mentions nobody", async () => {
    const world = serveCr({ routing: "proposal" });
    at(`${CR}&tab=conversation`);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const reply = await screen.findByRole("textbox", { name: "Reply" });
    await user.type(reply, "Compensation, please look{Enter}");
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/messages")).toEqual([
        { text: "Compensation, please look", mentions: [] },
      ]);
    });
    await user.click(screen.getByRole("button", { name: "Mention" }));
    let picker = await screen.findByRole("dialog", { name: "Mention a department or person" });
    // People first: a person is the usual mention.
    const [people, departments] = within(picker).getAllByRole("group");
    expect(people).toHaveAccessibleName("People in Commission FY27");
    expect(departments).toHaveAccessibleName("Departments");
    expect(within(picker).getByRole("option", { name: /^Compensation/ })).toHaveTextContent(
      "Lena Brandt signs off · asks D4",
    );
    await user.click(within(picker).getByRole("option", { name: /^Compensation/ }));
    expect(await screen.findByRole("button", { name: "Remove Compensation" })).toBeInTheDocument();
    expect(screen.getByText("Mentioned Compensation.")).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(reply).toHaveFocus();
    });
    await user.click(screen.getByRole("button", { name: "Mention" }));
    picker = await screen.findByRole("dialog", { name: "Mention a department or person" });
    expect(within(picker).getByText(/^Up to 3 in one reply · 1 chosen\./)).toBeVisible();
    await user.click(within(picker).getByRole("option", { name: /Joel Mensah/ }));
    expect(await screen.findByText("2 of 3 mentioned")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove Joel Mensah" }));
    expect(reply).toHaveFocus();
    await user.type(reply, "Over to Compensation{Enter}");
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/messages")[1]).toEqual({
        text: "Over to Compensation",
        mentions: [{ department_id: "dep_compensation" }],
      });
    });
    // The reply shows what its mention asked, and of whom (ADR 0010 §2).
    expect(
      await screen.findByText(
        (_, el) => el?.textContent === "Mentioned Compensation · asked Lena Brandt and 2 others D4",
        { selector: "span" },
      ),
    ).toBeInTheDocument();
  });

  it("opens the list on typing @, filtered; a pick adds a person and drops the @", async () => {
    const world = serveCr({ routing: "proposal" });
    at(`${CR}&tab=conversation`);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const reply = await screen.findByRole("textbox", { name: "Reply" });
    await user.type(reply, "Hi @");
    const picker = await screen.findByRole("dialog", { name: "Mention a department or person" });
    await user.keyboard("le");
    expect(within(picker).getByRole("option", { name: /Lena Brandt/ })).toBeVisible();
    expect(within(picker).queryByRole("option", { name: /Aisha Karim/ })).not.toBeInTheDocument();
    await user.click(within(picker).getByRole("option", { name: /Lena Brandt/ }));
    expect(await screen.findByRole("button", { name: "Remove Lena Brandt" })).toBeInTheDocument();
    expect(reply).toHaveValue("Hi ");
    await user.type(reply, "{Enter}");
    await vi.waitFor(() => {
      expect(sentTo(world.sent, "/messages")).toEqual([
        { text: "Hi", mentions: [{ person_id: "per_lena.brandt" }] },
      ]);
    });
  });

  it("offers no Mention button to anyone but the requester", async () => {
    serveCr({ user: LENA.user });
    at(`${CR}&tab=conversation`);
    renderApp(<CrPage />, LENA);
    expect(await screen.findByRole("textbox", { name: "Reply" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mention" })).not.toBeInTheDocument();
  });
});

describe("the inbox", () => {
  it("titles an approval with the requester's name and links to review it", async () => {
    serveCr({ routing: "stated", user: LENA.user });
    at("/inbox/");
    renderApp(<InboxPage />, LENA);
    expect(await screen.findByText("Approve Sofia's answer for Compensation")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Review D4/ })).toHaveAttribute(
      "href",
      "/inbox/?q=Q-1042-05",
    );
  });
});
