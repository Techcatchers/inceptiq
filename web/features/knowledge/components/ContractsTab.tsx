"use client";

// Contracts (ADR 0017 §2): the project's contract versions, grouped Signed, In sign-off and
// Superseded. Each opens its version's view, which links to the real Contract page; nothing is
// rendered twice.
import { RowGroup } from "@/ui/row-group";
import { RowList } from "@/ui/row-list";
import { RowListSkeleton } from "@/ui/row-list.skeleton";
import { EmptyState } from "@/ui/empty-state";
import { formatCount } from "@/lib/numbers";
import { plural } from "../helpers";
import { useKbContracts } from "../hooks";
import type { KbContract } from "../schemas";
import { ContractRow } from "./ContractRow";
import { QueryFailed } from "./QueryFailed";

const GROUPS: { status: KbContract["status"]; title: string }[] = [
  { status: "signed", title: "Signed" },
  { status: "in_sign_off", title: "In sign-off" },
  { status: "superseded", title: "Superseded" },
];

export function ContractsTab({ projectId }: { projectId: string }) {
  const query = useKbContracts(projectId);
  if (query.isPending) return <RowListSkeleton />;
  if (query.isError)
    return (
      <QueryFailed
        error={query.error}
        retry={() => void query.refetch()}
        title="The contracts didn't load"
      />
    );
  const all = query.data.items;
  if (all.length === 0)
    return (
      <EmptyState title="No contract is signed yet">
        A request&apos;s contract is built when its owner approves the behaviour, and shows here
        from then on.
      </EmptyState>
    );
  const groups = GROUPS.map((g) => ({
    ...g,
    items: all.filter((c) => c.status === g.status),
  })).filter((g) => g.items.length > 0);
  const signed = all.filter((c) => c.status === "signed").length;
  const superseded = all.filter((c) => c.status === "superseded").length;
  return (
    <RowList
      title="Contracts"
      headingId="kb-contracts"
      meta={`${formatCount(signed)} signed · ${plural(superseded, "superseded version")}`}
      groups={groups.map((g, i) => (
        <RowGroup key={g.status} title={g.title} count={g.items.length} first={i === 0}>
          {g.items.map((c) => (
            <ContractRow key={`${c.cr}-${String(c.version)}`} contract={c} />
          ))}
        </RowGroup>
      ))}
    />
  );
}
