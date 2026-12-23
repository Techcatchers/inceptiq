import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRef, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Button } from "./button";
import { ConfirmInPlace } from "./confirm-in-place";

function Harness({ onConfirm }: { onConfirm: () => void }) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return open ? (
    <ConfirmInPlace
      message={<strong>Re-run PROTOLAB?</strong>}
      confirmLabel="Run again"
      cancelLabel="Keep these"
      onConfirm={onConfirm}
      onCancel={() => {
        setOpen(false);
      }}
      returnFocusTo={trigger}
    />
  ) : (
    <Button
      ref={trigger}
      variant="secondary"
      onPress={() => {
        setOpen(true);
      }}
    >
      Re-run
    </Button>
  );
}

describe("a confirm in place", () => {
  it("moves focus to the confirm, and Esc or Cancel returns it to the trigger", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    render(<Harness onConfirm={onConfirm} />);
    await user.click(screen.getByRole("button", { name: "Re-run" }));
    expect(screen.getByRole("group", { name: "Re-run PROTOLAB?" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run again" })).toHaveFocus();
    await user.keyboard("{Escape}");
    await vi.waitFor(() => {
      expect(screen.getByRole("button", { name: "Re-run" })).toHaveFocus();
    });
    await user.click(screen.getByRole("button", { name: "Re-run" }));
    await user.click(screen.getByRole("button", { name: "Keep these" }));
    await vi.waitFor(() => {
      expect(screen.getByRole("button", { name: "Re-run" })).toHaveFocus();
    });
    await user.click(screen.getByRole("button", { name: "Re-run" }));
    await user.click(screen.getByRole("button", { name: "Run again" }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });
});
