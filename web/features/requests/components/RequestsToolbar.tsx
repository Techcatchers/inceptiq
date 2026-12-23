"use client";

// Requests' toolbar (DESIGN.md, Requests), a wrapping row: the
// search, the Needs you toggle and Waiting on (My requests and Involved), Raised by (not on My
// requests, and only with two or more requesters, or one chosen), a flexible gap, then Sort over the
// columns it orders. It stays live while the list loads or fails. Every count is the API's.
import { CheckboxControl } from "@/ui/checkbox-control";
import { FilterPopover } from "@/ui/filter-popover";
import { ANYONE, raisedByOptions, showsRaisedBy, waitingOptions } from "../list-filters";
import type { CrList } from "../list-schemas";
import { isOpen, SORTS, type Go, type ListState, type Sort } from "../list-state";
import { RequestSearch } from "./RequestSearch";

export function RequestsToolbar({
  s,
  go,
  first,
  labels,
  text,
  setText,
}: {
  s: ListState;
  go: Go;
  /** The list's first page, for the counts; undefined while it loads. */
  first: CrList | undefined;
  /** Every filter option's name seen (useCrList). */
  labels: Record<string, string>;
  /** The search box's text (useSearchText). */
  text: string;
  setText: (text: string) => void;
}) {
  return (
    <div role="search" aria-label="Find a request" className="flex flex-wrap items-center gap-2">
      <RequestSearch
        text={text}
        setText={setText}
        onClear={() => {
          setText("");
          go({ q: "" });
        }}
      />
      {isOpen(s.list) && (
        <>
          <CheckboxControl
            checked={s.needsYou}
            onChange={(on) => {
              go({ needsYou: on });
            }}
            count={first?.needs_you ?? null}
            className="font-medium"
          >
            Needs you
          </CheckboxControl>
          <FilterPopover
            label="Waiting on"
            removable
            placement="bottom start"
            options={waitingOptions(s, first, labels)}
            value={s.waiting ?? ANYONE}
            onChange={(id) => {
              go({ waiting: id || null });
            }}
          />
        </>
      )}
      {showsRaisedBy(s, first) && (
        <FilterPopover
          label="Raised by"
          removable
          placement="bottom start"
          options={raisedByOptions(s, first, labels)}
          value={s.by ?? ANYONE}
          onChange={(id) => {
            go({ by: id || null });
          }}
        />
      )}
      <span aria-hidden="true" className="flex-1" />
      <FilterPopover
        label="Sort"
        options={SORTS}
        value={s.sort}
        onChange={(id) => {
          go({ sort: id as Sort });
        }}
      />
    </div>
  );
}
