"use client";

// A figure shown rounded, with its exact value for pointer users on hover (HeroUI's Tooltip, React
// Aria's) and for screen readers as text (", exactly …"), read once: the tooltip itself is
// aria-hidden. Relative times show the exact time the same way, in a `title` (DESIGN.md, the Relative
// Time Rule); this one is a styled tooltip because a figure's exact value can run to 30 digits.
// Never a tab stop (a page of figures reached 178): keyboard users get exact values where figures
// are compared, Show runs' table, the Evidence card and a close call's options (DESIGN.md, the
// Rounded Figure Rule). With no `exact` (nothing was rounded) it's the text alone. lib/numbers'
// formatFigure gives both. Note: the one tooltip in ui/; a general Tooltip is extracted from
// here when a second kind needs one.
import { TooltipContent, TooltipRoot } from "@heroui/react";
import { Focusable } from "react-aria-components";

export function ExactValue({ text, exact }: { text: string; exact?: string }) {
  if (!exact) return text;
  return (
    <TooltipRoot>
      {/* Out of the tab order (React Aria would make it 0); hover still opens the tooltip.
          Note: React Aria warns in development that this trigger has no widget role; a figure
          isn't a widget, so it has none. */}
      <Focusable excludeFromTabOrder>
        <span className="outline-none">
          {text}
          <span className="sr-only">, exactly {exact}</span>
        </span>
      </Focusable>
      <TooltipContent
        placement="top"
        className="bg-card text-ink text-meta shadow-floating rounded-md px-2 py-1 font-normal [overflow-wrap:anywhere] tabular-nums"
      >
        {/* The digits are hidden from screen readers (the text above has them), so the trigger's
            description, which React Aria points here while it's open, is only this name. */}
        <span aria-hidden="true">{exact}</span>
        <span className="sr-only">Exact value</span>
      </TooltipContent>
    </TooltipRoot>
  );
}
