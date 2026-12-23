// TextArea's other users (the Composer, the profile forms) keep the plain look: no mono, no
// translate opt-out, no empty alert region, the hint under the box.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TextArea } from "./text-area";

const noop = () => undefined;

describe("TextArea", () => {
  it("renders the plain field as before: not resizable, not mono, translatable, hint after the box", () => {
    render(<TextArea label="Notes" value="" onChange={noop} hint="A hint" />);
    const box = screen.getByRole("textbox", { name: "Notes" });
    expect(box).not.toHaveAttribute("translate");
    expect(box).not.toHaveAttribute("spellcheck", "false");
    expect(box.className).toContain("resize-none");
    expect(box.className).not.toContain("font-mono");
    expect(box).not.toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(box.compareDocumentPosition(screen.getByText("A hint"))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
  });

  it("announces an error as an alert and marks the field invalid", () => {
    render(<TextArea label="Notes" value="x" onChange={noop} error="Too long" />);
    expect(screen.getByRole("alert")).toHaveTextContent("Too long");
    expect(screen.getByRole("textbox", { name: "Notes" })).toBeInvalid();
  });

  it("grows from 8.5rem when resizable", () => {
    render(<TextArea label="Notes" value="" onChange={noop} resizable />);
    expect(screen.getByRole("textbox").className).toContain("min-h-34");
  });

  it("mono never translates, skips spellcheck and may be resized", () => {
    render(<TextArea label="JQL" value="" onChange={noop} mono />);
    const box = screen.getByRole("textbox", { name: "JQL" });
    expect(box).toHaveAttribute("translate", "no");
    expect(box).toHaveAttribute("spellcheck", "false");
    expect(box.className).toContain("font-mono");
  });
});
