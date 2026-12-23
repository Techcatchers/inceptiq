import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Cr } from "@/features/requests/schemas";
import { serveSim } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { simCr, type SimWorld } from "@/test/simulate-api";
import { LONG_FORMULA } from "@/test/simulate-predraft";
import { GenericSimulate } from "./GenericSimulate";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/?cr=CR-1061&tab=simulate";

async function show(url: string, world: SimWorld = serveSim(), role: "admin" | "editor" = "admin") {
  at(url);
  renderApp(<GenericSimulate id="CR-1061" cr={Cr.parse(simCr(world))} approve={() => null} />, {
    user: world.user,
    role,
  });
  await screen.findByRole("heading", { name: /^PROTOLAB ran 3 times/ });
}

/** The open system's block, under its row. */
const block = (id: string) => document.getElementById(`code-${id}`) ?? document.body;

describe("a system's change and sandbox code", () => {
  it("opens &code= on the change, with no tabs: the run's patch, with its hunk and line numbers", async () => {
    await show(`${URL}&code=erp`);
    expect(screen.queryByRole("tablist", { name: /^ERPNext/ })).not.toBeInTheDocument();
    const patch = screen.getByRole("region", { name: /^Code patch for ERPNext/ });
    expect(patch).toHaveTextContent("@@ -412,4 +412,7 @@");
    expect(patch).toHaveTextContent("Added: if is_repeat_customer(args.customer):");
    expect(patch).not.toHaveTextContent("+++ b/");
    expect(screen.getByText("Not applied")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Run, for ERPNext's change" })).toHaveValue("0");
    expect(screen.queryByRole("region", { name: /Generated function/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "View sandbox code" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("shows an editor View sandbox code, opening it in the URL", async () => {
    await show(`${URL}&code=erp`, serveSim({ user: "lena.brandt" }), "editor");
    expect(screen.getByRole("region", { name: /^Code patch for ERPNext/ })).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "View sandbox code" }));
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&code=erp&sandbox=erp`, {
      scroll: false,
    });
  });

  it("says when the picked run wrote no change, with the cited source as it is", async () => {
    await show(`${URL}&code=erp`);
    const user = userEvent.setup();
    await user.selectOptions(screen.getByRole("combobox", { name: /^Run, for ERPNext/ }), "2");
    expect(
      screen.getByText(
        "This run didn't write a change for ERPNext. Below is today's code it read.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Cited source for ERPNext" })).toHaveTextContent(
      "def apply_price_discount_rule",
    );
    const source = screen.getByRole("region", { name: "Cited source lines" });
    expect(within(source).getByText("Today")).toBeInTheDocument();
    expect(
      within(source).getByText("…/pricing_rule/pricing_rule.py @ a41c9e2"),
    ).not.toHaveAttribute("title");
  });

  it("says PROTOLAB set a run's change aside when check 6 refused it", async () => {
    await show(`${URL}&code=erp&run=2`, serveSim({ draftRefused: true }));
    expect(
      screen.getByText(
        "PROTOLAB set aside this run's change: it used a figure or a line it wasn't sent.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/This run didn't write a change/)).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Cited source for ERPNext" })).toBeInTheDocument();
  });

  it("diffs a formula word by word, inline and as lines", async () => {
    await show(`${URL}&code=ana&run=2`);
    const diff = screen.getByRole("region", {
      name: "Formula change for IQ Revenue Plan: REV01.Net Price",
    });
    expect(diff).toHaveTextContent(
      "Gross Price - Volume DiscountAdded: - IF 'Loyalty Eligible?' THEN",
    );
    expect(diff.querySelector("ins")).toHaveTextContent("MIN(Gross Price * 'Loyalty Rate'");
    expect(diff.querySelector("del")).toBeNull();
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: /Lines/ }));
    const lines = screen.getByRole("region", { name: /^Formula change for IQ Revenue Plan/ });
    expect(lines).toHaveTextContent(/^−Before: Gross Price - Volume Discount\+After: Gross Price/);
  });

  it("says a consumer's formula stays as it is", async () => {
    await show(`${URL}&code=ana`, serveSim({ consumer: true }));
    expect(
      screen.getByText("No change to IQ Revenue Plan: it stays as it is."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Cited source for IQ Revenue Plan" }),
    ).toHaveTextContent("Gross Price - Volume Discount");
  });

  it("opens &sandbox=erp for an editor on Cited source, full width, one tab at a time", async () => {
    await show(`${URL}&code=erp&sandbox=erp`, serveSim({ user: "lena.brandt" }), "editor");
    expect(screen.getByRole("button", { name: "Hide sandbox code" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    const tabs = within(screen.getByRole("tablist", { name: /^ERPNext: cited source/ }));
    expect(tabs.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Cited source",
      "Sandbox code",
    ]);
    expect(tabs.getByRole("tab", { name: "Cited source" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    // The change above shows its patch, so this is the only cited source on the page.
    expect(screen.getByRole("region", { name: "Cited source for ERPNext" })).toHaveTextContent(
      "def apply_price_discount_rule",
    );
    expect(screen.queryByRole("region", { name: /Generated function/ })).not.toBeInTheDocument();
  });

  it("moves to Sandbox code with the arrow keys, kept in the URL as &pane=code", async () => {
    await show(`${URL}&code=erp&sandbox=erp`, serveSim({ user: "lena.brandt" }), "editor");
    const user = userEvent.setup();
    screen.getByRole("tab", { name: "Cited source" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Sandbox code" })).toHaveFocus();
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&code=erp&sandbox=erp&pane=code`, {
      scroll: false,
    });
  });

  it("opens &pane=code on Sandbox code, on a run, ignoring an old &fn=today", async () => {
    await show(`${URL}&code=erp&sandbox=erp&pane=code&run=2&fn=today`);
    expect(screen.getByRole("tab", { name: "Sandbox code" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByText(/The functions the sandbox ran to compute the figures/)).toBeVisible();
    expect(
      screen.getByRole("region", { name: /Generated function for ERPNext, today/ }),
    ).toHaveTextContent("# erp today, run 2");
    expect(
      screen.queryByRole("region", { name: "Cited source for ERPNext" }),
    ).not.toBeInTheDocument();
  });

  describe("the default tab follows the picked run's draft", () => {
    const selected = () =>
      screen.getAllByRole("tab").find((t) => t.getAttribute("aria-selected") === "true")
        ?.textContent;

    it("opens on Cited source while the run has a draft", async () => {
      await show(`${URL}&code=erp&sandbox=erp`);
      expect(selected()).toBe("Cited source");
    });

    it("opens on Sandbox code when the run has none, since the change lists the sources", async () => {
      await show(`${URL}&code=erp&sandbox=erp&run=3`);
      expect(screen.getByText(/^This run didn't write a change for ERPNext/)).toBeInTheDocument();
      expect(selected()).toBe("Sandbox code");
      expect(screen.getByRole("region", { name: /Generated function for ERPNext/ })).toBeVisible();
    });

    it("opens a simulation from before drafts on Sandbox code, and &pane=source on Cited source", async () => {
      await show(`${URL}&code=ana&sandbox=ana`, serveSim({ preDraft: true }));
      expect(selected()).toBe("Sandbox code");
      const user = userEvent.setup();
      screen.getByRole("tab", { name: "Sandbox code" }).focus();
      await user.keyboard("{ArrowLeft}");
      expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&code=ana&sandbox=ana&pane=source`, {
        scroll: false,
      });
    });

    it("keeps an explicit &pane=source", async () => {
      await show(`${URL}&code=ana&sandbox=ana&pane=source`, serveSim({ preDraft: true }));
      expect(selected()).toBe("Cited source");
    });
  });

  it("keeps the sandbox code's run with the change's", async () => {
    await show(`${URL}&code=erp&sandbox=erp&pane=code`);
    const user = userEvent.setup();
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Run, for ERPNext's change" }),
      "1",
    );
    expect(screen.getByRole("combobox", { name: "Run, for ERPNext's sandbox code" })).toHaveValue(
      "1",
    );
  });

  it("closes it, dropping the tab from the URL", async () => {
    await show(`${URL}&code=erp&sandbox=erp&pane=code`);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Hide sandbox code" }));
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&code=erp`, { scroll: false });
  });

  it("closing View code drops code, view and pane from the URL", async () => {
    await show(`${URL}&code=erp&sandbox=erp&pane=code`);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /^View code/ }));
    expect(nav.replace).toHaveBeenLastCalledWith(URL, { scroll: false });
  });

  it("opening another system drops view and pane", async () => {
    await show(`${URL}&code=erp&sandbox=erp&pane=code`);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /^View formula/ }));
    expect(nav.replace).toHaveBeenLastCalledWith(`${URL}&code=ana`, { scroll: false });
  });

  describe("a simulation from before drafts (PROTOLAB 0.2.0)", () => {
    const PRE = `${URL}&code=ana`;

    it("says so, offers Re-run in place of the run picker, and tags each source Today", async () => {
      await show(PRE, serveSim({ preDraft: true }));
      const panel = block("ana");
      expect(
        within(panel).getByText(
          "This simulation ran before PROTOLAB drafted changes. Re-run to see the change as a diff. Below are today's formulas it read.",
        ),
      ).toBeInTheDocument();
      expect(within(panel).getByRole("button", { name: "Re-run" })).toBeInTheDocument();
      expect(within(panel).queryByRole("combobox")).not.toBeInTheDocument();
      const sources = within(panel).getAllByRole("region", { name: "Cited source lines" });
      expect(sources).toHaveLength(3);
      for (const s of sources) expect(within(s).getByText("Today")).toBeInTheDocument();
    });

    it("shows the revision relative, with the exact time on hover", async () => {
      await show(PRE, serveSim({ preDraft: true }));
      const label = within(block("ana")).getByText("…/REV01/Net Price as of 3 days ago");
      expect(label).toHaveAttribute(
        "title",
        expect.stringMatching(/^\d{1,2} \w{3} \d{4}, \d\d:\d\d$/),
      );
      expect(screen.getByText(/formulas as of 3 days ago/)).toHaveAttribute("title");
      expect(document.body).not.toHaveTextContent(/\d{4}-\d{2}-\d{2}T/);
    });

    it("wraps a long formula and says an empty one is empty", async () => {
      await show(PRE, serveSim({ preDraft: true }));
      const long = screen.getByText(
        (_, el) => el?.tagName === "SPAN" && el.textContent === LONG_FORMULA,
      );
      expect(long).toHaveClass("whitespace-pre-wrap");
      const empty = screen
        .getAllByRole("region", { name: "Cited source lines" })
        .find((r) => r.textContent.includes("Notes"));
      expect(empty).toHaveTextContent("(empty formula)");
      expect(within(empty ?? document.body).queryByText("1")).not.toBeInTheDocument();
    });

    it("says a new run shows the diff to someone who can't re-run", async () => {
      await show(PRE, serveSim({ preDraft: true, user: "lena.brandt" }), "editor");
      const panel = block("ana");
      expect(
        within(panel).getByText(
          /^This simulation ran before PROTOLAB drafted changes\. A new run shows the change as a diff\./,
        ),
      ).toBeInTheDocument();
      expect(within(panel).queryByRole("button", { name: "Re-run" })).not.toBeInTheDocument();
    });

    it("keeps the no-change state as it was", async () => {
      await show(PRE, serveSim({ preDraft: true, consumer: true }));
      expect(
        screen.getByText("No change to IQ Revenue Plan: it stays as it is."),
      ).toBeInTheDocument();
    });
  });
});
