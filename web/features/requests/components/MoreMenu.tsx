"use client";

// More, beside the stage's button (DESIGN.md, The CR stage): a ghost "More" with a chevron, for the
// requester while `can_archive`, opening an anchored menu with Archive request. Esc or a click outside
// closes it, and focus returns to More. Never the primary. Under 40rem it's full width.
import { ChevronDown } from "@/ui/icons";
import { Menu } from "@/ui/menu";

export function MoreMenu({ crId, onArchive }: { crId: string; onArchive: () => void }) {
  return (
    <Menu
      label={`More for ${crId}`}
      align="end"
      trigger={
        <>
          More
          <ChevronDown aria-hidden="true" className="size-3.5" />
        </>
      }
      triggerClassName="text-ink-muted data-[hovered=true]:text-ink h-9 justify-center rounded-md px-2 font-medium max-sm:h-11 max-sm:w-full"
      sections={[
        {
          label: "Request",
          items: [
            {
              id: "archive",
              label: "Archive request",
              textValue: "Archive request",
              onAction: onArchive,
            },
          ],
        },
      ]}
    />
  );
}
