// For you's department and people cards (ADR 0014 §3–§5), and the CR page's approved-alone line,
// rendered on their own over the mocked API.
import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { serveCr } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { ApprovedAlone } from "./ApprovedAlone";
import { CrPage } from "./CrPage";
import { ForYouCard } from "./ForYouCard";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

const FINANCE = { id: "dep_finance", name: "Finance" };
const SOFIA = { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" };
const card = (c: Parameters<typeof ForYouCard>[0]["card"], role: "admin" | "editor" = "admin") =>
  renderApp(<ForYouCard card={c} crId="CR-1042" focus owner={SOFIA} onSay={vi.fn()} />, {
    role,
  });

describe("For you's department cards", () => {
  it("says a department has no one who signs off, linking admins to the business profile", () => {
    card({
      kind: "no_sign_off",
      department: FINANCE,
      question_labels: ["D1", "D3"],
      unsigned: true,
    });
    expect(screen.getByText("Finance has no one who signs off")).toBeInTheDocument();
    expect(
      screen.getByText(
        /^D1 and D3 wait on Finance, so nobody was asked\..*nobody can sign for it\./,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add someone who signs off" })).toHaveAttribute(
      "href",
      "/settings/profile/",
    );
    expect(screen.getByRole("button", { name: "Ask again" })).toBeInTheDocument();
  });

  it("asks an editor to ask an admin, with no link and, with no questions, no Ask again", () => {
    card(
      { kind: "no_sign_off", department: FINANCE, question_labels: [], unsigned: true },
      "editor",
    );
    expect(screen.getByText(/Ask an admin to add someone who signs off for Finance/)).toBeVisible();
    expect(
      screen.queryByRole("link", { name: "Add someone who signs off" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ask again" })).not.toBeInTheDocument();
  });

  it("tells a member who a department's questions wait on, and who has them once assigned", () => {
    const priya = { id: "per_priya", display_name: "Priya Shah" };
    card({ kind: "department", department: FINANCE, question_labels: ["D1"], assignee: priya });
    expect(screen.getByText("Finance is asked D1")).toBeInTheDocument();
    expect(screen.getByText("Waiting for Priya Shah, who answers it for Finance.")).toBeVisible();
  });

  it("tells a person they were mentioned, and that they sign the request themselves", () => {
    card({
      kind: "mentioned",
      by: SOFIA,
      department: null,
      person: { id: "per_lena.brandt", display_name: "Lena Brandt" },
      text: "Lena, can you check the accelerator?",
      at: "2026-11-16T10:05:00Z",
    });
    expect(screen.getByText("Sofia mentioned you on CR-1042")).toBeInTheDocument();
    expect(screen.getByText(/A person mentioned signs CR-1042 themselves/)).toBeVisible();
  });
});

describe("approved by the requester alone", () => {
  it("says so at its risk level, with each floor that matched no department", () => {
    renderApp(
      <ApprovedAlone
        alone={{
          level: "High",
          unmatched_floors: [
            { floor: "financial_reporting", area: "risk.financial_reporting", verdict: "none" },
            { floor: "employee_pay", area: "risk.employee_pay", verdict: "ambiguous" },
          ],
        }}
      />,
    );
    expect(
      screen.getByText("Approved by the requester alone at High risk: no department was involved"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Financial reporting matched no department in this project"),
    ).toBeVisible();
    expect(
      screen.getByText("Employee pay matched more than one department in this project"),
    ).toBeVisible();
  });

  it("shows on the CR page only when the API says so", async () => {
    serveCr({});
    at("/requests/?cr=CR-1042");
    const first = renderApp(<CrPage />);
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByText(/Approved by the requester alone/)).not.toBeInTheDocument();
    first.unmount();
    serveCr({ approvedAlone: { level: "Medium", unmatched_floors: [] } });
    renderApp(<CrPage />);
    expect(
      await screen.findByText(
        "Approved by the requester alone at Medium risk: no department was involved",
      ),
    ).toBeInTheDocument();
  });
});
