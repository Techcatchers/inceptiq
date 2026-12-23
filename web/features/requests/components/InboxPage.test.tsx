import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Bell } from "@/features/app-frame/components/Bell";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { InboxPage } from "./InboxPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const LENA = { user: "lena.brandt", role: "editor" as const };

describe("the inbox and the answer view", () => {
  it("lists the questions routed to you", async () => {
    serveCr({ user: LENA.user });
    at("/inbox/");
    renderApp(<InboxPage />, LENA);
    expect(await screen.findByRole("link", { name: /^Answer D4/ })).toHaveAttribute(
      "href",
      "/inbox/?q=Q-1042-05",
    );
  });

  it("says nothing waits once every question is answered", async () => {
    serveCr({ user: LENA.user, stage: "decided" });
    at("/inbox/");
    renderApp(<InboxPage />, LENA);
    expect(await screen.findByText("Nothing waiting for you")).toBeInTheDocument();
  });

  it("answers one question, then says it's saved and pinned to its card version", async () => {
    serveCr({ user: LENA.user });
    at("/inbox/?q=Q-1042-05");
    const user = userEvent.setup();
    renderApp(<InboxPage />, LENA);
    expect(await screen.findByText(/From Sofia Lindqvist's request, 09:02/)).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /An accelerator/ }));
    await user.click(screen.getByRole("button", { name: "Send answer" }));
    expect(await screen.findByRole("heading", { name: "Answer saved" })).toHaveFocus();
    expect(screen.getByText("10:34:12 · pinned to card v3")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open CR-1042" })).toHaveAttribute(
      "href",
      "/requests/?cr=CR-1042&tab=foryou",
    );
  });

  it("says so when the question isn't waiting on you", async () => {
    serveCr({});
    at("/inbox/?q=Q-1042-05");
    renderApp(<InboxPage />);
    expect(await screen.findByText(/This question isn't waiting on you/)).toBeInTheDocument();
  });

  it("suggests who should answer instead, rerouting nothing", async () => {
    serveCr({ user: LENA.user });
    at("/inbox/?q=Q-1042-05");
    const user = userEvent.setup();
    renderApp(<InboxPage />, LENA);
    await user.click(
      await screen.findByRole("button", { name: "Not mine? Suggest who should answer" }),
    );
    await user.type(screen.getByRole("textbox", { name: "Who should answer, and why?" }), "Tomás");
    await user.click(screen.getByRole("button", { name: "Send suggestion" }));
    expect(await screen.findByText(/Nothing was rerouted/)).toBeInTheDocument();
  });

  it("puts the count on the bell and lists the question in its feed", async () => {
    serveCr({ user: LENA.user });
    const user = userEvent.setup();
    renderApp(<Bell />, LENA);
    await user.click(
      await screen.findByRole("button", { name: "Updates in Commission FY27, 1 waiting" }),
    );
    expect(screen.getByRole("link", { name: /A question for Compensation/ })).toHaveAttribute(
      "href",
      "/inbox/?q=Q-1042-05",
    );
  });
});
