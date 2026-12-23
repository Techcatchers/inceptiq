// The not-linked card's words in its edge states (the review, 20 Nov): no "one step" at the top
// level, and a viewer who can't edit is told who can.
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { impactOut } from "@/test/cr1042-impact";
import { renderApp } from "@/test/render";
import { Impact } from "../impact-schemas";
import { NotLinkedCard } from "./NotLinkedCard";

const impact = Impact.parse(impactOut("not_linked"));
const card = (level: number, editor: string | null) =>
  renderApp(
    <NotLinkedCard
      impact={impact}
      risk={{ level, label: "x", phase: "provisional" }}
      crId="CR-1042"
      editor={editor}
    />,
  );

describe("NotLinkedCard", () => {
  it("raises one step below the top", () => {
    card(4, null);
    expect(screen.getByText(/Risk is raised one step, to/)).toBeInTheDocument();
  });

  it("says the risk stays at Very High, where nothing rises", () => {
    card(5, null);
    expect(screen.getByText(/Risk stays at/)).toBeInTheDocument();
    expect(screen.queryByText(/one step/)).toBeNull();
  });

  it("names who can edit when the caller can't", () => {
    card(4, "Sofia");
    expect(screen.getByText(/PROTOLAB has nothing to simulate yet/)).toHaveTextContent(
      "Sofia can edit the request and say what people should see change",
    );
  });
});
