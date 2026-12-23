// Change this's refusal under Home's composer (ADR 0015 §5):
// the server's words, an alert, with "Open CR-1061" when it points at a
// request. The text and mentions stay in the box; nothing was sent.
import { CircleX } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { crHref } from "../helpers";
import type { FollowRefusal } from "../useChangePrefill";

export function FollowRefused({ id, refusal }: { id: string; refusal: FollowRefusal }) {
  return (
    <p id={id} role="alert" className="text-meta text-ink flex items-start gap-1.5">
      <CircleX aria-hidden="true" className="text-danger mt-0.5 size-3.5 shrink-0" />
      <span className="max-w-[62ch]">
        {refusal.text}
        {refusal.open && (
          <>
            {" "}
            <TextLink href={crHref(refusal.open)}>Open {refusal.open}</TextLink>
          </>
        )}
      </span>
    </p>
  );
}
