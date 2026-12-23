// The Contract page's sign-off by department and person (ADR 0014 §4): a department, a mentioned
// person, both in one press, several departments to pick from, a person who left the project, and a
// contract the requester approved alone.
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { serveContract } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { ContractPage } from "./ContractPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const URL = "/requests/contract/?cr=CR-1061";
const as = (user: string) => ({ user, role: "editor" as const });

afterEach(() => {
  vi.useRealTimers();
});

function clock() {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  return userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
}

async function signAndWait(user: ReturnType<typeof clock>, name: string) {
  await user.click(await screen.findByRole("button", { name }));
  act(() => {
    vi.advanceTimersByTime(10_000);
  });
}

describe("signing by department and person", () => {
  it("lets a mentioned person sign personally, with no department", async () => {
    const user = clock();
    const world = serveContract({ tagged: "lena.brandt", user: "lena.brandt" });
    at(URL);
    renderApp(<ContractPage />, as("lena.brandt"));
    const card = (await screen.findByRole("heading", { name: "Sign v1 as yourself" })).closest(
      "[data-variant]",
    );
    expect(card).toHaveTextContent("You sign personally: you were mentioned in this request.");
    expect(screen.getByRole("list", { name: /Signatures/ })).toHaveTextContent(
      "Lena Brandt (mentioned) waiting",
    );
    await signAndWait(user, "Sign v1");
    expect(await screen.findByText("Signed v1 as yourself")).toBeInTheDocument();
    expect(world.signed?.departments).toEqual([]);
  });

  it("counts one press for Finance and for the person mentioned", async () => {
    const user = clock();
    const world = serveContract({ tagged: "tomas.ferreira" });
    at(URL);
    renderApp(<ContractPage />, as("tomas.ferreira"));
    const card = (
      await screen.findByRole("heading", { name: "Sign v1 for Finance and as yourself" })
    ).closest("[data-variant]");
    expect(card).toHaveTextContent("You also sign personally");
    await signAndWait(user, "Sign v1");
    expect(await screen.findByText("Signed v1 for Finance and as yourself")).toBeInTheDocument();
    expect(world.signed?.departments).toEqual(["dep_finance"]);
  });

  it("offers each department to sign for, all ticked, and sends the ones left ticked", async () => {
    const user = clock();
    const world = serveContract({ multi: true });
    at(URL);
    renderApp(<ContractPage />, as("tomas.ferreira"));
    const group = await screen.findByRole("group", { name: "Sign for" });
    expect(group).toHaveAccessibleDescription(
      "You may sign for each of these. One signature counts for the department.",
    );
    const finance = screen.getByRole("checkbox", { name: "Finance" });
    const comp = screen.getByRole("checkbox", { name: "Compensation" });
    expect(finance).toBeChecked();
    expect(comp).toBeChecked();
    expect(
      screen.getByRole("heading", { name: "Sign v1 for Finance and Compensation" }),
    ).toBeInTheDocument();
    await user.click(comp);
    await user.click(finance);
    expect(screen.getByRole("button", { name: "Sign v1" })).toBeDisabled();
    expect(screen.getByText("Tick a department to sign for.")).toBeInTheDocument();
    await user.click(comp);
    expect(screen.getByRole("heading", { name: "Sign v1 for Compensation" })).toBeInTheDocument();
    await signAndWait(user, "Sign v1");
    expect(await screen.findByText("Signed v1 for Compensation")).toBeInTheDocument();
    expect(world.signed?.departments).toEqual(["dep_compensation"]);
  });

  it("sends both departments when both stay ticked, and locks the boxes while held", async () => {
    const user = clock();
    const world = serveContract({ multi: true });
    at(URL);
    renderApp(<ContractPage />, as("tomas.ferreira"));
    await user.click(await screen.findByRole("button", { name: "Sign v1" }));
    expect(screen.getByRole("checkbox", { name: "Finance" })).toBeDisabled();
    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    await waitFor(() => {
      expect(world.signed?.departments).toEqual(["dep_finance", "dep_compensation"]);
    });
  });

  it("says a mentioned person who left the project isn't needed", async () => {
    serveContract({ lapsed: true, user: "kenji.watanabe" });
    at(URL);
    renderApp(<ContractPage />, as("kenji.watanabe"));
    expect(await screen.findByRole("list", { name: /Signatures/ })).toHaveTextContent(
      "Joel Mensah (mentioned) left the project",
    );
    const card = (await screen.findByRole("heading", { name: "Waiting on Finance" })).closest(
      "[data-variant]",
    );
    expect(card).not.toHaveTextContent("Joel");
  });

  it("waits on a mentioned person by name, who signs personally", async () => {
    serveContract({ tagged: "lena.brandt", user: "kenji.watanabe" });
    at(URL);
    renderApp(<ContractPage />, as("kenji.watanabe"));
    const card = (
      await screen.findByRole("heading", { name: "Waiting on Finance and Lena Brandt" })
    ).closest("[data-variant]");
    expect(card).toHaveTextContent("Lena Brandt (mentioned) · signs v1 personally");
  });

  it("says the requester approved alone, at the CR's risk, with each unmatched floor", async () => {
    serveContract({ alone: true, user: "kenji.watanabe" });
    at(URL);
    renderApp(<ContractPage />, as("kenji.watanabe"));
    expect(
      await screen.findByText(
        "Approved by the requester alone at High risk: no department was involved",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Financial reporting matched no department in this project"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: /Signatures/ })).not.toBeInTheDocument();
    expect(screen.getByText(/with no signatures needed\./)).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Approved · conformance runs next" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Sign v1/ })).not.toBeInTheDocument();
  });

  it("marks a department signed by an assignee of one of its questions", async () => {
    serveContract({ state: "signed", multi: true, user: "kenji.watanabe" });
    at(URL);
    renderApp(<ContractPage />, as("kenji.watanabe"));
    const sigs = await screen.findByRole("list", { name: /Signatures/ });
    expect(sigs).toHaveTextContent("Finance signed by Tomás Ferreira 15:20");
    expect(sigs).toHaveTextContent("Compensation signed by Tomás Ferreira (assigned) 15:20");
    expect(sigs).toHaveTextContent("Engineering signed by Kenji Watanabe 15:03");
  });

  it("names who may sign from the API, not the project's sign-off people", async () => {
    // The project's directory has Lena signing off for Compensation; the API says Tomás may sign
    // for it (as its question's assignee), and the card shows the API's.
    serveContract({ multi: true, user: "kenji.watanabe" });
    at(URL);
    renderApp(<ContractPage />, as("kenji.watanabe"));
    const card = (
      await screen.findByRole("heading", { name: "Waiting on Finance and Compensation" })
    ).closest("[data-variant]");
    expect(card).toHaveTextContent("Compensation Tomás Ferreira signs off · signs v1");
    expect(card).not.toHaveTextContent("Lena");
  });

  it("says nobody may sign for a department only when the API lists nobody", async () => {
    serveContract({ nobody: true, user: "kenji.watanabe" });
    at(URL);
    renderApp(<ContractPage />, as("kenji.watanabe"));
    const card = (await screen.findByRole("heading", { name: "Waiting on Finance" })).closest(
      "[data-variant]",
    );
    expect(card).toHaveTextContent(
      "Finance nobody in this project signs off for it yet · signs v1",
    );
  });
});
