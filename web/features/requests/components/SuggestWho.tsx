"use client";

// "Not mine? Suggest who should answer" (PRD 03 §1.7): a note to the requirement owner, recorded as an
// event. Nothing is rerouted; the person stays asked until the owner acts.
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { StatusLabel } from "@/ui/status-label";
import { TextArea } from "@/ui/text-area";
import { useSuggestReroute } from "../hooks";

export function SuggestWho({ questionId }: { questionId: string }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const suggest = useSuggestReroute(questionId);
  if (suggest.isSuccess) {
    return (
      <p role="status" className="text-meta text-ink-muted">
        <StatusLabel tone="ok">Sent to the requirement owner.</StatusLabel> Nothing was rerouted.
      </p>
    );
  }
  if (!open) {
    return (
      <Button
        variant="ghost"
        className="text-accent px-0 underline"
        onPress={() => {
          setOpen(true);
        }}
      >
        Not mine? Suggest who should answer
      </Button>
    );
  }
  return (
    <div className="grid w-full gap-2">
      <TextArea label="Who should answer, and why?" value={text} onChange={setText} rows={2} />
      {suggest.isError && (
        <p role="alert" className="text-meta text-danger">
          Not sent: {messageOf(suggest.error)}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          isDisabled={!text.trim()}
          isPending={suggest.isPending}
          onPress={() => {
            suggest.mutate(text.trim());
          }}
        >
          Send suggestion
        </Button>
        <Button
          variant="ghost"
          onPress={() => {
            setOpen(false);
          }}
        >
          Cancel
        </Button>
      </div>
    </div>
  );
}
