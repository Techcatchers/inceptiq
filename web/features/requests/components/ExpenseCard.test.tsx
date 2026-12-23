// The commission-expense card (ADR 0008 §2), for whoever the API says sees it (`sees_expense`: the
// requester, and Finance, which the financial-reporting rule matched), and S9's flagged variance on
// the harder cases (§3): every figure is the engine's, from the mocked API; the web only formats it.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const SIMULATE = "/requests/?cr=CR-1042&tab=simulate";
const TOMAS = {
  user: "tomas.ferreira",
  role: "editor" as const,
};

describe("the commission-expense card", () => {
  it("shows the requester the card after Approve, and someone who doesn't see it the onlooker card", async () => {
    serveCr({ stage: "decided" });
    at(SIMULATE);
    const first = renderApp(<CrPage />);
    const approve = await screen.findByRole("heading", { name: /Approve/ }, { timeout: 4_000 });
    const expense = await screen.findByRole(
      "table",
      { name: "Commission expense, Forecast today and under the behaviour" },
      { timeout: 4_000 },
    );
    // Approve comes first; the expense card follows it, never instead of it.
    expect(
      approve.compareDocumentPosition(expense) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(screen.queryByText(/The contract goes to sign-off/)).not.toBeInTheDocument();
    first.unmount();
    serveCr({ stage: "decided", user: "lena.brandt" });
    renderApp(<CrPage />, { user: "lena.brandt", role: "editor" });
    expect(await screen.findByText(/sign-off people of each department involved/)).toBeVisible();
    expect(screen.queryByRole("table", { name: /Commission expense/ })).not.toBeInTheDocument();
  });

  it("puts Forecast today against the behaviour, deal by deal, with the engine's totals", async () => {
    serveCr({ stage: "decided", user: TOMAS.user });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />, TOMAS);
    // Four requests in series (the CR, the examples and behaviour, then the expense), and the
    // file's first render: past findBy's default 1 s on a loaded machine, so this waits longer.
    const table = await screen.findByRole(
      "table",
      { name: "Commission expense, Forecast today and under the behaviour" },
      { timeout: 4_000 },
    );
    const row = (deal: string) => within(table).getByText(deal).closest("tr");
    expect(within(row("DL-4471") as HTMLElement).getByText("$18,000")).toBeInTheDocument();
    expect(within(row("DL-4502") as HTMLElement).getByText("$20,000")).toBeInTheDocument();
    expect(within(row("Total") as HTMLElement).getByText("$72,000")).toBeInTheDocument();
    expect(within(row("Total") as HTMLElement).getByText("$64,000")).toBeInTheDocument();
    expect(
      screen.getByText("Across these 3 deals, Forecast is overstated by $8,000."),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Forecast books commission on the amount at close today/),
    ).toBeInTheDocument();

    await user.click(
      within(table).getByRole("link", {
        name: "$18,000: how DL-4471 is computed under the behaviour",
      }),
    );
    const working = document.getElementById("expense-DL-4471-behaviour");
    expect(working).toHaveTextContent("Behaviour: 8% × $225,000 = $18,000");
    await vi.waitFor(() => {
      expect(working).toHaveFocus();
    });
  });

  it("has no total when the engine refuses a deal, and says why", async () => {
    serveCr({ stage: "decided", user: TOMAS.user, expense: "refused" });
    at(SIMULATE);
    renderApp(<CrPage />, TOMAS);
    expect(await screen.findByText("No figure")).toBeInTheDocument();
    expect(
      screen.getByText(/there's no total: the engine couldn't run every one/),
    ).toBeInTheDocument();
    expect(screen.getByText("DL-4520: No policy covers 30 Dec 2026")).toBeInTheDocument();
    // The dash is silent; screen readers hear that there's no total.
    expect(screen.getByRole("row", { name: /^Total/ })).toHaveTextContent("No total");
  });

  it("keeps the design's placeholder while the route answers 404", async () => {
    serveCr({ stage: "decided", user: TOMAS.user, expense: "absent" });
    at(SIMULATE);
    renderApp(<CrPage />, TOMAS);
    expect(await screen.findByText("⟨$⟩")).toBeInTheDocument();
    expect(
      screen.getByText(/once the behaviour and a Forecast reading are both in place/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "The contract goes to sign-off once Sofia Lindqvist approves the behaviour.",
      ),
    ).toBeInTheDocument();
  });

  it("says it didn't load on an error, and retries", async () => {
    const world = serveCr({ stage: "decided", user: TOMAS.user, expense: "fail" });
    at(SIMULATE);
    const user = userEvent.setup();
    renderApp(<CrPage />, TOMAS);
    expect(await screen.findByText("Commission expense didn't load")).toBeInTheDocument();
    world.expense = "served";
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/Forecast is overstated by \$8,000/)).toBeInTheDocument();
  });
});

describe("S9, a credit posted after the payout", () => {
  it("keeps the payout and flags the variance, where today raises no flag", async () => {
    serveCr({ stage: "decided" });
    at(`${SIMULATE}&cases=exception`);
    renderApp(<CrPage />);
    const table = await screen.findByRole(
      "table",
      { name: "exception cases" },
      { timeout: 4_000 }, // the engine's run follows the CR, examples and behaviour
    );
    const row = (await within(table).findByText("A credit posted after the payout")).closest("tr");
    if (!row) throw new Error("no S9 row");
    expect(await within(row).findByText("$4,000 variance flagged")).toBeInTheDocument();
    expect(row).toHaveTextContent("$24,000stays paid · $4,000 variance flagged");
    expect(within(row).getByText("No flag")).toBeInTheDocument();
  });
});
