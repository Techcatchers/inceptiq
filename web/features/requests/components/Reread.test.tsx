// The owner's reply reopens the request and LOGIQ reads it again (ADR 0008 §1): Conversation shows
// the move to Reopened, the running card above the reply box, and the owner's pending note; anyone
// else's reply is only stored.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { CrPage } from "./CrPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const CONVERSATION = "/requests/?cr=CR-1042&tab=conversation";

describe("a reply from the requirement owner", () => {
  it("reopens the request, and LOGIQ reads it again until it's done", async () => {
    const world = serveCr({ stage: "awaiting" });
    at(CONVERSATION);
    const user = userEvent.setup();
    renderApp(<CrPage />);
    await user.type(
      await screen.findByRole("textbox", { name: "Reply" }),
      "Credits count only when tagged.{Enter}",
    );
    expect(
      await screen.findByRole("heading", { name: "LOGIQ is reading the request again" }),
    ).toBeInTheDocument();
    expect(screen.getByText("The owner replied")).toBeInTheDocument();
    expect(screen.getAllByText("Reopened").length).toBeGreaterThan(0);
    expect(
      screen.getByText(
        "LOGIQ is reading your reply. Anything you add now is read before it finishes.",
      ),
    ).toBeInTheDocument();
    expect(world.replies).toEqual(["Credits count only when tagged."]);
    expect(
      await screen.findByText(/Nothing new to ask; still waiting on D4/, {}, { timeout: 8000 }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "LOGIQ is reading the request again" }),
    ).toBeNull();
  }, 12_000);

  it("stores anyone else's reply, with nothing re-run", async () => {
    const world = serveCr({ stage: "awaiting", user: "lena.brandt" });
    at(CONVERSATION);
    const user = userEvent.setup();
    renderApp(<CrPage />, {
      user: "lena.brandt",
      role: "editor",
    });
    await user.type(await screen.findByRole("textbox", { name: "Reply" }), "Noted.{Enter}");
    expect(await screen.findByText("Noted.")).toBeInTheDocument();
    expect(world.rereading).toBeUndefined();
    expect(
      screen.queryByRole("heading", { name: "LOGIQ is reading the request again" }),
    ).toBeNull();
  });
});
