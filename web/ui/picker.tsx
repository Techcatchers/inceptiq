"use client";

// The one anchored picker (DESIGN.md, Pickers and choosers):
// HeroUI's Popover holding React Aria's Autocomplete, a filter field over a grouped listbox. It floats
// over the page, anchored to its trigger, and never pushes content down. Esc or a click outside closes
// it, and focus returns to the trigger. `single`: pick a row, then confirm with the footer's primary,
// named for the choice. `add`: a pick calls onAdd and closes. `choose`: the current row is selected,
// and a pick calls onChoose and closes (Home's project picker; picking the current row only closes).
// Filtering matches the name and the login before any @, never the meta.
import { PopoverContent, PopoverDialog, PopoverHeading, PopoverRoot } from "@heroui/react";
import { useState, type ReactNode } from "react";
import {
  Autocomplete,
  Header,
  Input,
  ListBox,
  ListBoxItem,
  ListBoxSection,
  SearchField,
  Text,
} from "react-aria-components";
import { Avatar } from "./avatar";
import { Button } from "./button";
import { cn } from "./cn";
import { Building2, Check, CircleX } from "./icons";

type PickerKind = "person" | "department" | "project" | "ticket";

/** A row. `K` narrows the kinds a picker holds, so a callback gets only those back. */
export interface PickerItem<K extends PickerKind = PickerKind> {
  id: string;
  name: string;
  meta?: string;
  /** A project or ticket row is the name alone, with no avatar or icon. */
  kind: K;
  /** The login, for people: the part before any @ is filtered on. */
  login?: string;
  /** A short code before the name, in mono (a ticket's key); filtered on too. */
  code?: string;
  /** A short tag after the name ("Suggested"). */
  tag?: string;
}

export interface PickerGroup<K extends PickerKind = PickerKind> {
  label: string;
  items: PickerItem<K>[];
}

type Mode<K extends PickerKind> =
  | {
      mode: "single";
      defaultChosen?: string | null;
      /** "Assign to Marcus", or the bare verb while nothing is chosen. */
      confirmLabel: (chosen: PickerItem<K> | null) => string;
      onConfirm: (chosen: PickerItem<K>) => void;
      pending?: boolean;
      /** A failed confirm, in the footer; the choice is kept. */
      error?: ReactNode;
    }
  | { mode: "add"; onAdd: (item: PickerItem<K>) => void; disabledKeys?: string[] }
  | {
      mode: "choose";
      current: string | null;
      onChoose: (item: PickerItem<K>) => void;
      /** One action across the footer (New project): a ghost ui/button, full width. */
      footerAction?: ReactNode;
    };

type Props<K extends PickerKind> = Mode<K> & {
  /** A ui/button: the anchor, which opens and closes it. */
  trigger: ReactNode;
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  meta?: ReactNode;
  filterLabel: string;
  groups: PickerGroup<K>[];
  footerMeta?: ReactNode;
  /** The line when nothing matches the filter; "Nothing matches “…”." by default. */
  noMatch?: (filter: string) => ReactNode;
  placement?: "bottom" | "bottom end" | "bottom start" | "top end" | "top start";
  /** The filter's text on open: what was typed after "@" in a reply. */
  defaultFilter?: string;
};

const searchable = (item: PickerItem) =>
  `${item.code ?? ""} ${item.name} ${item.login?.split("@")[0] ?? ""}`;

