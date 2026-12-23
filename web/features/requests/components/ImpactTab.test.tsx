import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const IMPACT = "/requests/?cr=CR-1042&tab=impact";
const KENJI = { user: "kenji.watanabe", role: "editor" as const };

describe("the Impact tab", () => {
  it("shows each repo's state, then where the change lands with LOGIQ's notes and cited lines", async () => {
    serveCr({ impact: "done" });
    at(IMPACT);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(await screen.findByRole("heading", { name: "Code explored" })).toBeInTheDocument();
    const steps = screen.getByRole("list", { name: "Exploration, step by step" });
    expect(within(steps).getAllByRole("listitem")).toHaveLength(3);
    expect(within(steps).getByText("Explored at a91f0c2")).toBeInTheDocument();
    // The repo's connection is named from its plugin's manifest, not its ID.
    expect(await within(steps).findAllByText("GitHub")).toHaveLength(2);
    expect(within(steps).queryByText("github")).toBeNull();
    expect(within(steps).getByText("Read 9 functions in 5 files")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /Likely lands here · 3 files/ }),
    ).toBeInTheDocument();

    const basis = screen.getByRole("list", { name: "Functions in basis.py" });
    expect(within(basis).getAllByText("Likely changes")).toHaveLength(2);
    expect(within(basis).getByText("Read, no change")).toBeInTheDocument();
    expect(within(basis).getByText("Ranked, not read")).toBeInTheDocument();
    expect(within(basis).getByText(/Ranked 13th/)).toBeInTheDocument();
    const cited = within(basis).getByRole("link", {
      name: "basis.py lines 58, 61 to 64 at a91f0c2, opens in a new tab",
    });
    expect(cited).toHaveAttribute("target", "_blank");
    expect(cited).toHaveAttribute("rel", "noopener noreferrer");
    expect(cited).toHaveTextContent("L58 L61–L64");

    // comp-sync's plugin gave no url: its lines are plain text.
    const exportFns = screen.getByRole("list", { name: "Functions in export.py" });
    expect(within(exportFns).queryByRole("link")).toBeNull();
    expect(within(exportFns).getByText("L31–L39")).toBeInTheDocument();

    expect(screen.getByRole("link", { name: "1 author not in the profile" })).toBeInTheDocument();
    expect(screen.getAllByText("No tests")).toHaveLength(1);
    const [more] = screen.getAllByRole("button", { name: /What it touches · 2/ });
    if (more) await user.click(more);
    const touches = await screen.findByRole("list", { name: "What basis.py touches" });
    expect(within(touches).getByText("make_commission_entries")).toBeInTheDocument();
    expect(within(touches).getByText("Callee")).toBeInTheDocument();
    // a read with no Linker result (before it shipped: CR-1060) offers Explore again
    expect(screen.getByRole("button", { name: /Explore again/ })).toBeInTheDocument();
  });

  it("before LOGIQ's notes, claims nothing: files by rank, functions not read, and Retry", async () => {
    serveCr({ impact: "lqfail" });
    at(IMPACT);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("heading", { name: "LOGIQ didn't finish reading" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/The run stopped: the model call timed out/)).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /Found in the index · 5 files, by rank/ }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Likely changes")).toBeNull();
    expect(screen.getAllByText("Not read").length).toBeGreaterThan(0);
    expect(
      screen.getByText("Syncs the repos again, maps the impact, and LOGIQ reads it again"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "Exploring the code" })).toBeInTheDocument();
  });

  it("a repo it lost access to: the banner, the row's reason, Reconnect and Explore again", async () => {
    serveCr({ impact: "blocked" });
    at(IMPACT);
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("heading", { name: "Explored without comp-sync" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "kestrel-co/comp-sync can't be read right now",
    );
    expect(
      screen.getByText(/No access: the GitHub App no longer has this repo/),
    ).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Reconnect GitHub" })).toHaveAttribute(
      "href",
      "/integrations/?connection=con_github",
    );
    expect(screen.getByRole("button", { name: "Explore again" })).toBeInTheDocument();
  });

  it("a refused Explore again stops at once and shows the API's reason", async () => {
    serveCr({
      impact: "stale",
      refuseRetry: "CR-1042 is awaiting answers; it explores again once they're in.",
    });
    at(IMPACT);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const button = await screen.findByRole("button", { name: "Explore again" });
    await user.click(button);
    expect(
      await screen.findByText(/It didn't start: CR-1042 is awaiting answers/),
    ).toBeInTheDocument();
    expect(button).not.toHaveAttribute("data-pending");
  });

  it("an accepted retry keeps the button pending while the stage hasn't moved", async () => {
    serveCr({ impact: "stale", stuckRetry: true });
    at(IMPACT);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    const button = await screen.findByRole("button", { name: "Explore again" });
    await user.click(button);
    await waitFor(() => {
      expect(button).toHaveAttribute("data-pending", "true");
    });
    expect(screen.queryByText(/It didn't start/)).toBeNull();
  });

  it("with no code connection, says the impact isn't mapped and isn't held against the risk", async () => {
    serveCr({ impact: "nocode" });
    at(IMPACT);
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("heading", { name: "No code system is connected" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/stay unmeasured, not failed/)).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Exploration, step by step" })).toBeNull();
  });

  it("a refused reply is a finding, with no action", async () => {
    serveCr({ impact: "lqbad" });
    at(IMPACT);
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("heading", { name: "LOGIQ couldn't read the code" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Finding ·/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Explore again|Retry/ })).toBeNull();
  });

  it("before any exploration, it's not readable yet", async () => {
    serveCr({});
    at(IMPACT);
    renderApp(<CrPage />);
    expect(await screen.findByRole("heading", { name: "Not readable yet" })).toBeInTheDocument();
  });
});

