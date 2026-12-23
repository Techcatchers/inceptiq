import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Breakable, breakParts } from "./breakable";

describe("long names", () => {
  it("break only after a separator", () => {
    expect(breakParts("SellingController.calculate_contribution")).toEqual([
      "SellingController.",
      "calculate_",
      "contribution",
    ]);
    expect(breakParts("erpnext/selling/basis.py")).toEqual([
      "erpnext/",
      "selling/",
      "basis.",
      "py",
    ]);
    expect(breakParts("plain")).toEqual(["plain"]);
  });

  it("stay whole in the DOM, with a <wbr> after each separator", () => {
    const { container } = render(<Breakable text="loyalty_flag.is_on" />);
    expect(container).toHaveTextContent("loyalty_flag.is_on");
    expect(container.querySelectorAll("wbr")).toHaveLength(3);
  });
});
