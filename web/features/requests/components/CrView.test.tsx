import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { pinToday } from "@/test/clock";
import { serveCr } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const CR = "/requests/?cr=CR-1042";
const LENA = { user: "lena.brandt", role: "editor" as const };

describe("the CR page", () => {
  it("lands the requirement owner on what the request waits on, with a reminder", async () => {
    pinToday();
    serveCr({});
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Pay 8% commission on closed deals, net of customer credits, from next quarter",
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /For you/, selected: true })).toBeInTheDocument();
    expect(await screen.findByText("Waiting on 1 person")).toBeInTheDocument();
    expect(within(screen.getByRole("tabpanel")).getByText("4 of 5 answered")).toBeInTheDocument();
    // Grouped by who it waits on, in plain words (ADR 0010 §6): never a role slug.
    // A relative time, exact on hover (the Relative Time Rule); the · bound by no-break spaces.
    const since = screen.getByText(/\(Compensation\)/);
    expect(since).toHaveTextContent(/\(Compensation\)\s·\s1 question\s·\sasked \d+ days? ago$/);
    expect(within(since).getByText(/ago$/)).toHaveAttribute("title", "13 Nov 2026, 09:41");
    expect(screen.queryByText(/asks [a-z]+-[a-z]+/)).not.toBeInTheDocument();
    expect(screen.getByText("Risk so far")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remind Lena" }));
    expect(await screen.findByText("Reminder sent")).toBeInTheDocument();
  });

  it("asks the routed person their question; the answer saves and shows as answered", async () => {
    const world = serveCr({ user: LENA.user });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />, LENA);
    expect(await screen.findByRole("tab", { name: /For you.*1 need you/ })).toBeInTheDocument();
    const group = await screen.findByRole("radiogroup", {
      name: "What happens to the rate once a rep's quarter passes quota?",
    });
    expect(
      within(group).getByText("BD-101 pays 8% × $252,500 + $100 above quota = $20,300."),
    ).toBeInTheDocument();
    const send = screen.getByRole("button", { name: "Send answer" });
    expect(send).toBeDisabled();
    await user.click(within(group).getByRole("radio", { name: /A cap/ }));
    await user.click(send);
    expect(await screen.findByText("Nothing waiting for you")).toBeInTheDocument();
    expect(screen.getByText(/You answered/)).toHaveTextContent(
      "You answered D4 at 10:34: A cap: no commission above 100% of quota.",
    );
    expect(world.answer?.option_id).toBe("cap");
  });

  it("answers in the person's own words with Other, and keeps the choice when saving fails", async () => {
    serveCr({ user: LENA.user });
    at(CR);
    const user = userEvent.setup();
    // Signed in as Lena in the UI, but the API sees Sofia: it answers 403.
    renderApp(<CrPage />, { ...LENA, user: LENA.user });
    await user.click(await screen.findByRole("radio", { name: /Other/ }));
    await user.type(
      screen.getByRole("textbox", { name: "Your answer, in your own words" }),
      "Above 110% only",
    );
    serveCr({ user: "sofia.lindqvist" });
    await user.click(screen.getByRole("button", { name: "Send answer" }));
    expect(await screen.findByText("Your answer wasn't saved")).toBeInTheDocument();
    expect(screen.getByText(/it isn't waiting on you/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Other/ })).toBeChecked();
  });

  it("follows LOGIQ's run, then shows what it found", async () => {
    serveCr({ stage: "running" });
    at(CR);
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("heading", { name: "LOGIQ is reading the request" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Waiting on 1 person", {}, { timeout: 4_000 }),
    ).toBeInTheDocument();
  });

  it("says LOGIQ didn't finish, and Try again at the top confirms in place and retries", async () => {
    const world = serveCr({ stage: "failed" });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText(/Try again or Edit request, at the top/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("group", { name: /Run LOGIQ again\?/ })).toHaveTextContent(
      "It reads the request from the start.",
    );
    expect(screen.getByRole("button", { name: "Run again" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Run again" }));
    await vi.waitFor(() => {
      expect(world.stage).not.toBe("failed");
    });
  });

  it("moves between tabs through the URL", async () => {
    serveCr({});
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("tab", { name: "Risk" }));
    expect(nav.push).toHaveBeenCalledWith("/requests/?cr=CR-1042&tab=risk");
  });

  it("shows Conversation oldest first, with the questions and the answers, and a reply box", async () => {
    serveCr({});
    at(`${CR}&tab=conversation`);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText("Oldest first")).toBeInTheDocument();
    expect(screen.getAllByText("LOGIQ").length).toBeGreaterThan(1);
    await user.click(screen.getByRole("button", { name: "Show the 4 questions" }));
    expect(screen.getByText(/Do on-account credits reduce the basis too/)).toBeInTheDocument();
    expect(screen.getByText("The policy effective at close")).toBeInTheDocument();
    const reply = screen.getByRole("textbox", { name: "Reply" });
    await user.type(reply, "Thresholds are quarterly.{Enter}");
    await vi.waitFor(() => {
      expect(reply).toHaveValue("");
    });
  });

  it("shows People by sign-off, with who isn't involved behind Show more", async () => {
    serveCr({});
    at(`${CR}&tab=people`);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText("Sign off · 3")).toBeInTheDocument();
    expect(screen.getByText("Also involved · 3")).toBeInTheDocument();
    // Departments and people, never a role slug; "By policy" is a floor's department.
    expect(screen.getByText("Compensation · signs off")).toBeInTheDocument();
    expect(screen.getByText("Mentioned · HR & Legal")).toBeInTheDocument();
    expect(screen.getByText("By policy")).toBeInTheDocument();
    expect(screen.queryByText(/\b[a-z]+-(owner|head|lead)\b/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show 1 not involved" }));
    expect(screen.getByText("Illustrative · computed by routing")).toBeInTheDocument();
  });

  it("shows Risk as scored in code, and why it's provisional", async () => {
    serveCr({});
    at(`${CR}&tab=risk`);
    renderApp(<CrPage />);
    expect(
      await screen.findByText("Impact 5 × likelihood 3 = 15, which is High."),
    ).toBeInTheDocument();
    expect(screen.getByText(/aren't measured yet/)).toBeInTheDocument();
  });

  it("shows the latest events, the rest behind Show more", async () => {
    serveCr({});
    at(`${CR}&tab=timeline`);
    renderApp(<CrPage />);
    expect(await screen.findByText("Events")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show 1 earlier event" })).toBeInTheDocument();
  });

  it("says Impact isn't readable yet, and the contract's link is disabled with its reason", async () => {
    serveCr({});
    at(`${CR}&tab=impact`);
    const { unmount } = renderApp(<CrPage />);
    expect(await screen.findByText("Not readable yet")).toBeInTheDocument();
    unmount();
    at(`${CR}&tab=contract`);
    renderApp(<CrPage />);
    expect(await screen.findByText("No contract yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open the contract" })).toBeDisabled();
    expect(screen.getByText("There's no contract yet")).toBeInTheDocument();
  });

  it("names the contract an approved simulation built and links its page", async () => {
    serveCr({ stage: "approved", contractVersion: 1 });
    at(`${CR}&tab=contract`);
    renderApp(<CrPage />);
    expect(await screen.findByText("Contract v1")).toBeInTheDocument();
    expect(screen.getByText(/PACTIQ built contract v1 from it/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the contract" })).toHaveAttribute(
      "href",
      expect.stringContaining("/requests/contract/?cr="),
    );
  });

  it("shows Simulate for a change that isn't a payout, and opens it from an old Change link", async () => {
    const world = serveCr({});
    world.changeType = "unknown";
    at(`${CR}&tab=change`);
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("tab", { name: "Simulate", selected: true }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Change" })).not.toBeInTheDocument();
  });

  it("lets the owner settle a disputed question with one of its answers", async () => {
    const world = serveCr({ disputed: true });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.click(await screen.findByRole("button", { name: "Settle this (D4)" }));
    const group = screen.getByRole("radiogroup", { name: /^Settle D4/ });
    expect(within(group).getByText(/Lena Brandt · 10:12/)).toBeInTheDocument();
    expect(within(group).getByText(/Tomás Ferreira · 10:20/)).toBeInTheDocument();
    const settle = screen.getByRole("button", { name: "Settle with this answer" });
    expect(settle).toBeDisabled();
    await user.click(within(group).getByRole("radio", { name: /A cap/ }));
    await user.click(settle);
    await vi.waitFor(() => {
      expect(world.stage).toBe("decided");
    });
    expect(world.answer?.option_id).toBe("cap");
  });

  it("asks again once someone signs off for the department nobody signed off for", async () => {
    const world = serveCr({ unassigned: true });
    at(CR);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByText("Compensation has no one who signs off")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add someone who signs off" })).toHaveAttribute(
      "href",
      "/settings/profile/",
    );
    await user.click(screen.getByRole("button", { name: "Ask again" }));
    await vi.waitFor(() => {
      expect(screen.queryByText("Compensation has no one who signs off")).not.toBeInTheDocument();
    });
    expect(world.unassigned).toBe(false);
  });

  it("says when there's no such request", async () => {
    serveCr({ stage: "none" });
    at(CR);
    renderApp(<CrPage />);
    expect(await screen.findByText("There's no request CR-1042")).toBeInTheDocument();
  });

  it("lists the project's requests when none is chosen", async () => {
    serveCr({});
    at("/requests/");
    renderApp(<CrPage />);
    expect(await screen.findByRole("heading", { name: "Requests" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "My requests" })).toBeInTheDocument();
  });
});
