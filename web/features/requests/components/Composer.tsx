"use client";

// Home's composer (DESIGN.md composer): one large box, Enter to send, Shift+Enter for a new line,
// "/" to focus from anywhere on the page. Attach opens the project's waiting tickets, and a chosen
// one fills the box with its own words, keeps them editable, marks the request as that ticket's
// (ComposerAside, TicketChip) and goes with the send; removing the mark sends the text alone. A
// failed send keeps the text, says nothing was sent, and offers a retry with the same
// Idempotency-Key (one per text typed), so a retry never makes two requests. Filled from a Home
// suggestion or example, the box takes focus with the caret at the end (ADR 0009 §7). Its label
// names the project; it takes focus on arrival after a project is chosen in Home's ask. Mentions
// are the reply box's (useMentions, MentionBar, the chips): up to 3 departments and people, picked
// from the list, which typing "@" opens too. They go with the request (ADR 0010 §4, ADR 0014), and
// a project change clears them. `blocked` (no system connected to the project)
// disables the box, Mention and Send, and says why in the hint's place. Opened by Change this (ADR
// 0015), it starts with the parent's chips and a link chip first, says what Send does under the box,
// and shows a lineage refusal there, in the server's words.
import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { Button } from "@/ui/button";
import { ArrowUp } from "@/ui/icons";
import { TextArea } from "@/ui/text-area";
import { enterSends } from "../enter-sends";
import { newKey } from "../helpers";
import { NO_ATTACH, type Attach } from "../tickets";
import type { Follow } from "../useChangePrefill";
import { useMentions, type Routes } from "../useMentions";
import { ComposerAside } from "./ComposerAside";
import { ComposerHint } from "./ComposerHint";
import { ComposerChips } from "./ComposerChips";
import { FollowNotes, followDescribedBy } from "./FollowNotes";
import { MentionBar } from "./MentionBar";
import { PrefilledLine } from "./PrefilledLine";
import { SendFailed } from "./SendFailed";

/** "/" focuses the box from anywhere on the page, unless the person is already typing somewhere. */
function useSlashFocus(box: RefObject<HTMLTextAreaElement | null>) {
  useEffect(() => {
    const onSlash = (event: globalThis.KeyboardEvent) => {
      const typing = event.target instanceof HTMLElement && event.target.closest("input, textarea");
      if (event.key === "/" && !typing) {
        event.preventDefault();
        box.current?.focus();
      }
    };
    window.addEventListener("keydown", onSlash);
    return () => {
      window.removeEventListener("keydown", onSlash);
    };
  }, [box]);
}

/** On arrival when asked (`onMount`); then each time a row fills the box (`picks` counts them):
 * focus it with the caret at the end, and bring it into view (smoothly, unless reduced motion is
 * asked for). */
function useFocusWhenFilled(
  box: RefObject<HTMLTextAreaElement | null>,
  picks: number,
  onMount: boolean,
) {
  useEffect(() => {
    if (onMount) box.current?.focus();
  }, [box, onMount]);
  useEffect(() => {
    const el = box.current;
    if (!picks || !el) return;
    el.focus({ preventScroll: true });
    el.setSelectionRange(el.value.length, el.value.length);
    el.scrollTo({ top: el.scrollHeight }); // the caret's line, when the text is longer than the box
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: "center", behavior: still ? "instant" : "smooth" });
  }, [box, picks]);
}

/** People belong to a project: choosing another on Home clears the mentions (the text stays).
 * Adjusted while rendering, so no send carries the last project's people. */
function useClearOnProject(projectId: string, clear: () => void) {
  const [forProject, setForProject] = useState(projectId);
  if (forProject !== projectId) {
    setForProject(projectId);
    clear();
  }
}

/** One Idempotency-Key per text, however it arrived (typed, or filled from a row); a retry of the
 * same text keeps it. Adjusted while rendering, so a send never carries an earlier text's key. */
