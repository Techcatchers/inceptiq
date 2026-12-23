"use client";

// Browse's filter row (DESIGN.md, Knowledge base): the search, then Kind and Source as anchored
// popovers, each option with its count. Below 55rem the search takes the full width and the filters
// wrap under it.
import { pluginName } from "@/features/integrations/helpers";
import { formatCount } from "@/lib/numbers";
import { FilterPopover } from "@/ui/filter-popover";
import { Input, Label, TextField } from "@/ui/text-field";
import type { NodeFilter } from "../api";
import { isNodeKindValue, kindPlural, sourceEntries } from "../helpers";
import { NODE_KINDS, type KbSources } from "../schemas";

export function BrowseFilters({
  text,
  onText,
  filter,
  sources,
  go,
}: {
  text: string;
  onText: (text: string) => void;
  filter: NodeFilter;
  sources: KbSources | undefined;
  go: (next: NodeFilter) => void;
}) {
  const kinds = NODE_KINDS.filter((k) => (sources?.totals.nodes[k] ?? 0) > 0);
  return (
    <div className="tablet:grid-cols-[minmax(0,1fr)_auto_auto] grid grid-cols-2 gap-2">
      <TextField
        value={text}
        onChange={onText}
        className="tablet:col-span-1 col-span-2 grid min-w-0"
      >
        <Label className="sr-only">Search the index</Label>
        <Input
          type="search"
          autoComplete="off"
          spellCheck={false}
          placeholder="Search names, paths, signatures and formulas"
        />
      </TextField>
      <FilterPopover
        label="Kind"
        value={filter.kind ?? "all"}
        options={[
          { id: "all", label: "All kinds" },
          ...kinds.map((k) => ({
            id: k,
            label: kindPlural(k),
            count: formatCount(sources?.totals.nodes[k]),
          })),
        ]}
        onChange={(id) => {
          go({ ...filter, q: text, kind: isNodeKindValue(id) ? id : null });
        }}
      />
      <FilterPopover
        label="Source"
        value={filter.connectionId ?? "all"}
        options={[
          { id: "all", label: "All sources" },
          ...(sources?.sources ?? []).map((s) => ({
            id: s.connection.id,
            label: pluginName(s.connection.plugin_id),
            count: formatCount(sourceEntries(s)),
          })),
        ]}
        onChange={(id) => {
          go({ ...filter, q: text, connectionId: id === "all" ? null : id });
        }}
      />
    </div>
  );
}
