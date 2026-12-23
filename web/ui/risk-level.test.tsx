// The risk level mark: five bars filled to the level, "N · Label" always shown, the level's colour at
// 500 from 3 up, ink-muted below; "Not assessed" with no risk; never "provisional".
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RiskLevel } from "./risk-level";

const LABELS = ["Very low", "Low", "Medium", "High", "Very high"];

describe("RiskLevel", () => {
  it.each([1, 2, 3, 4, 5])(
    "level %i: bars filled to it, the number and label, its title",
    (level) => {
      const label = LABELS[level - 1] ?? "";
      const { container } = render(<RiskLevel risk={{ level, label }} id="r" />);
      const mark = container.firstElementChild as HTMLElement;
      expect(mark).toHaveAttribute("id", "r");
      expect(mark).toHaveTextContent(`Risk ${String(level)} · ${label}`);
      expect(mark).toHaveAttribute("title", `Risk ${String(level)} of 5 · ${label}`);
      const bars = Array.from(mark.querySelectorAll("[aria-hidden] > span"));
      expect(bars).toHaveLength(5);
      expect(bars.filter((b) => !b.className.includes("bg-hairline"))).toHaveLength(level);
      if (level >= 3) expect(mark.className).toContain("font-medium");
      else expect(mark.className).toContain("text-ink-muted");
      expect(mark).not.toHaveTextContent("provisional");
    },
  );

  it("reads Not assessed with no risk, with no bars and no title", () => {
    const { container } = render(<RiskLevel risk={null} />);
    expect(screen.getByText("Not assessed")).toBeVisible();
    expect(container).toHaveTextContent("Risk Not assessed");
    expect(container.querySelector("[aria-hidden]")).toBeNull();
    expect(container.firstElementChild).not.toHaveAttribute("title");
  });
});