describe("questions the code raised", () => {
  it("shows where in the code a question came from", async () => {
    serveCr({ impact: "done", fromCode: true, user: "tomas.ferreira" });
    at("/requests/?cr=CR-1042");
    renderApp(<CrPage />, { user: "tomas.ferreira", role: "editor" });
    expect(await screen.findByText("From the code:")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "basis.py lines 58 to 64, opens in a new tab" }),
    ).toHaveTextContent("L58–L64");
  });

  it("the author question: Yes opens a person picker, and Send waits for a person", async () => {
    const world = serveCr({ impact: "done", fromCode: true, user: KENJI.user });
    at("/requests/?cr=CR-1042");
    const user = userEvent.setup();
    renderApp(<CrPage />, KENJI);
    const group = await screen.findByRole("radiogroup", {
      name: /Is Ravi Okafor, who wrote much of/,
    });
    expect(screen.getByText("Doesn't hold up the request")).toBeInTheDocument();
    expect(within(group).queryByRole("radio", { name: /Other/ })).toBeNull();
    expect(within(group).getAllByRole("radio")).toHaveLength(3);
    expect(
      await within(group).findByRole("radio", {
        name: /No: an outside contributor Kestrel Components answers for/,
      }),
    ).toBeInTheDocument();
    const send = screen.getByRole("button", { name: "Send answer" });
    await user.click(within(group).getByRole("radio", { name: /Yes, they're in the profile/ }));
    // The person choice opens anchored to the row, never pushing the card down.
    const picker = await screen.findByRole("dialog", { name: "Who are they in the profile?" });
    expect(send).toBeDisabled();
    await user.click(within(picker).getByRole("option", { name: /Ola Nwosu/ }));
    await user.click(within(picker).getByRole("button", { name: "Choose Ola" }));
    expect(within(group).getByRole("radio", { name: /Yes: Ola Nwosu/ })).toBeChecked();
    expect(
      screen.getByRole("button", { name: "Change who they are in the profile" }),
    ).toBeVisible();
    expect(send).toBeEnabled();
    await user.click(send);
    expect(await screen.findByText(/You answered/)).toHaveTextContent(
      "You answered A1 at 10:03: Yes, Ola Nwosu.",
    );
    expect(world.authorAnswer?.option_id).toBe("member:per_ola.nwosu");
  });

  it("an outside option sends at once, with no picker", async () => {
    const world = serveCr({ impact: "done", fromCode: true, user: KENJI.user });
    at("/requests/?cr=CR-1042");
    const user = userEvent.setup();
    renderApp(<CrPage />, KENJI);
    await user.click(
      await screen.findByRole("radio", { name: /not Kestrel Components' to answer for/ }),
    );
    expect(screen.queryByRole("combobox")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Send answer" }));
    expect(await screen.findByText(/You answered/)).toHaveTextContent(/You answered A1/);
    expect(world.authorAnswer?.option_id).toBe("external_not_accountable");
  });

  it("the running card says LOGIQ is reading the code while it explores", async () => {
    serveCr({ impact: "reading" });
    at("/requests/?cr=CR-1042");
    renderApp(<CrPage />);
    expect(
      await screen.findByRole("heading", { name: "LOGIQ is reading the code" }),
    ).toBeInTheDocument();
  });
});
