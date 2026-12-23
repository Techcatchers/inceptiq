"use client";

// The contract's header: the crumbs, "Behaviour
// contract v1", the fingerprint, the CR's status and risk, which systems it touches with See them,
// the signature line pinned to the fingerprint (or, approved by the requester alone, that no
// department was involved and which risk floors matched none), what an earlier contract it changes
// means for its signers (ADR 0015 §5), then the PROTOLAB line: which simulation and run set the
// figures, and how many scenarios the runs agreed on. Two slots wait for ADR 0015's components.
import { statusOf } from "@/features/requests/helpers";
import { formatTime } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { FingerprintChip } from "@/ui/fingerprint-chip";
import { RiskBadge } from "@/ui/risk-badge";
import { StatusLabel } from "@/ui/status-label";
import { useContractView } from "../context";
import { ContractCrumbs } from "./ContractCrumbs";
import { ContractLink } from "./ContractLink";
import { HeaderSignatures } from "./HeaderSignatures";
import { CONTRACT_TITLE } from "./layout";
import { SYSTEMS_CARD } from "./SystemsTouchedCard";
import { protolabLine, touchSummary } from "../helpers";
import { headerNotes } from "../inherits";

export function ContractHeader() {
  const { id, contract, sim, cr } = useContractView();
  const status = cr && statusOf(cr.status);
  return (
    <header className="grid gap-3">
      <div className="grid gap-1">
        <ContractCrumbs id={id} />
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <h1
            id={CONTRACT_TITLE}
            tabIndex={-1}
            className="text-headline font-semibold outline-none"
          >
            Behaviour contract v{contract.version}
          </h1>
          {/* SLOT (ADR 0015 §12 screens 16 and 20): <ChangeThis cr={cr} /> mounts here, right of
              the title, rendered only when `cr.can_change`. */}
        </div>
        {/* SLOT (screen 16): <LineageLine cr={cr} /> mounts here, under the title. */}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <FingerprintChip fingerprint={contract.fingerprint} />
        {cr && status && (
          <span className="bg-surface-muted text-meta inline-flex items-center rounded-full px-2 py-0.5 tabular-nums">
            <StatusLabel tone={status.tone} className="[&_svg]:size-3.5">
              {status.label} · <time dateTime={cr.status_at}>{formatTime(cr.status_at)}</time>
            </StatusLabel>
          </span>
        )}
        {cr?.risk && (
          <RiskBadge
            level={cr.risk.level}
            label={cr.risk.label}
            provisional={cr.risk.phase === "provisional"}
          />
        )}
      </div>
      <p className="text-meta text-ink-muted">
        {touchSummary(contract)}{" "}
        <ContractLink tab="overview" focus={SYSTEMS_CARD}>
          See them
        </ContractLink>
      </p>
      <HeaderSignatures />
      {headerNotes(contract).map((note) => (
        <p key={note} className="text-meta text-ink-muted">
          {note}
        </p>
      ))}
      <p className="text-meta text-ink-muted flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="text-ink inline-flex items-center gap-1.5 font-semibold">
          <AgentMark agent="PROTOLAB" size="sm" />
          PROTOLAB
        </span>
        <span>{protolabLine(contract, sim)}</span>
      </p>
    </header>
  );
}
