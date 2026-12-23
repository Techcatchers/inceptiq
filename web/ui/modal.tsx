"use client";

// HeroUI's Modal (React Aria's Dialog in a ModalOverlay) in INCEPTIQ's house style:
// the card tone, radius lg, the Floating shadow (its ring the edge, no border), over
// a scrim of ink at 32%. min(36rem, 100% - 2rem) wide; below 40rem a full-screen sheet. `size="sm"` is a confirm (the
// cr-stage-cta design's Archive and Unarchive): 30rem, a floating card on phones too. The header (a headline title
// and a ghost close) and the footer stay put while the body scrolls. React Aria contains focus, names
// the dialog by its title, closes on Esc and returns focus to what opened it.
// <Modal isOpen onOpenChange><ModalHeader title="New project" /><ModalBody>…</ModalBody><ModalFooter>…</ModalFooter></Modal>
import {
  ModalBackdrop,
  ModalBody as HeroModalBody,
  ModalContainer,
  ModalDialog,
  ModalFooter as HeroModalFooter,
  ModalHeader as HeroModalHeader,
  ModalHeading,
} from "@heroui/react";
import { useEffect, useRef, type ReactNode } from "react";
import { Button as AriaButton } from "react-aria-components";
import { cn } from "./cn";
import { X } from "./icons";

export function Modal({
  isOpen,
  onOpenChange,
  children,
  size = "md",
}: {
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  children: ReactNode;
  size?: "md" | "sm";
}) {
  const sheet = size === "md";
  return (
    <ModalBackdrop
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      className={cn("bg-ink/32", sheet && "max-sm:items-stretch")}
    >
      <ModalContainer
        placement="center"
        className={cn(
          "flex-none p-0 sm:p-0",
          sheet
            ? "w-[min(36rem,100%_-_2rem)] max-sm:h-full max-sm:w-full sm:w-[min(36rem,100%_-_2rem)]"
            : "w-[min(30rem,100%_-_2rem)] sm:w-[min(30rem,100%_-_2rem)]",
        )}
      >
        <ModalDialog
          className={cn(
            "bg-card shadow-floating text-ink flex max-h-[min(48rem,100dvh_-_4rem)] w-full max-w-none flex-col overflow-hidden rounded-lg p-0 outline-none",
            sheet && "max-sm:h-full max-sm:max-h-none max-sm:rounded-none",
          )}
        >
          {children}
        </ModalDialog>
      </ModalContainer>
    </ModalBackdrop>
  );
}

/** The title, and a ghost close labelled "Close" (hidden while a confirm stands in the footer).
 * `focusTitle`: the dialog opens on its title (an Edit, with nothing to type first). */
export function ModalHeader({
  title,
  hideClose,
  focusTitle,
}: {
  title: ReactNode;
  hideClose?: boolean;
  focusTitle?: boolean;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (focusTitle) heading.current?.focus();
  }, [focusTitle]);
  return (
    <HeroModalHeader className="border-hairline flex shrink-0 flex-row items-center gap-3 border-b px-5 py-4">
      <ModalHeading
        ref={heading}
        tabIndex={focusTitle ? -1 : undefined}
        className="text-headline min-w-0 font-semibold outline-none"
      >
        {title}
      </ModalHeading>
      {!hideClose && (
        <AriaButton
          slot="close"
          aria-label="Close"
          className={cn(
            "text-ink-muted data-[hovered=true]:bg-surface-muted data-[hovered=true]:text-ink ml-auto grid size-8 shrink-0 place-items-center rounded-md",
            "data-[focus-visible=true]:outline-accent outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-2",
          )}
        >
          <X aria-hidden="true" className="size-4" />
        </AriaButton>
      )}
    </HeroModalHeader>
  );
}

/** `label` names the body as a region you can scroll by keyboard (a tab stop with a ring): for a
 * body that may hold long text and nothing focusable (a call's output), so it's never a scrolling
 * region keyboard users can't reach (WCAG 2.1.1). Bodies with fields need none. */
export function ModalBody({
  children,
  className,
  label,
}: {
  children: ReactNode;
  className?: string;
  label?: string;
}) {
  return (
    <HeroModalBody
      {...(label && { role: "region", "aria-label": label, tabIndex: 0 })}
      className={cn(
        "m-0 grid min-h-0 flex-1 gap-5 overflow-y-auto px-5 py-5",
        label &&
          "focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:-outline-offset-2",
        className,
      )}
    >
      {children}
    </HeroModalBody>
  );
}

export function ModalFooter({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <HeroModalFooter
      className={cn(
        "border-hairline m-0 flex shrink-0 flex-wrap items-center justify-end gap-x-3 gap-y-2 border-t px-5 py-4",
        className,
      )}
    >
      {children}
    </HeroModalFooter>
  );
}
