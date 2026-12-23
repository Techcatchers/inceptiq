import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CheckboxControl } from "./checkbox-control";

describe("the checkbox control", () => {
  it("is named by its words and described by its count, and toggles", async () => {
    const onChange = vi.fn();
    render(
      <CheckboxControl checked={false} onChange={onChange} count={9}>
        Needs you
      </CheckboxControl>,
    );
    const box = screen.getByRole("checkbox", { name: "Needs you" });
    expect(box).toHaveAccessibleDescription("9");
    await userEvent.click(box);
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("holds the count's place while it loads, describing nothing", () => {
    render(
      <CheckboxControl checked onChange={vi.fn()} count={null}>
        Needs you
      </CheckboxControl>,
    );
    expect(screen.getByRole("checkbox", { name: "Needs you" })).not.toHaveAccessibleDescription();
  });
});