function useKeyPerText(text: string): string {
  const [keyed, setKeyed] = useState(() => ({ text, key: newKey() }));
  if (keyed.text !== text) setKeyed({ text, key: newKey() });
  return keyed.key;
}

interface Props {
  /** The project: its name labels the box; its people are the ones to mention. */
  project: { id: string; name: string };
  focusOnMount?: boolean;
  text: string;
  onText: (text: string) => void;
  /** Send the text with this key and the mentions; the same key is passed again on a retry. */
  onSend: (key: string, routes: Routes) => void;
  pending: boolean;
  error: { error: unknown; at: string } | null;
  /** The suggestion that filled the box, until it's cleared. */
  fromSuggestion?: string | null;
  /** How many times a row has filled the box. */
  picks?: number;
  /** Why nothing can be sent yet; null or absent: the composer works. */
  blocked?: ReactNode;
  /** Change this (ADR 0015): the signed request this one changes, its chips, and a refusal. */
  follow?: Follow;
  /** Attach a ticket: the one attached, and what to do when one is chosen or its mark removed. */
  attach?: Attach;
}

const HINT_ID = "composer-hint";
const NO_FOLLOW: Follow = { link: null, onUnlink: () => undefined, chips: [], refusal: null };

export function Composer({
  project,
  focusOnMount = false,
  text,
  onText,
  onSend,
  pending,
  error,
  fromSuggestion,
  picks = 0,
  blocked = null,
  follow = NO_FOLLOW,
  attach = NO_ATTACH,
}: Props) {
  const box = useRef<HTMLTextAreaElement>(null);
  const key = useKeyPerText(text);
  const mentions = useMentions(box, { onText, initial: follow.chips });
  useClearOnProject(project.id, mentions.clear);
  useSlashFocus(box);
  useFocusWhenFilled(box, picks, focusOnMount);
  const off = blocked !== null;
  const ready = text.trim().length > 0 && !pending && !off;
  const mentioned = mentions.chips.length > 0;
  const send = () => {
    if (ready) onSend(key, mentions.routes());
  };
  return (
    <div className="grid gap-4">
      {error && <SendFailed {...error} onRetry={send} disabled={!ready} mentioned={mentioned} />}
      <div className="grid gap-2">
        <div className="bg-card shadow-lifted focus-within:shadow-lifted-strong focus-within:outline-accent grid gap-3 rounded-lg px-5 pt-4 pb-3 focus-within:outline-2 focus-within:outline-offset-2">
          <ComposerChips mentions={mentions} follow={follow} attach={attach} box={box} />
          <TextArea
            ref={box}
            label={`Describe a change in ${project.name}`}
            hideLabel
            bare
            rows={2}
            grow
            name="request"
            // Focusable, so the reason under the box is read; nothing can be typed (DESIGN.md).
            readOnly={off}
            ariaDisabled={off ? true : undefined}
            describedBy={off ? HINT_ID : followDescribedBy(follow)}
            value={text}
            onChange={(next) => {
              mentions.typed(text, next);
              onText(next);
            }}
            onKeyDown={enterSends(send)}
            placeholder="Describe a change…"
          />
          <MentionBar
            mentions={mentions}
            placement="bottom start"
            aside={<ComposerAside pid={project.id} attach={attach} off={off} />}
            disabled={off}
          >
            <Button
              variant="primary"
              aria-label="Send"
              isDisabled={!ready}
              isPending={pending}
              onPress={send}
              className="w-9 px-0"
            >
              <ArrowUp aria-hidden="true" />
            </Button>
          </MentionBar>
        </div>
        <FollowNotes follow={follow} />
        <ComposerHint id={HINT_ID} blocked={blocked} />
      </div>
      <p role="status" className="sr-only">
        {mentions.said}
      </p>
      <PrefilledLine shown={Boolean(fromSuggestion)} />
    </div>
  );
}
