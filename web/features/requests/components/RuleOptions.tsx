"use client";

// A rule question's options (DESIGN.md question card): each with its consequence from the engine, or
// LOGIQ's line on what picking it means, then "Other", in the person's own words. `other` is the value Other selects. `tag` marks one option in
// words ("Sofia's answer", on an approval: ADR 0010 §3), never colour alone. A close call (ADR 0012
// §12.8) names each row by its run ("Run 1's reading"), then that run's after lines and the sandbox's
// figure; its Other is "Neither: say how".
import { Badge } from "@/ui/badge";
import { OptionGroup, OptionRow } from "@/ui/option-group";
import { consequenceLine } from "../helpers";
import { isCloseCall, readingFigure } from "../question-words";
import type { Question } from "../schemas";

type Option = Question["options"][number];

/** A close call's row: the run's after lines, then its figure from the sandbox, in meta. Regular
 * weight: HeroUI's radio row is medium throughout, and only the run's name is the row's title. */
function readingDetail(option: Option) {
  return (
    <span className="grid gap-0.5 font-normal">
      <span className="text-ink">{option.text}</span>
      {option.priced && (
        <span className="text-meta tabular-nums">{readingFigure(option.priced)}</span>
      )}
    </span>
  );
}

/** The engine's consequence on a seeded project, else LOGIQ's words on what picking it means
 * (0.12.0; never "No figure for this one"). */
const optionDetail = (option: Option) =>
  option.consequence ? consequenceLine(option.consequence) : (option.detail ?? undefined);

export function RuleOptions({
  question,
  value,
  onChange,
  other,
  tag,
}: {
  question: Question;
  value: string | null;
  onChange: (value: string) => void;
  other: string;
  tag?: { value: string; label: string } | null;
}) {
  const tagged = (value: string, text: string) =>
    tag?.value === value ? (
      <span className="inline-flex flex-wrap items-center gap-2">
        {text}
        <Badge>{tag.label}</Badge>
      </span>
    ) : (
      text
    );
  const reading = isCloseCall(question.key);
  return (
    <OptionGroup label={question.text} value={value} onChange={onChange}>
      {question.options.map((option) => (
        <OptionRow
          key={option.id}
          value={option.id}
          title={tagged(option.id, reading ? (option.label ?? option.text) : option.text)}
          detail={reading ? readingDetail(option) : optionDetail(option)}
        />
      ))}
      <OptionRow
        value={other}
        title={tagged(other, reading ? "Neither: say how" : "Other")}
        detail={
          reading ? (
            <span className="font-normal">PROTOLAB runs again with your answer as a decision.</span>
          ) : (
            "Write the rule in your own words."
          )
        }
      />
    </OptionGroup>
  );
}
