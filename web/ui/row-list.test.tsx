import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RowList, RowListItem } from "./row-list";

describe("RowList", () => {
  it("is a section named by its heading, with meta, a line, a note and one list of rows", () => {
    render(
      <RowList
        title="Recent"
        headingId="h"
        meta={<span>Last updated 16:21</span>}
        line={<p>From your systems.</p>}
        note={{ text: "Preparing." }}
      >
        <RowListItem>One</RowListItem>
        <RowListItem still>Two</RowListItem>
      </RowList>,
    );
    const region = screen.getByRole("region", { name: "Recent" });
    expect(screen.getByRole("heading", { name: "Recent" })).toHaveAttribute("tabindex", "-1");
    expect(region).toHaveTextContent("Last updated 16:21");
    expect(region).toHaveTextContent("From your systems.");
    expect(screen.getByText("Preparing.")).toBeVisible();
    const rows = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    // Same padding on every row, so lists line up; a still row takes no hover.
    expect(rows[0]?.className).toContain("px-card-x");
    expect(rows[0]?.className).toContain("hover:bg-surface");
    expect(rows[1]?.className).toContain("px-card-x");
    expect(rows[1]?.className).not.toContain("hover:bg-surface");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("hides the list with no rows, and the note line with no note; keeps a live region when given one", () => {
    const { container } = render(
      <RowList title="Suggestions" headingId="s" busy status="Suggestions updated.">
        {[]}
      </RowList>,
    );
    expect(screen.getByRole("region", { name: "Suggestions" })).toHaveAttribute(
      "aria-busy",
      "true",
    );
    expect(container.querySelector("ul")).toBeEmptyDOMElement();
    expect(container.querySelector("p[hidden]")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Suggestions updated.");
  });

  it("takes the column label strip: the title hidden, the polite status, the labels hidden", () => {
    render(
      <RowList
        title="My requests"
        headingId="h"
        strip={{ status: "18 requests", columns: <span>ID</span>, grid: "grid-cols-2" }}
        empty={<p>Nothing needs you</p>}
      />,
    );
    expect(screen.getByRole("region", { name: "My requests" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "My requests" })).toHaveClass("sr-only");
    expect(screen.getByRole("status")).toHaveTextContent("18 requests");
    expect(screen.getByText("ID").parentElement).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByText("Nothing needs you")).toBeVisible();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });
});
