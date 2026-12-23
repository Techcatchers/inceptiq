// Planning on Impact (ADR 0016 §7, as amended 25 Nov): a card per model in the code cards' style,
// against the CR-1067 shape (test/cr1067-planning.ts): planning only, code with a model beside it,
// code only and an old exploration (unchanged), and a long list behind Show more.
import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { impactOut, type ImpactView } from "@/test/cr1042-impact";
import type { S } from "@/test/fixtures";
import { server, serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const SOP = "Demand and Supply Planning v3.4.1 June 2020 (2)";
const IC = "Sales Rewards Planning v1.3.2 Feb 2021";
const PRICES = "Updating product price and cost setup";

const open = async (view: ImpactView, edit?: (o: S["ImpactOut"]) => S["ImpactOut"]) => {
  serveCr({ impact: view });
  if (edit)
    server.use(http.get("/api/crs/*/impact", () => HttpResponse.json(edit(impactOut(view)))));
  at("/requests/?cr=CR-1042&tab=impact");
  renderApp(<CrPage />);
  return screen.findByRole("heading", { name: /explored|Exploring|reading|stale/, level: 2 });
};

const cards = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);

describe("Impact's planning cards", () => {
  it("planning only: a card per model, the unplaced area, and no code-only box", async () => {
    await open("planning");
    expect(cards()).toEqual([SOP, IC, "Linked, with no line item chosen", "Models explored"]);
    expect(screen.queryByText("No code system is connected")).toBeNull();
    expect(screen.queryByText(/code connections only/)).toBeNull();
    expect(screen.queryByRole("heading", { name: "Data models" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "What changes behind the scenes" })).toBeNull();

    const sop = screen.getByRole("list", { name: `Areas in ${SOP}` });
    const rows = within(sop)
      .getAllByRole("heading", { level: 3 })
      .map((h) => h.textContent);
    expect(rows).toEqual([PRICES, "Outside the areas"]);
    // The area's line comes from the note that set its state, as written.
    expect(document.querySelector('[data-area="model-0-area-0"] > div > p')).toHaveTextContent(
      /^Prices are set from cost and margin/,
    );

    // The ledger: the server's counts, and the unmeasured factors as not measured, never 0.
    const [ledger] = screen.getAllByText("Not measured");
    expect(ledger?.parentElement).toHaveTextContent(
      "Owners, tests, churn, fix history and coordination: a planning model has no measure for these yet. They're unmeasured, not failed.",
    );
    expect(
      screen.getByText(
        "5 line items in 2 modules, read by 14 line items outside them, 482 downstream in all.",
      ),
    ).toBeInTheDocument();
    // The area whose model wasn't chosen says so, Not read.
    const unplaced = screen.getByRole("list", { name: "Areas with no line item chosen" });
    expect(
      within(unplaced).getByText("Managing exchange rates and conversion effects"),
    ).toBeInTheDocument();
    expect(within(unplaced).getByText("Not read")).toBeInTheDocument();
    // The exploration card names each model, from its plugin's manifest.
    const steps = screen.getByRole("list", { name: "Exploration, step by step" });
    expect(within(steps).getByText(IC)).toBeInTheDocument();
    expect(within(steps).getByText("Read 17 line items in 2 models")).toBeInTheDocument();
  });

  it("Show the line items opens Module › Line item rows with the formula as code, then What it touches", async () => {
    await open("planning");
    const user = userEvent.setup();
    const toggle = screen.getByRole("button", {
      name: `Show the line items for ${PRICES} · 3 line items in Product Rates`,
    });
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const items = screen.getByRole("list", { name: `Line items for ${PRICES}`, hidden: false });
    const lowestDeal = within(items).getByText("Lowest Deal").closest("li");
    expect(lowestDeal).toHaveTextContent(/^Product Rates › , Lowest Deal/);
    expect(within(lowestDeal as HTMLElement).getByText("Unclear")).toBeInTheDocument();
    expect(lowestDeal?.querySelector("code")).toHaveTextContent(
      "Deal Lines.Net Amount[MIN: Deal Lines.Product]",
    );
    expect(lowestDeal).toHaveTextContent("NUMBER · Reads 1 line item · read by 2 line items");
    // No formula and no note: Not read, never Likely.
    const price = within(items).getByText("Price").closest("li");
    expect(within(price as HTMLElement).getByText("Not read")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /What it touches · 14/ }));
    const touches = await screen.findByRole("list", { name: `What ${PRICES} touches` });
    expect(within(touches).getAllByRole("listitem")).toHaveLength(10);
    expect(within(touches).getAllByText("Reader")).toHaveLength(10);
    await user.click(
      within(touches.parentElement as HTMLElement).getByRole("button", { name: "Show 4 more" }),
    );
    expect(within(touches).getAllByRole("listitem")).toHaveLength(14);
  });

  it("a long area shows its first 5 line items, then Show 2 more", async () => {
    await open("planning");
    const user = userEvent.setup();
    const [sopToggle] = screen.getAllByRole("button", {
      name: /^Show the line items for Updating product/,
    });
    if (sopToggle) await user.click(sopToggle);
    const id = sopToggle?.getAttribute("aria-controls") ?? "";
    const items = within(document.getElementById(id) as HTMLElement);
    expect(items.getAllByRole("listitem")).toHaveLength(5);
    await user.click(items.getByRole("button", { name: "Show 2 more" }));
    expect(items.getAllByRole("listitem")).toHaveLength(7);
    expect(items.getByRole("status")).toHaveTextContent("Showing 7 of 7");
  });

  it("while LOGIQ reads: Reading on every row, no counts yet", async () => {
    await open("planning_reading");
    expect(
      screen.getAllByText(/in this model and is reading the line items behind them\./),
    ).toHaveLength(2);
    const sop = screen.getByRole("list", { name: `Areas in ${SOP}` });
    const marks = [...sop.querySelectorAll(":scope > li > div > [data-state-mark]")];
    expect(marks.map((m) => m.textContent)).toEqual(["Reading"]);
    expect(screen.getAllByText(/counted once LOGIQ has read the line items/)).toHaveLength(2);
  });

  it("code with a model: the code cards as before, the model's card after them", async () => {
    await open("code_planning");
    expect(cards()).toEqual([
      "What changes behind the scenes",
      IC,
      "How much of a change",
      "Also matched your words",
      "Code and models explored",
      "Data models",
    ]);
    // The area named in both kinds shows in both cards.
    const code = screen.getByRole("list", { name: "Areas" });
    expect(within(code).getAllByRole("heading", { level: 3 })).toHaveLength(4);
    const model = screen.getByRole("list", { name: `Areas in ${IC}` });
    expect(within(model).getByText("Which invoice amounts a rep is paid on")).toBeInTheDocument();
    expect(screen.queryByText(/code connections only/)).toBeNull();
  });

  it("code only, and an old exploration with no planning, keep today's cards", async () => {
    await open("areas");
    expect(cards()).toEqual([
      "What changes behind the scenes",
      "How much of a change",
      "Also matched your words",
      "Code explored",
      "Data models",
      "Not readable yet",
    ]);
    expect(screen.queryByText("Planning model", { exact: false })).toBeNull();
  });

  it("an exploration from before planning (no Linker, no models) keeps its file cards", async () => {
    await open("done");
    expect(screen.getByRole("heading", { name: /Likely lands here/ })).toBeInTheDocument();
    expect(cards().at(-1)).toBe("Not readable yet");
    expect(screen.queryByText("Planning model", { exact: false })).toBeNull();
  });

  it("one area, a state per card: each model's own, and code's in the code card", async () => {
    await open("planning");
    const mark = (list: string) =>
      [
        ...screen
          .getByRole("list", { name: list })
          .querySelectorAll(":scope > li > div > [data-state-mark]"),
      ].map((m) => m.textContent);
    // The same area: Likely in one model, Unclear in the other.
    expect(mark(`Areas in ${SOP}`)).toEqual(["Likely changes"]);
    expect(mark(`Areas in ${IC}`)).toEqual(["Unclear", "Not read"]);
    expect(screen.getByText("1 area is unclear.")).toBeInTheDocument();
  });

  it("a planning-only run before its link: the models' words, never code's", async () => {
    await open("planning_reading", (o) => ({
      ...o,
      reading: "not_run",
      link: null,
      areas: [],
      planning: [],
    }));
    expect(cards()).toEqual(["What changes behind the scenes", "Exploring the models"]);
    expect(screen.getByText("LOGIQ is linking your words to the models")).toBeInTheDocument();
    expect(screen.queryByText(/the code|functions|code connections only/)).toBeNull();
  });

  it("a stale or removed model offers Explore again", async () => {
    await open("planning", (o) => ({
      ...o,
      planning: o.planning.map((m, i) =>
        i === 0 ? m : { ...m, state: "removed", items: [], touches: [], size: null },
      ),
    }));
    expect(cards()).toContain("Explored, now stale");
    expect(screen.getByRole("button", { name: /Explore again/ })).toBeInTheDocument();
    expect(
      screen.getByText(/^Sales Rewards Planning v1.3.2 Feb 2021 has changed/),
    ).toBeInTheDocument();
  });

  it("a planning area with no model chosen still shows on a code request", async () => {
    await open("areas", (o) => ({
      ...o,
      areas: [
        ...o.areas,
        {
          ...(o.areas[0] as S["AreaOut"]),
          n: 9,
          label: "Budget credit notes",
          state: "not_read",
          files: [],
          functions: [],
          kinds: ["planning"],
          line_items: [],
        },
      ],
    }));
    const unplaced = screen.getByRole("list", { name: "Areas with no line item chosen" });
    expect(within(unplaced).getByText("Budget credit notes")).toBeInTheDocument();
    expect(
      screen.getByText(/the model wasn.t among those chosen, or no longer holds them/),
    ).toBeInTheDocument();
  });
});
