// A tab whose data didn't load: what failed, that the rest of the CR still works, and a retry.
import { messageOf } from "@/lib/api/client";
import { ErrorAlert } from "@/ui/error-alert";

export function TabError({
  what,
  error,
  onRetry,
}: {
  what: string;
  error: unknown;
  onRetry: () => void;
}) {
  return (
    <ErrorAlert title={`${what} didn't load`} message={messageOf(error)} onRetry={onRetry}>
      The other tabs still work.
    </ErrorAlert>
  );
}
