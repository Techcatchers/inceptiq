"use client";

// A filter button with its choices (DESIGN.md, Knowledge base's Browse: Kind and Source; Requests'
// Waiting on, Raised by and Sort): a secondary 2.25rem button, "Kind: All kinds", that opens an
// anchored popover (HeroUI's, React Aria's) holding a single-choice list, each option with its count
// and the chosen one checked, so it isn't colour alone. An option may carry a description line, be
// disabled (a zero count), or sit under a group label ("Departments"). Focus moves to the chosen
// option; arrows, Home and End move, Enter or a click chooses and closes; Esc or a click outside
// closes, and focus returns to the button. Below 55rem it's a sheet across the viewport, its options at
// the touch height. `removable`: while the value isn't the first option the button is the chip (accent
// tint, accent border, accent-strong words) with a joined 2rem remove button that picks the first
// option and puts focus back on the button. Sort leaves it off: sorting hides nothing.
import { PopoverContent, PopoverDialog, PopoverRoot } from "@heroui/react";
import { Fragment, useRef, useState } from "react";
import {
  Button as AriaButton,
  Header,
  ListBox,
  ListBoxItem,
  ListBoxSection,
  Text,
} from "react-aria-components";
import { cn } from "./cn";
import { Check, ChevronDown, X } from "./icons";

export interface FilterOption {
  id: string;
  label: string;
  /** Its count, in meta, tabular. */
  count?: string;
  /** One meta line under the label ("LOGIQ or PROTOLAB is running"). */
  description?: string;
  /** Not choosable (nothing would show). */
  disabled?: boolean;
  /** Its group's label ("Departments"); a group's options are consecutive. */
  group?: string;
}

const FOCUS =
  "data-[focus-visible=true]:outline-accent outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-2";

/** Consecutive options of one group, in order. */
function sectionsOf(options: FilterOption[]) {
  const out: { group?: string; items: FilterOption[] }[] = [];
  for (const o of options) {
    const last = out.at(-1);
    if (last && last.group === o.group) last.items.push(o);
    else out.push({ group: o.group, items: [o] });
  }
  return out;
}

function Option({ o }: { o: FilterOption }) {
  return (
    <ListBoxItem
      id={o.id}
      textValue={o.label}
      isDisabled={o.disabled}
      className={cn(
        "text-body flex min-h-9 cursor-pointer items-center gap-2 rounded-sm px-3 py-1 outline-none",
        "max-tablet:min-h-touch data-[focused=true]:bg-surface-muted data-[hovered=true]:bg-surface-muted",
        "data-[disabled=true]:text-ink-subtle data-[disabled=true]:cursor-default",
        "data-[focus-visible=true]:outline-accent data-[focus-visible=true]:outline-2 data-[focus-visible=true]:-outline-offset-2",
      )}
    >
      {({ isSelected }) => (
        <>
          <Check
            aria-hidden="true"
            className={cn("size-3.5 shrink-0", !isSelected && "invisible")}
          />
          <span className="grid min-w-0 flex-1">
            <Text slot="label" className="truncate">
              {o.label}
            </Text>
            {o.description && (
              <Text slot="description" className="text-meta text-ink-muted">
                {o.description}
              </Text>
            )}
          </span>
          {o.count && <span className="text-meta text-ink-muted tabular-nums">{o.count}</span>}
        </>
      )}
    </ListBoxItem>
  );
}

/** The single-choice list, in its groups. `onPick(null)`: the checked option picked again. */
function Choices({
  label,
  options,
  value,
  onPick,
}: {
  label: string;
  options: FilterOption[];
  value: string;
  onPick: (id: string | null) => void;
}) {
  return (
    <ListBox
      aria-label={label}
      autoFocus
      selectionMode="single"
      selectedKeys={[value]}
      // Picking the checked option again deselects it (an empty set): that closes, choosing nothing.
      // React Stately fires no change for a pick that leaves the set as it was, so the list allows
      // the empty set rather than disallowing it.
      onSelectionChange={(keys) => {
        const next = keys === "all" ? undefined : keys.values().next().value;
        onPick(next === undefined ? null : String(next));
      }}
      className="grid max-h-[min(24rem,60dvh)] gap-0.5 overflow-y-auto outline-none"
    >
      {sectionsOf(options).map((s, i) =>
        s.group ? (
          <ListBoxSection key={s.group} className="grid gap-0.5">
            <Header className="text-meta text-ink-muted px-3 pt-2 pb-1 font-medium">
              {s.group}
            </Header>
            {s.items.map((o) => (
              <Option key={o.id} o={o} />
            ))}
          </ListBoxSection>
        ) : (
          <Fragment key={`_${String(i)}`}>
            {s.items.map((o) => (
              <Option key={o.id} o={o} />
            ))}
          </Fragment>
        ),
      )}
    </ListBox>
  );
}

/** The active filter's joined remove: "Remove the Waiting on filter". */
function RemoveButton({ label, onPress }: { label: string; onPress: () => void }) {
  return (
    <AriaButton
      aria-label={`Remove the ${label} filter`}
      onPress={onPress}
      className={cn(
        "border-accent border-l-accent/35 bg-accent-tint text-accent-strong data-[hovered=true]:bg-card grid h-9 w-8 shrink-0 place-items-center rounded-r-md border",
        FOCUS,
      )}
    >
      <X aria-hidden="true" className="size-3.5" />
    </AriaButton>
  );
}

export function FilterPopover({
  label,
  options,
  value,
  onChange,
  removable = false,
  placement = "bottom end",
}: {
  /** "Kind": the button reads "Kind: <the chosen option>". */
  label: string;
  options: FilterOption[];
  value: string;
  onChange: (id: string) => void;
  /** A filter that hides rows: the active look and its remove button off the first option. */
  removable?: boolean;
  placement?: "bottom start" | "bottom end";
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const chosen = options.find((o) => o.id === value) ?? options[0];
  const active = removable && value !== options[0]?.id;
  return (
    <span className="inline-flex min-w-0">
      <PopoverRoot isOpen={open} onOpenChange={setOpen}>
        <AriaButton
          ref={trigger}
          className={cn(
            "border-border-strong bg-card text-ink data-[hovered=true]:bg-surface-muted inline-flex h-9 max-w-72 min-w-0 items-center gap-1.5 rounded-md border px-3",
            "aria-expanded:bg-surface-muted",
            active &&
              "bg-accent-tint border-accent text-accent-strong data-[hovered=true]:bg-card aria-expanded:bg-card rounded-r-none border-r-0",
            FOCUS,
          )}
        >
          <span className={cn("whitespace-nowrap", !active && "text-ink-muted")}>{label}:</span>{" "}
          <span className="truncate font-medium">{chosen?.label}</span>
          <ChevronDown
            aria-hidden="true"
            className={cn("size-4 shrink-0", !active && "text-ink-muted")}
          />
        </AriaButton>
        <PopoverContent
          placement={placement}
          offset={4}
          className="bg-card shadow-floating max-tablet:w-[calc(100vw-1rem)] w-72 rounded-md p-0"
        >
          <PopoverDialog aria-label={label} className="p-1 outline-none">
            <Choices
              label={label}
              options={options}
              value={value}
              onPick={(id) => {
                if (id !== null && id !== value) onChange(id);
                setOpen(false);
              }}
            />
          </PopoverDialog>
        </PopoverContent>
      </PopoverRoot>
      {active && (
        <RemoveButton
          label={label}
          onPress={() => {
            onChange(options[0]?.id ?? "");
            trigger.current?.focus();
          }}
        />
      )}
    </span>
  );
}
