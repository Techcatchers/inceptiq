"use client";

// The reply box at the end of Conversation: a reply on the request (post_cr_message). The requirement
// owner's reply, while the request needs clarification or awaits answers, reopens it and LOGIQ reads it
// again (ADR 0008 §1); a reply sent while it reads joins that read. Enter sends; a failed send keeps
// the text. The owner may mention up to 3 departments or people, picked from a list (ADR 0010 §2, ADR
// 0014 §5): a department is asked the questions waiting on the owner that need it, and a person is
// asked and signs the request themselves. Typing "@" opens the list (a pick drops that "@"); the text
// itself is never parsed.
import { useRef, useState } from "react";
import { Button } from "@/ui/button";
import { ArrowUp } from "@/ui/icons";
import { TextArea } from "@/ui/text-area";
import { enterSends } from "../enter-sends";
import { usePostMessage } from "../hooks";
import { useMentions } from "../useMentions";
import { DepartmentChips } from "./DepartmentChips";
import { MentionBar } from "./MentionBar";
import { ReplyNotes } from "./ReplyNotes";

type Props = {
  crId: string;
  /** LOGIQ is reading the request again after the owner's reply. */
  rereading: boolean;
  /** The signed-in person is the requirement owner: their replies are what LOGIQ reads. */
  owner: boolean;
};

function sendReply({
  ready,
  pending,
  send,
}: {
  ready: boolean;
  pending: boolean;
  send: () => void;
}) {
  return (
    <Button
      variant="ghost"
      aria-label="Send reply"
      isDisabled={!ready}
      isPending={pending}
      onPress={send}
      className="w-9 shrink-0 px-0"
    >
      <ArrowUp aria-hidden="true" />
    </Button>
  );
}

export function ReplyBox({ crId, rereading, owner }: Props) {
  const [text, setText] = useState("");
  const field = useRef<HTMLTextAreaElement>(null);
  const mentions = useMentions(field, { crId, onText: setText });
  const post = usePostMessage(crId);
  const ready = text.trim().length > 0 && !post.isPending;
  const mentioned = owner && mentions.chips.length > 0;
  const type = (next: string) => {
    if (owner) mentions.typed(text, next); // the requester's "@" opens the mention list
    setText(next);
  };
  const send = () => {
    if (!ready) return;
    const body = { text: text.trim(), mentions: owner ? mentions.body() : [] };
    post.mutate(body, {
      onSuccess: () => {
        setText("");
        mentions.clear();
      },
    });
  };
  const sendButton = sendReply({ ready, pending: post.isPending, send });
  return (
    <div className="grid gap-2">
      <div className="bg-card shadow-lifted focus-within:shadow-lifted-strong focus-within:outline-accent grid gap-2 rounded-lg px-5 py-3 focus-within:outline-2 focus-within:outline-offset-2">
        {mentioned && (
          <div className="flex flex-wrap items-center gap-2">
            <DepartmentChips chips={mentions.chips} onRemove={mentions.remove} />
          </div>
        )}
        <div className="flex items-end gap-3">
          <div className="min-w-0 flex-1">
            <TextArea
              label="Reply"
              hideLabel
              bare
              rows={1}
              ref={field}
              value={text}
              onChange={type}
              onKeyDown={enterSends(send)}
              placeholder="Reply…"
            />
          </div>
          {!owner && sendButton}
        </div>
        {owner && <MentionBar mentions={mentions}>{sendButton}</MentionBar>}
      </div>
      <ReplyNotes
        owner={owner}
        rereading={rereading}
        error={post.isError ? post.error : null}
        mentioned={mentioned}
      />
      <p role="status" className="sr-only">
        {mentions.said}
      </p>
    </div>
  );
}
