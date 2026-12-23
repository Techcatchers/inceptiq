// The composer's failed send (approved screen 4, "Didn't send"): what happened and when, that the text
// (and any mentions) is kept and nothing was sent, and a retry.
import { messageOf } from "@/lib/api/client";
import { formatTime } from "@/lib/dates";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { RefreshCw } from "@/ui/icons";

export function SendFailed({
  error,
  at,
  onRetry,
  disabled,
  mentioned = false,
}: {
  error: unknown;
  at: string;
  onRetry: () => void;
  disabled: boolean;
  /** The request carried mentions: they are kept too. */
  mentioned?: boolean;
}) {
  return (
    <Banner
      tone="danger"
      title="The request wasn't created"
      actions={
        <Button variant="secondary" onPress={onRetry} isDisabled={disabled}>
          <RefreshCw aria-hidden="true" />
          Try again
        </Button>
      }
    >
      <p>
        {messageOf(error)} ({formatTime(at)}).{" "}
        {mentioned ? "Your text and mentions are" : "Your text is"} kept below; nothing was sent to
        anyone.
      </p>
    </Banner>
  );
}