function Row({ item }: { item: PickerItem }) {
  return (
    <ListBoxItem
      id={item.id}
      textValue={searchable(item)}
      className={cn(
        "group/row flex min-h-11 cursor-pointer items-center gap-3 rounded-sm px-2 py-1.5 outline-none",
        "data-[focused=true]:bg-surface-muted data-[hovered=true]:bg-surface-muted",
        "data-[selected=true]:bg-accent-tint data-[selected=true]:ring-accent data-[selected=true]:ring-1 data-[selected=true]:ring-inset",
        "data-[disabled=true]:text-ink-subtle data-[disabled=true]:cursor-default",
      )}
    >
      {item.kind === "department" && (
        <span
          aria-hidden="true"
          className="bg-surface-muted grid size-7 place-items-center rounded-sm"
        >
          <Building2 className="text-ink-muted size-3.5" />
        </span>
      )}
      {item.kind === "person" && <Avatar name={item.name} />}
      <span className="grid min-w-0 flex-1">
        <Text slot="label" className="text-ink font-medium break-words">
          {/* The space is the name's too: a screen reader reads "REQ-14 Pay on renewals", not one
              run-on word, and the margin is the rest of the gap. */}
          {item.code && (
            <>
              <span translate="no" className="text-ink-muted mr-1 font-mono font-normal">
                {item.code}
              </span>{" "}
            </>
          )}
          {item.name}
          {item.tag && (
            <span className="text-meta text-ink-muted border-hairline ml-2 rounded-sm border px-1.5 font-normal">
              {item.tag}
            </span>
          )}
        </Text>
        {item.meta && (
          <Text slot="description" className="text-meta text-ink-muted">
            {item.meta}
          </Text>
        )}
      </span>
      <Check
        aria-hidden="true"
        className="text-accent invisible size-4 shrink-0 group-data-[selected=true]/row:visible"
      />
    </ListBoxItem>
  );
}

type FooterProps<K extends PickerKind> = Props<K> & {
  close: () => void;
  picked: PickerItem<K> | null;
};

/** A single choice's Cancel and the confirm, named for the choice. */
function confirmRow<K extends PickerKind>(
  single: Extract<Mode<K>, { mode: "single" }>,
  { picked, close }: { picked: PickerItem<K> | null; close: () => void },
) {
  return (
    <div className="flex justify-end gap-2">
      <Button variant="ghost" onPress={close}>
        Cancel
      </Button>
      <Button
        variant="primary"
        isPending={single.pending}
        aria-disabled={picked ? undefined : true}
        onPress={() => {
          if (picked) single.onConfirm(picked);
        }}
      >
        {single.confirmLabel(picked)}
      </Button>
    </div>
  );
}

/** The footer's meta line and, for a single choice, any failure, Cancel and the named confirm. */
function Footer<K extends PickerKind>(props: FooterProps<K>) {
  const single = props.mode === "single" ? props : null;
  const action = props.mode === "choose" ? props.footerAction : null;
  if (action) return <div className="border-hairline grid border-t px-3 py-2">{action}</div>;
  if (!props.footerMeta && !single) return null;
  return (
    <div className="border-hairline grid gap-2 border-t px-3 py-3">
      {props.footerMeta && <p className="text-meta text-ink-muted">{props.footerMeta}</p>}
      {single?.error && (
        <p role="alert" className="text-meta text-danger flex items-start gap-1.5">
          <CircleX aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          <span>{single.error}</span>
        </p>
      )}
      {single && confirmRow(single, props)}
    </div>
  );
}

type Chosen = { chosen: string | null; setChosen: (id: string) => void };

/** The listbox's selection behaviour, by mode. */
function selection<K extends PickerKind>(
  props: Props<K> & { close: () => void },
  items: PickerItem<K>[],
  c: Chosen,
) {
  const ids = (keys: "all" | Iterable<unknown>) => (keys === "all" ? [] : [...keys].map(String));
  if (props.mode === "single") {
    return {
      selectionMode: "single" as const,
      selectedKeys: c.chosen ? [c.chosen] : [],
      onSelectionChange: (keys: "all" | Iterable<unknown>) => {
        const [key] = ids(keys);
        if (key !== undefined) c.setChosen(key);
      },
    };
  }
  if (props.mode === "choose") {
    const { onChoose } = props;
    return {
      selectionMode: "single" as const,
      selectedKeys: props.current ? [props.current] : [],
      // Picking the current row deselects it: that's a choice of the current one, so only close.
      onSelectionChange: (keys: "all" | Iterable<unknown>) => {
        const [key] = ids(keys);
        const item = items.find((i) => i.id === key);
        if (item) onChoose(item);
        props.close();
      },
    };
  }
  const { onAdd } = props;
  return {
    disabledKeys: props.disabledKeys,
    onAction: (key: unknown) => {
      const item = items.find((i) => i.id === key);
      if (item) onAdd(item);
      props.close();
    },
  };
}

