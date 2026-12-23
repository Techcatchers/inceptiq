"use client";

// HeroUI's Popover (React Aria's DialogTrigger): the bell's feed, and a decision tag's decision. A
// floating layer: the Floating shadow, its ring the edge (no border). Below 55rem it becomes a sheet
// across the viewport, under the top bar (approved app frame). Escape and an outside click close it;
// focus returns to the trigger. With a `title` it's a small anchored card: the title as its heading,
// Close in its corner (focused as it opens), then the content.
import { PopoverContent, PopoverDialog, PopoverRoot } from "@heroui/react";
import { useState, type ReactNode } from "react";
import { Button as AriaButton, Heading } from "react-aria-components";
import { IconButton } from "./button";
import { cn } from "./cn";
import { X } from "./icons";

const ICON_TRIGGER =
  "text-ink-muted data-[hovered=true]:bg-surface-muted relative grid size-9 place-items-center rounded-md";
const FOCUS =
  "data-[focus-visible=true]:outline-accent outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-2";

export function Popover({
  label,
  trigger,
  triggerClass = ICON_TRIGGER,
  title,
  placement = "bottom end",
  children,
}: {
  /** The trigger's accessible name, e.g. "Updates, 3 unread". */
  label: string;
  trigger: ReactNode;
  /** The trigger's look; an icon button by default. */
  triggerClass?: string;
  /** A small card's heading, with Close; it names the dialog. */
  title?: string;
  placement?: "bottom start" | "bottom end";
  /** Or a function of `close`, for links inside that leave the page. */
  children: ReactNode | ((close: () => void) => ReactNode);
}) {
  const [open, setOpen] = useState(false);
  const close = () => {
    setOpen(false);
  };
  const body = typeof children === "function" ? children(close) : children;
  return (
    <PopoverRoot isOpen={open} onOpenChange={setOpen}>
      <AriaButton aria-label={label} className={cn(triggerClass, FOCUS)}>
        {trigger}
      </AriaButton>
      <PopoverContent
        placement={placement}
        offset={4}
        className={cn(
          "bg-card shadow-floating max-tablet:w-[calc(100vw-1rem)] overscroll-contain p-0",
          title ? "w-88 rounded-lg" : "w-100 rounded-md",
        )}
      >
        <PopoverDialog
          aria-label={title ?? label}
          className={cn("outline-none", title && "relative grid gap-1 px-4 py-3")}
        >
          {title && (
            <>
              <Heading slot="title" className="text-body pr-8 font-semibold">
                {title}
              </Heading>
              <span className="absolute top-2 right-2">
                <IconButton label="Close" icon={X} autoFocus onPress={close} />
              </span>
            </>
          )}
          {body}
        </PopoverDialog>
      </PopoverContent>
    </PopoverRoot>
  );
}
