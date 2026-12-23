import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PatchDiff } from "./patch-diff";

describe("the patch diff", () => {
  it("shows a patch outside check 6's grammar as didn't parse, never its lines", () => {
    render(<PatchDiff label="Code patch for ERPNext" patch={"@@ pay 250 extra\n+bonus = 0.15"} />);
    expect(screen.getByText("This change didn't parse, so it isn't shown.")).toBeInTheDocument();
    expect(screen.queryByText(/bonus/)).not.toBeInTheDocument();
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
  });

  it("renders a hunk's lines with signs read out, and no text after the header's @@", () => {
    render(<PatchDiff label="Code patch for ERPNext" patch={"@@ -1 +1 @@ pay 250\n-a\n+b"} />);
    const region = screen.getByRole("region", { name: "Code patch for ERPNext" });
    expect(region).toHaveTextContent("@@ -1 +1 @@");
    expect(region).not.toHaveTextContent("250");
    expect(region).toHaveTextContent("Removed: a");
    expect(region).toHaveTextContent("Added: b");
  });
});
