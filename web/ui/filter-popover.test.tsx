import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FilterPopover } from "./filter-popover";

const OPTIONS = [
  { id: "all", label: "All kinds" },
  { id: "file", label: "Files", count: "3,996" },
  { id: "symbol", label: "Functions and symbols", count: "29,104" },
];

describe("the filter popover", () => {
  it("names its choice, opens on the checked option, chooses and closes back to the button", async () => {
    const onChange = vi.fn();
    render(<FilterPopover label="Kind" options={OPTIONS} value="file" onChange={onChange} />);
    const button = screen.getByRole("button", { name: /Kind: Files/ });
    await userEvent.click(button);
    expect(await screen.findByRole("option", { name: /Files/ })).toHaveFocus();
    expect(screen.getByRole("option", { name: /Files/ })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowDown}{Enter}");
    expect(onChange).toHaveBeenCalledWith("symbol");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(button).toHaveFocus();
    });
  });

  it("closes when the checked option is picked again, changing nothing", async () => {
    const onChange = vi.fn();
    render(<FilterPopover label="Kind" options={OPTIONS} value="file" onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: /Kind: Files/ }));
    await userEvent.click(await screen.findByRole("option", { name: /Files/ }));
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Kind: Files/ }));
    await screen.findByRole("option", { name: /Files/ });
    await userEvent.keyboard("{Enter}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("closes on Esc, choosing nothing", async () => {
    const onChange = vi.fn();
    render(<FilterPopover label="Source" options={OPTIONS} value="all" onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: /Source: All kinds/ }));
    await screen.findByRole("listbox");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("is the chip off its first option when removable, and its remove returns focus to it", async () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <FilterPopover label="Kind" options={OPTIONS} value="all" onChange={onChange} removable />,
    );
    expect(screen.queryByRole("button", { name: "Remove the Kind filter" })).toBeNull();
    rerender(
      <FilterPopover label="Kind" options={OPTIONS} value="file" onChange={onChange} removable />,
    );
    const button = screen.getByRole("button", { name: "Kind: Files" });
    expect(button).toHaveClass("bg-accent-tint");
    await userEvent.click(screen.getByRole("button", { name: "Remove the Kind filter" }));
    expect(onChange).toHaveBeenCalledWith("all");
    expect(button).toHaveFocus();
  });

  it("groups options, describes one, and skips a disabled one", async () => {
    const onChange = vi.fn();
    render(
      <FilterPopover
        label="Waiting on"
        value=""
        onChange={onChange}
        options={[
          { id: "", label: "Anyone" },
          {
            id: "agent",
            label: "An agent working",
            description: "LOGIQ or PROTOLAB is running",
            count: "0",
            disabled: true,
          },
          { id: "d1", label: "finance", count: "6", group: "Departments" },
        ]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: /Waiting on: Anyone/ }));
    const agent = await screen.findByRole("option", { name: /An agent working/ });
    expect(agent).toHaveAccessibleDescription("LOGIQ or PROTOLAB is running");
    expect(agent).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("group", { name: "Departments" })).toContainElement(
      screen.getByRole("option", { name: /finance/ }),
    );
    await userEvent.keyboard("{ArrowDown}{Enter}");
    expect(onChange).toHaveBeenCalledWith("d1");
  });
});
