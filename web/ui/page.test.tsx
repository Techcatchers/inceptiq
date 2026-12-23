import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PageHeader } from "./page";

describe("PageHeader", () => {
  it("with a project, says which, and links to Home's picker", () => {
    render(<PageHeader title="Requests" project={{ name: "Comp plan FY27" }} />);
    const line = screen.getByText("Comp plan FY27").closest("p");
    expect(line).toHaveTextContent("Project: Comp plan FY27·Change on Home");
    expect(screen.getByRole("link", { name: "Change on Home" })).toHaveAttribute(
      "href",
      "/?choose=project",
    );
  });

  it("without one, has no project line", () => {
    render(<PageHeader title="Business profile" />);
    expect(screen.queryByRole("link", { name: "Change on Home" })).not.toBeInTheDocument();
  });
});
