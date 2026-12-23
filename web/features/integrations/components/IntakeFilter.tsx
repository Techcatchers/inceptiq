"use client";

// The intake filter box: a Jira filter in mono, "Check filter"
// to count its matches without saving (a dry run), and one result line: the count, the vendor's own
// words when it refuses the filter (after a save too, with "Nothing was saved."), or why the check
// couldn't run. Checking and the count go in a polite live region; a refusal or a failed check is an
// alert beside it (never inside it), and a refusal marks the field invalid. Used on the scope step and in the connection page's edit mode.
import type { ReactNode, Ref } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { CircleX } from "@/ui/icons";
import { StatusLabel } from "@/ui/status-label";
import { TextArea } from "@/ui/text-area";
import type { Connection } from "../api";
import { pluginName } from "../helpers";
import { matchLine, refusal } from "../tickets-helpers";
import { useCheckFilter } from "../tickets-hooks";

interface Props {
  connection: Connection;
  projectId: string;
  /** The projects the filter applies inside: what's on screen, saved or not. */
  resources: string[];
  label: ReactNode;
  hint: ReactNode;
  value: string;
  onChange: (value: string) => void;
  /** A check starts: the parent clears a save's refusal. */
  onCheck: () => void;
  /** The vendor's words when the last save was refused (422). */
  saveRefusal: string | null;
  placeholder?: string;
  fieldRef?: Ref<HTMLTextAreaElement>;
}

/** What went wrong: the vendor refused the filter (on the check or the save), or the check couldn't
 * run. Null while checking, or when nothing did. */
function problemText(
  check: ReturnType<typeof useCheckFilter>,
  { name, saveRefusal }: { name: string; saveRefusal: string | null },
): string | null {
  if (check.isPending) return null;
  const refused = saveRefusal ?? refusal(check.error);
  if (refused) return `${name} says: ${refused}${saveRefusal ? " Nothing was saved." : ""}`;
  if (!check.isError) return null;
  const why = messageOf(check.error).replace(/\.$/, "");
  return `Couldn't check the filter: ${why}. You can still save; it's checked again then.`;
}

/** Checking, or the count. */
function politeLine(check: ReturnType<typeof useCheckFilter>, name: string): ReactNode {
  if (check.isPending) return <StatusLabel tone="running">Checking with {name}…</StatusLabel>;
  const matches = check.data?.scope.intake?.matches;
  if (matches == null) return null;
  return (
    <span>
      <StatusLabel tone="ok" className="inline-flex align-top">
        {matchLine(matches)}
      </StatusLabel>{" "}
      They stay context; only issues created or updated from now on become requests.
    </span>
  );
}

export function IntakeFilter({
  connection,
  projectId,
  resources,
  label,
  hint,
  value,
  onChange,
  onCheck,
  saveRefusal,
  placeholder,
  fieldRef,
}: Props) {
  const check = useCheckFilter(projectId, connection);
  const name = pluginName(connection.plugin_id);
  const refused = !check.isPending && Boolean(saveRefusal ?? refusal(check.error));
  const problem = problemText(check, { name, saveRefusal });
  const resultId = `intake-${connection.id}-result`;
  return (
    <div className="grid gap-3">
      <TextArea
        mono
        hintFirst
        ref={fieldRef}
        label={label}
        hint={<span className="block max-w-prose">{hint}</span>}
        placeholder={placeholder}
        value={value}
        onChange={(next) => {
          check.reset();
          onChange(next);
        }}
        invalid={refused}
        describedBy={problem ? `${resultId} ${resultId}-problem` : resultId}
      />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {value.trim() && resources.length > 0 && (
          <Button
            variant="secondary"
            // Not isDisabled while it runs: that would drop keyboard focus.
            onPress={() => {
              if (check.isPending) return;
              onCheck();
              check.mutate({ filter: value, resources });
            }}
          >
            Check filter
          </Button>
        )}
        <div className="min-w-0">
          <div id={resultId} role="status" aria-live="polite">
            {problem ? null : politeLine(check, name)}
          </div>
          {problem && (
            <p
              id={`${resultId}-problem`}
              role="alert"
              className="text-danger flex items-start gap-1.5"
            >
              <CircleX aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span>{problem}</span>
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
