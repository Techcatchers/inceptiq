// ADR 0016 on the Impact tab (the approved impact-areas design): the areas card in each
// state, How much of a change from the server's counts, the request's own words outside the areas,
// the Linker's row, Couldn't link and text only. Against the CR-1042 world (test/cr1042-areas.ts).
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ImpactView } from "@/test/cr1042-impact";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const IMPACT = "/requests/?cr=CR-1042&tab=impact";
const AREA = "Which invoice amounts a rep is paid on";

const open = async (view: ImpactView) => {
  serveCr({ impact: view });
  at(IMPACT);
  renderApp(<CrPage />);
  return screen.findByRole("heading", { name: /What changes behind the scenes|Couldn't link/ });
};

const cards = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);

/** The first area row's one line under its label. */
const note = () => document.querySelector('[data-area="area-0"] > div > p');

/** Each area row's own state mark, not its functions' (those sit in the closed code). */
const marks = (areas: HTMLElement) =>
  [...areas.querySelectorAll(":scope > li > div > [data-state-mark]")].map((m) => m.textContent);

describe("Impact's areas", () => {
  it("leads with the areas in the requester's words, the size, the word hits, then the exploration", async () => {
    await open("areas");
    expect(cards()).toEqual([
      "What changes behind the scenes",
      "How much of a change",
      "Also matched your words",
      "Code explored",
      "Data models",
      "Not readable yet",
    ]);
    expect(screen.getByText("3 areas likely change and 1 doesn't change.")).toBeInTheDocument();
    const areas = screen.getByRole("list", { name: "Areas" });
    const rows = within(areas)
      .getAllByRole("heading", { level: 3 })
      .map((h) => h.textContent);
    expect(rows).toEqual([
      AREA,
      "Which commission policy applies, and from when",
      "What's sent to the comp model",
      "How customer credits are recorded",
    ]);
    expect(marks(areas)).toEqual([
      "Likely changes",
      "Likely changes",
      "Likely changes",
      "Read, no change",
    ]);
    // The note that set the state, as written.
    expect(note()).toHaveTextContent(/^Nets only credit notes raised against this invoice/);
    // No pills: the state mark is flat.
    for (const mark of areas.querySelectorAll("[data-state-mark]"))
      expect(mark.className).not.toMatch(/\bbg-|ring|rounded-full/);
  });

  it("Show the code opens the area's code in place, keeps focus, and hides the note", async () => {
    await open("areas");
    const user = userEvent.setup();
    const toggle = screen.getByRole("button", {
      name: `Show the code for ${AREA} · 2 functions in 2 files`,
    });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    const code = document.getElementById(toggle.getAttribute("aria-controls") ?? "");
    expect(code).not.toBeVisible();
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveFocus();
    expect(toggle).toHaveTextContent(/^Hide the code/);
    expect(code).toBeVisible();
    const fns = within(code as HTMLElement).getByRole("list", { name: "Functions in basis.py" });
    expect(within(fns).getByText("commission_basis")).toBeInTheDocument();
    expect(within(fns).queryByText("policy_for")).toBeNull(); // the other area's
    expect(fns).toHaveTextContent(
      "Lines 48–77 · Matched by meaning: basis, net · Matches your words: commission",
    );
    expect(note()).toBeNull();
    await user.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("counts the change only from the server, with each row's evidence", async () => {
    await open("areas");
    const size = screen
      .getByRole("heading", { name: "How much of a change" })
      .closest("[data-variant]");
    if (!(size instanceof HTMLElement)) throw new Error("no card");
    expect(size).toHaveTextContent("Counted from the code at a91f0c2 and 4be19d7");
    expect(size).toHaveTextContent(
      "6 functions in 3 files across 2 repos, called from 3 places outside them.",
    );
    const figures = [...size.querySelectorAll("dd[data-figure]")].map((d) => d.textContent);
    expect(figures).toEqual(["3", "6", "3", "1", "3", ""]);
    expect(size).toHaveTextContent("basis.py, selling_controller.py and export.py");
    expect(size).toHaveTextContent("LOGIQ expects these to change, and 1 is ranked but not read");
    expect(size).toHaveTextContent("In sales_invoice.py, payout.py and main.py");
    expect(size).toHaveTextContent("Ola Nwosu and Kenji Watanabe, and 1 author not in the profile");
    expect(within(size).getByRole("link", { name: "Who is this?" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1042&tab=foryou",
    );
    expect(within(size).getByRole("link", { name: "Risk" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1042&tab=risk",
    );
    expect(size).toHaveTextContent("Every count is from the index. No model estimates the size.");
  });

  it("lists the request's own words outside the areas: 3, then Show 1 more, focus on the new row", async () => {
    await open("areas");
    const user = userEvent.setup();
    const hits = screen.getByRole("list", { name: "Functions your words matched" });
    expect(within(hits).getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByText("4 functions outside the areas")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show 1 more" }));
    const rows = within(hits).getAllByRole("listitem");
    expect(rows).toHaveLength(4);
    expect(rows[3]).toHaveFocus();
    expect(screen.getByText("Showing 4 of 4")).toBeInTheDocument();
    expect(within(hits).getByText("Ranked, not read")).toBeInTheDocument();
  });

  it("the Linker's row says which of the code's words it searched with", async () => {
    await open("areas");
    const steps = screen.getByRole("list", { name: "Exploration, step by step" });
    expect(within(steps).getByText("links your words to the code")).toBeInTheDocument();
    expect(steps).toHaveTextContent(
      "Linked 4 areas, searching with your words and 7 of the code's: basis, net, policy, posting, return, quarter, payout",
    );
  });

  it("says when none of the request's words is in the code", async () => {
    await open("no_words");
    expect(
      screen.getByText(/None of your words is in the code, so it searched with the code's own/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Also matched your words" })).toBeNull();
  });

  it("while linking: one live line, and the size waits", async () => {
    serveCr({ impact: "linking" });
    at(IMPACT);
    renderApp(<CrPage />);
    expect(await screen.findByText("LOGIQ is linking your words to the code")).toBeInTheDocument();
    expect(screen.getByText(/Counted once LOGIQ has read the code/)).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Areas" })).toBeNull();
    expect(screen.getByText("Linking your words to the code")).toBeInTheDocument();
  });

  it("while reading: each area's label, the Linker's why, and Reading", async () => {
    await open("areas_reading");
    expect(
      screen.getByText("LOGIQ linked your request to 4 areas and is reading the code behind them."),
    ).toBeInTheDocument();
    expect(screen.getByText(/linked by LOGIQ, now reading/)).toBeInTheDocument();
    const areas = screen.getByRole("list", { name: "Areas" });
    expect(marks(areas)).toEqual(["Reading", "Reading", "Reading", "Reading"]);
    expect(
      within(areas).getByText("The commission basis decides which amounts count."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Likely changes")).toBeNull();
  });

  it("when LOGIQ didn't finish: the areas Not read, and no line summing them", async () => {
    await open("areas_failed");
    const areas = screen.getByRole("list", { name: "Areas" });
    expect(marks(areas)).toEqual(["Not read", "Not read", "Not read", "Not read"]);
    expect(screen.queryByText(/areas? likely change/)).toBeNull();
    expect(screen.getByText(/Counted once LOGIQ has read the code/)).toBeInTheDocument();
  });

  it("Couldn't link: what it tried, what it looked at, and what it means; never a code question", async () => {
    await open("not_linked");
    expect(
      screen.getByRole("heading", { name: "Couldn't link this to the connected code" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Searched")).toBeInTheDocument();
    expect(screen.getByText("listeners")).toBeInTheDocument();
    expect(screen.getByText("Looked at")).toBeInTheDocument();
    expect(screen.getAllByText("Read, no change").length).toBeGreaterThan(0);
    expect(screen.getByText(/Risk is raised one step, to/)).toHaveTextContent("4 · High");
    expect(screen.getByText(/PROTOLAB has nothing to simulate yet/)).toHaveTextContent(
      "what a customer gets, what a report shows",
    );
    expect(screen.queryByRole("heading", { name: "How much of a change" })).toBeNull();
    expect(screen.queryByText(/where in the code/i)).toBeNull();
    const user = userEvent.setup();
    await user.click(
      screen.getByRole("button", { name: /^Show the code for How customer credits/ }),
    );
    expect(
      screen.getByRole("list", { name: "Functions in sales_and_purchase_return.py" }),
    ).toBeVisible();
    expect(
      screen.getByText(/Linked 1 area: How customer credits are recorded/),
    ).toBeInTheDocument();
  });

  it("text only: one finding line, the file cards, and the counts", async () => {
    serveCr({ impact: "text_only" });
    at(IMPACT);
    renderApp(<CrPage />);
    expect(
      await screen.findByText(
        "LOGIQ couldn't link your words to the code, so it searched with them as written.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /Likely lands here · 3 files/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "How much of a change" })).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Areas" })).toBeNull();
    expect(
      screen.getByText(
        /Couldn't link your words to the code, so it searched with them as written$/,
      ),
    ).toBeInTheDocument();
  });
});
