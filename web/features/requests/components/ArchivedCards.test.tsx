// For you's cards on an archived request, and LOGIQ's failed card by who is looking (the
// cr-stage-cta design): nothing asks, routes or restarts while it's archived.
import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { renderApp } from "@/test/render";
import { ForYouCard } from "./ForYouCard";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const SOFIA = { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" };
type Card = Parameters<typeof ForYouCard>[0]["card"];
const NO_SIGN_OFF: Card = {
  kind: "no_sign_off",
  department: { id: "dep_finance", name: "Finance" },
  question_labels: ["D1"],
  unsigned: false,
};
const FAILED: Card = {
  kind: "run_failed",
  error_kind: "provider_timeout",
  at: "2026-11-13T09:07:00Z",
};

function show(card: Card, { archived = false, user = "sofia.lindqvist" } = {}) {
  serveCr({ user });
  renderApp(
    <ForYouCard
      card={card}
      crId="CR-1042"
      focus
      owner={SOFIA}
      onSay={vi.fn()}
      archived={archived}
    />,
    { user, role: "admin" },
  );
}

describe("For you while archived, and who restarts LOGIQ", () => {
  it("offers Ask again on a department with no sign-off", () => {
    show(NO_SIGN_OFF);
    expect(screen.getByRole("button", { name: "Ask again" })).toBeInTheDocument();
  });

  it("hides Ask again while archived", () => {
    show(NO_SIGN_OFF, { archived: true });
    expect(screen.queryByRole("button", { name: "Ask again" })).toBeNull();
  });

  it("points the requester at the stage's Try again", async () => {
    show(FAILED);
    expect(
      await screen.findByText("Try again or Edit request, at the top, starts it again."),
    ).toBeInTheDocument();
  });

  it("tells anyone else, an admin included, that the requester restarts it", async () => {
    show(FAILED, { user: "kenji.watanabe" });
    expect(await screen.findByText("Sofia Lindqvist can start it again.")).toBeInTheDocument();
  });

  it("says nothing about restarting while archived", async () => {
    show(FAILED, { archived: true });
    expect(await screen.findByText("LOGIQ didn't finish")).toBeInTheDocument();
    expect(screen.queryByText(/can start it again|starts it again/)).toBeNull();
  });
});