function Body<K extends PickerKind>(props: Props<K> & { close: () => void }) {
  const items = props.groups.flatMap((g) => g.items);
  const [chosen, setChosen] = useState<string | null>(
    props.mode === "single" ? (props.defaultChosen ?? null) : null,
  );
  const [query, setQuery] = useState(props.defaultFilter ?? "");
  const picked = items.find((i) => i.id === chosen) ?? null;
  const contains = (text: string, input: string) =>
    text.toLowerCase().includes(input.toLowerCase());
  return (
    <>
      <div className="grid gap-0.5 px-3 pt-3">
        <PopoverHeading slot="title" className="text-body text-ink font-semibold">
          {props.title}
        </PopoverHeading>
        {props.meta && <p className="text-meta text-ink-muted">{props.meta}</p>}
      </div>
      <Autocomplete filter={contains} inputValue={query} onInputChange={setQuery}>
        <SearchField
          aria-label={props.filterLabel}
          autoFocus
          className="px-3 pt-2 pb-1"
          // Esc closes the picker at once, even with a row active (the search field would clear first).
          onKeyDown={(event) => {
            if (event.key === "Escape") props.close();
            else event.continuePropagation();
          }}
        >
          <Input
            placeholder={props.filterLabel}
            autoComplete="off"
            spellCheck={false}
            className="border-border-strong bg-card text-ink placeholder:text-ink-subtle focus-visible:outline-accent h-9 w-full rounded-md border px-3 outline-none focus-visible:outline-2 focus-visible:-outline-offset-1"
          />
        </SearchField>
        {/* The rows take virtual focus from the filter field, so the scroll lives on a wrapper a
            keyboard can reach to scroll it (axe: scrollable-region-focusable). */}
        <div
          tabIndex={0}
          className="focus-visible:outline-accent max-h-60 min-h-0 flex-1 overflow-y-auto overscroll-contain outline-none focus-visible:outline-2 focus-visible:-outline-offset-2"
        >
          <ListBox
            aria-label={props.filterLabel}
            className="px-1 pb-1 outline-none"
            {...selection(props, items, { chosen, setChosen })}
            renderEmptyState={() => (
              <p className="text-meta text-ink-muted px-2 py-3">
                {props.noMatch ? props.noMatch(query) : <>Nothing matches “{query}”.</>}
              </p>
            )}
          >
            {/* A group with nothing matching the filter hides its header too. */}
            {props.groups
              .filter((g) => g.items.some((item) => contains(searchable(item), query)))
              .map((g) => (
                <ListBoxSection key={g.label} id={g.label}>
                  <Header className="text-meta text-ink-muted px-2 pt-2 pb-1 font-medium">
                    {g.label}
                  </Header>
                  {g.items.map((item) => (
                    <Row key={item.id} item={item} />
                  ))}
                </ListBoxSection>
              ))}
          </ListBox>
        </div>
      </Autocomplete>
      <Footer {...props} picked={picked} />
    </>
  );
}

export function Picker<K extends PickerKind = PickerKind>(props: Props<K>) {
  // Each opening gets a new Body. Reopened while it still animates closed, the old one would stay
  // mounted: the filter wouldn't take focus, nor its text what was typed after "@".
  const [last, setLast] = useState({ isOpen: props.isOpen, openings: 0 });
  if (last.isOpen !== props.isOpen) {
    setLast({ isOpen: props.isOpen, openings: last.openings + (props.isOpen ? 1 : 0) });
  }
  return (
    <PopoverRoot isOpen={props.isOpen} onOpenChange={props.onOpenChange}>
      {props.trigger}
      <PopoverContent
        placement={props.placement ?? "bottom end"}
        offset={4}
        className={cn(
          "bg-card shadow-floating max-tablet:w-[calc(100vw-1rem)] flex flex-col overflow-hidden rounded-md p-0",
          props.mode === "choose" ? "w-80" : "w-96",
        )}
      >
        {/* When space is short, the list shrinks and scrolls; the title and footer stay. */}
        <PopoverDialog className="flex min-h-0 flex-1 flex-col outline-none">
          <Body
            key={last.openings}
            {...props}
            close={() => {
              props.onOpenChange(false);
            }}
          />
        </PopoverDialog>
      </PopoverContent>
    </PopoverRoot>
  );
}
