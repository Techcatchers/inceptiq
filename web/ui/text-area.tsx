"use client";

// HeroUI's TextArea in a TextField, for free text: the composer, the reply box, an answer in the
// person's own words, the request editor. `bare` drops the field's own border and fill, for a box that
// draws its own (the composer: DESIGN.md composer). The label is always there for assistive tech;
// `hideLabel` keeps it visually hidden where the placeholder and the box's context say it. `hint` and
// `error` sit under the field and are wired to it (aria-describedby); an error marks it invalid, with
// an icon, and is announced (role="alert"). `resizable` lets it grow vertically from 8.5rem. `mono`
// is for code typed as code (a Jira filter): mono type, never translated, no spellcheck. `invalid`
// marks the field invalid when its message sits elsewhere, named by `describedBy`; `hintFirst` puts
// the hint between the label and the box. `errorId` names the error's element, which the box points at
// with aria-errormessage. `grow` sizes the box to its text, from `rows` up to `maxRows` lines, then
// scrolls (CSS `field-sizing`; a browser without it keeps `rows` and scrolls).
import { Description, FieldError, Label, TextAreaRoot, TextField } from "@heroui/react";
import type { KeyboardEvent, ReactNode, Ref } from "react";
import { cn } from "./cn";
import { CircleX } from "./icons";

interface Props {
  label: ReactNode;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  rows?: number;
  hideLabel?: boolean;
  bare?: boolean;
  onKeyDown?: (event: KeyboardEvent<HTMLTextAreaElement>) => void;
  disabled?: boolean;
  readOnly?: boolean;
  /** Read-only and announced as unavailable, but still focusable, so its description (why) is
   * read: Home's composer with no system connected. Pair it with `readOnly`. */
  ariaDisabled?: boolean;
  resizable?: boolean;
  grow?: boolean;
  maxRows?: number;
  hint?: ReactNode;
  error?: string | null;
  ref?: Ref<HTMLTextAreaElement>;
  name?: string;
  mono?: boolean;
  invalid?: boolean;
  describedBy?: string;
  hintFirst?: boolean;
  errorId?: string;
}

function boxClass({
  resizable,
  mono,
  bare,
  grow,
}: Pick<Props, "resizable" | "mono" | "bare" | "grow">) {
  return cn(
    "rounded-md",
    mono && "text-mono font-mono",
    resizable ? "min-h-34 resize-y" : mono ? "resize-y" : "resize-none",
    grow && "field-sizing-content overflow-y-auto",
    bare
      ? "border-0 bg-transparent p-0 shadow-none outline-none focus-visible:ring-0 data-[focus-visible=true]:ring-0"
      : "shadow-none",
  );
}

/** `lh` is one line of the box's own type, so the bounds follow its font size. */
const growBounds = (grow: boolean | undefined, rows: number, maxRows: number) =>
  grow ? { minHeight: `${String(rows)}lh`, maxHeight: `${String(maxRows)}lh` } : undefined;

export function TextArea({
  label,
  value,
  onChange,
  placeholder,
  rows = 2,
  hideLabel,
  bare,
  onKeyDown,
  disabled,
  readOnly,
  ariaDisabled,
  resizable,
  grow,
  maxRows = 12,
  hint,
  error,
  ref,
  name,
  mono,
  invalid,
  describedBy,
  hintFirst,
  errorId,
}: Props) {
  const description = hint && (
    <Description className="text-meta text-ink-muted block">{hint}</Description>
  );
  return (
    <TextField
      value={value}
      onChange={onChange}
      isDisabled={disabled}
      isReadOnly={readOnly}
      isInvalid={Boolean(error) || invalid}
      name={name}
      aria-describedby={describedBy}
      className="grid gap-1"
    >
      {/* The label stays ink when the field is invalid: the border, the icon and the message say it. */}
      <Label className={cn("text-ink after:hidden", hideLabel && "sr-only")}>{label}</Label>
      {hintFirst && description}
      <TextAreaRoot
        ref={ref}
        rows={rows}
        placeholder={placeholder}
        onKeyDown={onKeyDown}
        autoComplete="off"
        aria-disabled={ariaDisabled}
        aria-errormessage={error && errorId ? errorId : undefined}
        {...(mono && { translate: "no" as const, spellCheck: false })}
        className={boxClass({ resizable, mono, bare, grow })}
        style={growBounds(grow, rows, maxRows)}
      />
      {/* HeroUI hides the hint once the field is invalid; it still says what saving does, so it stays. */}
      {!hintFirst && description}
      {/* Only its own message: an `invalid` field's message sits elsewhere, and says it there. */}
      {error && (
        <FieldError className="px-0">
          <span
            id={errorId}
            role="alert"
            className="text-danger text-body inline-flex items-start gap-1.5"
          >
            <CircleX aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {error}
          </span>
        </FieldError>
      )}
    </TextField>
  );
}
