// Under the reply box: for the owner, what a mention does (and that typing @ opens the list); while LOGIQ
// reads the owner's reply, that more can be added; a failed send, saying what is kept.
import { messageOf } from "@/lib/api/client";

export function ReplyNotes({
  owner,
  rereading,
  error,
  mentioned,
}: {
  owner: boolean;
  rereading: boolean;
  /** The failed send's error, or null. */
  error: Error | null;
  /** The failed reply carried mentions: they are kept too. */
  mentioned: boolean;
}) {
  return (
    <>
      {owner && (
        <p className="text-meta text-ink-muted">
          A department you mention is asked the questions waiting on you that need it; a person you
          mention is asked them and signs the request. Typing @ opens the list.
        </p>
      )}
      {rereading && owner && !error && (
        <p className="text-meta text-ink-muted">
          LOGIQ is reading your reply. Anything you add now is read before it finishes.
        </p>
      )}
      {error && (
        <p role="alert" className="text-meta text-danger">
          Not sent: {messageOf(error)} {mentioned ? "Your text and mentions are" : "Your text is"}{" "}
          kept.
        </p>
      )}
    </>
  );
}
