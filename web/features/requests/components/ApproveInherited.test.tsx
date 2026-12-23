import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { approveReply, approveWorld, type ApproveWorld } from "@/test/approve-api";
import { serveSim, server } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import type { SimWorld } from "@/test/simulate-api";
import { STALE_TEXT } from "@/test/simulate-inherited";
import { isStaleRefusal } from "../approve-generic";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const SLOW = { timeout: 4000 };

/** CR-1061 on the CR page's Simulate tab, with its approve card (ADR 0015 §3, §4). */
function show(sim: Partial<SimWorld>, over: Partial<ApproveWorld> = {}, user = "sofia.lindqvist") {
  const world = serveSim({ ...sim, user });
  const a = approveWorld(over);
  server.use(
    http.all("/api/*", async ({ request }) => {
      const body: unknown =
        request.method === "GET" ? null : await request.json().catch(() => null);
      const reply = approveReply(world, a, {
        method: request.method,
        path: new URL(request.url).pathname,
        query: new URL(request.url).search,
        body,
      });
      return reply ? HttpResponse.json(reply.body as object, { status: reply.status }) : undefined;
    }),
  );
  at("/requests/?cr=CR-1061&tab=simulate");
  renderApp(<CrPage />, { user, role: user === "sofia.lindqvist" ? "admin" : "editor" });
  return { world, a };
}

const approveCard = async (name: RegExp) =>
  (await screen.findByRole("heading", { name }, SLOW)).closest<HTMLElement>("[data-variant]") ??
  document.body;

describe("the approve card and a signed contract", () => {
  it("lists the changes CR-1042 signed, the not explained first", async () => {
    show({ inherited: "mixed" });
    const card = await approveCard(/^Approve the behaviour$/);
    const note = within(card)
      .getByText("2 scenarios CR-1042 signed change.")
      .closest("div") as HTMLElement;
    expect(note).toHaveTextContent(
      "Approving accepts both, and Finance and Sales Operations, who signed CR-1042, sign this contract too.",
    );
    const items = within(note)
      .getAllByRole("listitem")
      .map((li) => li.textContent);
    expect(items).toEqual([
      "I-04 changes and nothing in this request explains it. Check it before you approve.",
      "I-03 changes because of D2 and loyalty_cap_cents.",
      "S9 is left out: the new record has no credit_posted_on. It's named on the contract.",
      "S10 is left out. It shares no output with this change. It's named on the contract.",
    ]);
    expect(within(card).getByRole("button", { name: "Approve the behaviour" })).toBeEnabled();
  });

  it("waits for Run again while a contract closed since the snapshot, saying why", async () => {
    show({ stale: true });
    const card = await approveCard(/^Approve the behaviour$/);
    expect(
      within(card).getByText("CR-1058 was approved since you simulated.").closest("p"),
    ).toHaveTextContent(
      "CR-1058 was approved since you simulated. Run again, at the top, to include its cases. Approve waits until then.",
    );
    const approve = within(card).getByRole("button", { name: "Approve the behaviour" });
    expect(approve).toBeDisabled();
    expect(approve).toHaveAccessibleDescription("Approve waits for Run again");
  });

  it("tells someone else who runs it again", async () => {
    show({ stale: true }, {}, "lena.brandt");
    const card = await approveCard(/approves the behaviour$/);
    expect(card).toHaveTextContent(
      "CR-1058 was approved since this request was simulated. Sofia Lindqvist runs PROTOLAB again to include its cases, and Approve waits until then.",
    );
  });

  it("shows Approve's 409 inline when a contract closed between the read and the press", async () => {
    const { a } = show({}, { staleRace: true });
    const card = await approveCard(/^Approve the behaviour$/);
    await userEvent.click(within(card).getByRole("button", { name: "Approve the behaviour" }));
    const alert = await within(card).findByRole("alert");
    // Approve turns disabled once the CR is read again, so focus moves to why.
    await waitFor(() => {
      expect(alert).toHaveFocus();
    });
    expect(alert).toHaveTextContent(
      "CR-1058 was approved since you simulated; Run again to include its cases.",
    );
    expect(a.approvals).toHaveLength(1);
    // The CR read again says so, and Approve waits.
    await waitFor(() => {
      expect(within(card).getByRole("button", { name: "Approve the behaviour" })).toBeDisabled();
    });
    expect(within(card).queryByText("Not approved")).toBeNull();
  });

  it("knows the stale refusal by its problem type alone", () => {
    const typed = new ApiError(409, "Something else entirely", "stale_snapshot");
    expect(isStaleRefusal(typed)).toBe(true);
    expect(isStaleRefusal(new ApiError(409, STALE_TEXT))).toBe(false); // the type, never the words
    expect(isStaleRefusal(new ApiError(409, "The behaviour changed: review it again"))).toBe(false);
    expect(isStaleRefusal(new ApiError(503, STALE_TEXT))).toBe(false);
  });
});
