"use client";

// HeroUI's ComboBox (React Aria's) with custom values allowed, in the field's look:
// type anything, or pick a suggestion from a floating listbox whose options
// carry an avatar, the name, then the login and a note in meta. Picking one puts its login in the
// field. React Aria gives role=combobox, aria-expanded, aria-controls and aria-activedescendant; arrow
// keys move, Enter picks, Esc closes the list before anything around it.
import { ComboBoxPopover, ComboBoxRoot, ListBox, ListBoxItem, ListBoxSection } from "@heroui/react";
import { useId, type ReactNode } from "react";
import { Header } from "react-aria-components";
import { Avatar } from "./avatar";
import { cn } from "./cn";
import { CircleX } from "./icons";
import { Input, Label } from "./text-field";

export interface ComboOption {
  id: string;
  name: string;
  /** What picking it puts in the field. */
  login: string;
  /** After the login, in meta: "Already in Comp plan FY27". */
  note?: string;
}

export interface ComboSection {
  label: string;
  options: ComboOption[];
}

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
  sections: ComboSection[];
  placeholder?: string;
  description?: ReactNode;
  /** Shown with CircleX under the field; the input gets aria-invalid and aria-errormessage. */
  error?: ReactNode;
  isReadOnly?: boolean;
  autoFocus?: boolean;
  name?: string;
}

/** Suggestions match the name or the login, in any case, from the second character. */
function filtered(sections: ComboSection[], value: string): ComboSection[] {
  const q = value.trim().toLowerCase();
  if (q.length < 2) return [];
  return sections
    .map((s) => ({
      ...s,
      options: s.options.filter((o) => `${o.name} ${o.login}`.toLowerCase().includes(q)),
    }))
    .filter((s) => s.options.length > 0);
}

/** A suggestion: the avatar, the name, then the login and any note in meta. */
function option(o: ComboOption) {
  return (
    <ListBoxItem
      key={o.id}
      id={o.id}
      textValue={o.login}
      className={cn(
        "flex min-h-11 items-center gap-3 rounded-sm px-2 py-1.5",
        "data-[focused=true]:bg-surface-muted data-[hovered=true]:bg-surface-muted",
      )}
    >
      <Avatar name={o.name} />
      <span className="grid min-w-0">
        <span className="text-ink">{o.name}</span>
        <span className="text-meta text-ink-muted [overflow-wrap:anywhere]">
          {o.login}
          {o.note && ` · ${o.note}`}
        </span>
      </span>
    </ListBoxItem>
  );
}

export function ComboBox(props: Props) {
  const { label, value, onChange, error, isReadOnly } = props;
  const errorId = useId();
  const hintId = useId();
  const shown = filtered(props.sections, value);
  const all = shown.flatMap((s) => s.options);
  return (
    <div className="grid gap-1">
      <ComboBoxRoot
        allowsCustomValue
        allowsEmptyCollection={false}
        menuTrigger="input"
        inputValue={value}
        onInputChange={onChange}
        onChange={(key) => {
          const picked = all.find((o) => o.id === key);
          if (picked) onChange(picked.login);
        }}
        defaultFilter={() => true}
        isReadOnly={isReadOnly}
        isInvalid={Boolean(error)}
        name={props.name}
        className="grid gap-1"
      >
        <Label>{label}</Label>
        <Input
          placeholder={props.placeholder}
          autoFocus={props.autoFocus}
          autoComplete="off"
          spellCheck={false}
          translate="no"
          aria-errormessage={error ? errorId : undefined}
          aria-describedby={props.description ? hintId : undefined}
        />
        <ComboBoxPopover className="bg-card shadow-floating rounded-md p-1">
          <ListBox className="max-h-60 overflow-y-auto p-0">
            {shown.map((section) => (
              <ListBoxSection key={section.label} id={section.label}>
                <Header className="text-meta text-ink-muted px-2 pt-2 pb-1 font-medium">
                  {section.label}
                </Header>
                {section.options.map(option)}
              </ListBoxSection>
            ))}
          </ListBox>
        </ComboBoxPopover>
      </ComboBoxRoot>
      {error && (
        <p id={errorId} role="alert" className="text-meta text-danger flex items-start gap-1.5">
          <CircleX aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          <span>{error}</span>
        </p>
      )}
      {/* Not HeroUI's Description, which hides itself while the field is invalid. */}
      {props.description && (
        <p id={hintId} className="text-meta text-ink-muted">
          {props.description}
        </p>
      )}
    </div>
  );
}
