// Run checks' act 6 (ADR 0012 §6, step 5) against the mocked API, which answers as the real one: 202
// with `conformance.rederiving`, polled through get_contract every 3 s until it's empty.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveContract } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { REDERIVE_MS } from "../hooks";
import { ContractPage } from "./ContractPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/contract/?cr=CR-1061&tab=conformance";
const KENJI = { user: "kenji.watanabe", role: "editor" as const };
const OLA = { user: "ola.nwosu", role: "viewer" as const };

afterEach(() => {
  vi.useRealTimers();
});

function clock() {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  return userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
}

/** Run checks' live region: the one holding its lines. */
const status = () =>
  screen.getByText(/PROTOLAB re-derives|Checked at/).closest("[role=status]") as HTMLElement;

describe("Run checks re-derives a system at its newer commit", () => {
  it("polls while ERPNext is read, then the matrix turns green in place and focus stays", async () => {
    const user = clock();
    serveContract({ state: "signed", user: KENJI.user, reads: 1 });
    at(URL);
    renderApp(<ContractPage />, KENJI);
    const run = await screen.findByRole("button", { name: "Run checks" });
    await user.click(run);
    expect(
      await screen.findByText("Reading ERPNext at b72e0d1…", { exact: false }),
    ).toBeInTheDocument();
    expect(status()).toHaveTextContent("PROTOLAB re-derives today's logic (2 runs).");
    await vi.advanceTimersByTimeAsync(3_000);
    expect(status()).toHaveTextContent("Reading ERPNext");
    await vi.advanceTimersByTimeAsync(3_000);
    expect(
      await screen.findByText("Checked at 15:40 · ERPNext re-derived at b72e0d1"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "S1 · Repeat customer, mid-size order, ERPNext: Pass" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/change target · code @ b72e0d1/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run checks" })).toHaveFocus();
  });

  it("says calmly when the read takes over 5 minutes, and Try again waits again", async () => {
    const user = clock();
    serveContract({ state: "signed", user: KENJI.user, reads: Infinity });
    at(URL);
    renderApp(<ContractPage />, KENJI);
    await user.click(await screen.findByRole("button", { name: "Run checks" }));
    await screen.findByText("Reading ERPNext at b72e0d1…", { exact: false });
    await vi.advanceTimersByTimeAsync(REDERIVE_MS);
    expect(await screen.findByText(/Still reading after 5 minutes/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByText("Reading ERPNext at b72e0d1…", { exact: false }),
    ).toBeInTheDocument();
  });

  it("says why a cell didn't run when the logic at the new commit was refused", async () => {
    const user = clock();
    serveContract({ state: "signed", user: KENJI.user, reads: 0, lands: "refused" });
    at(`${URL}&cell=S1.erp`);
    renderApp(<ContractPage />, KENJI);
    await user.click(await screen.findByRole("button", { name: "Run checks" }));
    await vi.advanceTimersByTimeAsync(3_000);
    expect(
      await screen.findByText(
        "Not checked · the logic read at the new commit didn't pass its checks",
      ),
    ).toBeInTheDocument();
  });

  it("says what the contract cites is gone at the new commit", async () => {
    const user = clock();
    serveContract({ state: "signed", user: KENJI.user, reads: 0, lands: "refs_gone" });
    at(`${URL}&cell=S1.erp`);
    renderApp(<ContractPage />, KENJI);
    await user.click(await screen.findByRole("button", { name: "Run checks" }));
    await vi.advanceTimersByTimeAsync(3_000);
    expect(
      await screen.findByText("Not checked · what the contract cites isn't at b72e0d1 any more"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "S1 · Repeat customer, mid-size order, ERPNext: Not checked · what it cites is gone",
      }),
    ).toBeInTheDocument();
  });

  it("lists how a proposed line item found in the plan differs", async () => {
    const user = clock();
    serveContract({ state: "signed", user: KENJI.user, reads: 0, lands: "differs" });
    at(`${URL}&cell=S1.ana`);
    renderApp(<ContractPage />, KENJI);
    await user.click(await screen.findByRole("button", { name: "Run checks" }));
    await vi.advanceTimersByTimeAsync(3_000);
    const found = await screen.findByText("Found in IQ Revenue Plan, but not as proposed:");
    expect(found.parentElement && within(found.parentElement).getByRole("list")).toHaveTextContent(
      "Loyalty Eligible?: format boolean, found text",
    );
    expect(screen.getByText("Fail · breaks D3")).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "S1 · Repeat customer, mid-size order, IQ Revenue Plan: Fail · D3",
      }),
    ).toBeInTheDocument();
  });

  it("says a found object isn't as proposed when it breaks no decision", async () => {
    const user = clock();
    serveContract({ state: "signed", user: KENJI.user, reads: 0, lands: "differs_bare" });
    at(`${URL}&cell=S1.ana`);
    renderApp(<ContractPage />, KENJI);
    await user.click(await screen.findByRole("button", { name: "Run checks" }));
    await vi.advanceTimersByTimeAsync(3_000);
    expect(
      await screen.findByText("Fail · the structure found isn't as proposed"),
    ).toBeInTheDocument();
  });

  it("says ERPNext wasn't re-read, with no 'Checked at', when the job stored nothing", async () => {
    const user = clock();
    serveContract({ state: "signed", user: KENJI.user, reads: 0, lands: "nothing" });
    at(URL);
    renderApp(<ContractPage />, KENJI);
    await user.click(await screen.findByRole("button", { name: "Run checks" }));
    await vi.advanceTimersByTimeAsync(3_000);
    expect(
      await screen.findByText("ERPNext wasn't re-read: run checks again to retry"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Checked at/)).not.toBeInTheDocument();
  });

  it("shows a viewer the read in progress, with no control", async () => {
    serveContract({ state: "signed", user: OLA.user, pending: Infinity });
    at(URL);
    renderApp(<ContractPage />, OLA);
    expect(
      await screen.findByText("Reading ERPNext at b72e0d1…", { exact: false }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run checks" })).not.toBeInTheDocument();
  });
});
