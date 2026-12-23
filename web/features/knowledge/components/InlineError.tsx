// A refusal said where it happened (Retire's dialog, Supersede's choice, Purge): CircleX and the words
// in danger, announced (role="alert"). Nothing when there's no message.
import { CircleX } from "@/ui/icons";

export function InlineError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="text-danger inline-flex items-start gap-1.5">
      <CircleX aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      {message}
    </p>
  );
}
