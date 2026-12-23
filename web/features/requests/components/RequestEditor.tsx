"use client";

// Edit request, in place of the request panel (ADR 0008 §6), no dialog: a labelled text area with the
// request, what saving does, Save and run and Cancel edit. While it saves the field is read-only; a
// failed save keeps the text and says why under the field. Cmd/Ctrl+Enter saves too. The text is the
// run control's draft, so when editing stops being allowed (an answer starts a re-read) the editor
// stays with it: read-only, Save disabled, and one line saying why, announced once.
import { useEffect, useRef, type KeyboardEvent, type SyntheticEvent } from "react";
import { Button } from "@/ui/button";
import { TextArea } from "@/ui/text-area";
import { draftError } from "../run";
import type { RunControl } from "../useRunControl";

export function RequestEditor({ ctl }: { ctl: RunControl }) {
  const text = ctl.draft;
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    field.current?.focus();
  }, []);
  const invalid = draftError(text);
  const save = () => {
    if (!invalid && !ctl.saving && !ctl.locked) ctl.save(text.trim());
  };
  const onSubmit = (event: SyntheticEvent) => {
    event.preventDefault();
    save();
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
      event.preventDefault();
      save();
    }
  };
  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-3">
      <TextArea
        ref={field}
        label="Request"
        name="request"
        value={text}
        onChange={ctl.setDraft}
        onKeyDown={onKeyDown}
        rows={6}
        resizable
        readOnly={ctl.saving || ctl.locked !== null}
        hint="Saving reads it again from the start; open questions are closed, and answers given stand. The title becomes its first sentence, and the earlier text stays in Conversation."
        error={invalid ?? ctl.saveError}
      />
      {/* Always mounted, so the reason is announced once when it appears. */}
      <p role="status" className="text-meta text-ink empty:hidden">
        {ctl.locked}
      </p>
      <div className="flex flex-wrap gap-2 max-sm:*:flex-1">
        <Button
          type="submit"
          variant="primary"
          isDisabled={Boolean(invalid) || ctl.locked !== null}
          isPending={ctl.saving}
        >
          {ctl.saving ? "Saving…" : "Save and run"}
        </Button>
        <Button variant="secondary" isDisabled={ctl.saving} onPress={ctl.cancelEdit}>
          Cancel edit
        </Button>
      </div>
    </form>
  );
}
