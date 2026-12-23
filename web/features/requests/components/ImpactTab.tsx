"use client";

// Impact (ADR 0007 §6; ADR 0016 §3, the approved impact-areas design): what changes behind
// the scenes in the requester's words, how much of a change by the code's counts, the request's own
// words found outside the areas (with, after the first card, what earlier signed contracts say about the
// same code: ADR 0015's OverlapCard), then the exploration card, the data models and what isn't readable.
// The order holds in every state, and cards fill in place, so nothing is inserted above later. A
// request that couldn't link says what was tried instead; one linked by its words as written, and a
// snapshot from before the Linker, keep the file cards. Polled while the stage explores.
// Planning (ADR 0016 §7, amended 25 Nov): a card per model right after the code's areas card, with
// the code cards holding only code's areas; a planning-only project has no code cards, no Data
// models and no "Not readable yet", and with a model chosen nothing says only code is read.
import type { ReactNode } from "react";
import { useImpactRetry } from "../hooks";
import { showsCode, showsPlanning, viewOf, type ImpactView } from "../impact";
import { codeSide } from "../impact-plan";
import type { Impact } from "../impact-schemas";
import type { Cr } from "../schemas";
import { AreasCard } from "./AreasCard";
import { ImpactSkeleton } from "./AreasCard.skeleton";
import { DataModelsCard } from "./DataModelsCard";
import { ExplorationCard } from "./ExplorationCard";
import { ImpactFiles } from "./ImpactFiles";
import { NoCodeCard } from "./NoCodeCard";
import { NotLinkedCard } from "./NotLinkedCard";
import { NotReadable } from "./NotReadable";
import { OverlapCard } from "./OverlapCard";
import { PlanCard } from "./PlanCard";
import { PlanWaitingCard } from "./PlanWaitingCard";
import { SizeCard } from "./SizeCard";
import { TabError } from "./TabError";
import { UnplacedAreasCard } from "./UnplacedAreasCard";
import { WordHitsCard } from "./WordHitsCard";

/** Who can edit the request, as the stage bar names them: null for the caller. */
const editorOf = (cr: Cr | undefined) => (!cr || cr.run.can_edit ? null : cr.owner.display_name);

/** "Changes what CR-1042 signed": one card per closed contract it overlaps, newest first (ADR 0015). */
function Overlaps({ impact, cr }: { impact: Impact; cr: Cr | undefined }) {
  const follows = cr?.follows?.cr;
  return impact.signed.map((s) => (
    <OverlapCard key={`${s.cr}@${String(s.version)}`} signed={s} follows={s.cr === follows} />
  ));
}

/** How many overlap cards the skeleton holds (`CrOut.overlaps`); none before the CR loads. */
const overlapsOf = (cr: Cr | undefined) => cr?.overlaps ?? 0;

/** The planning models' cards, then the areas no chosen model holds (on a code request too). */
function models(impact: Impact, view: ImpactView, live: boolean) {
  return (
    <>
      {impact.planning.map((model, i) => (
        <PlanCard
          key={model.object}
          model={model}
          index={i}
          impact={impact}
          view={view}
          live={live && i === 0}
        />
      ))}
      <UnplacedAreasCard impact={impact} />
    </>
  );
}

/** The cards above the exploration card, by view; the planning models' after the first, then the
 * overlap cards. A planning-only project has the models' cards alone. */
function lead({
  view,
  impact: all,
  crId,
  risk,
  editor,
  overlaps: after,
}: {
  view: ImpactView;
  impact: Impact;
  crId: string;
  risk: Cr["risk"] | null;
  editor: string | null;
  overlaps: ReactNode;
}) {
  const code = showsCode(all);
  const planned = models(all, view, !code);
  if (!code)
    return (
      <>
        {all.planning.length === 0 && (
          <PlanWaitingCard exploring={["syncing", "linking", "reading"].includes(view)} />
        )}
        {planned}
        {after}
      </>
    );
  const impact = codeSide(all);
  const overlaps = (
    <>
      {planned}
      {after}
    </>
  );
  if (view === "not_linked")
    return (
      <>
        <NotLinkedCard impact={impact} risk={risk} crId={crId} editor={editor} />
        {overlaps}
      </>
    );
  // Text only, or a snapshot stored before the Linker ran: no areas, so the file cards.
  const legacy = !impact.link && view !== "syncing" && view !== "linking";
  if (view === "text_only" || legacy)
    return (
      <>
        <ImpactFiles impact={impact} crId={crId} textOnly={view === "text_only"} />
        {overlaps}
        {view === "text_only" && <SizeCard impact={impact} risk={risk} crId={crId} />}
      </>
    );
  const finished = view === "done" || view === "partial" || view === "stale";
  return (
    <>
      <AreasCard impact={impact} view={view} crId={crId} />
      {overlaps}
      <SizeCard impact={impact} risk={risk} crId={crId} />
      {finished && <WordHitsCard impact={impact} />}
    </>
  );
}

/** Under the exploration card: Data models (code only, once synced), then what isn't read, unless
 * a planning model was: then nothing says only code is read. */
function below(impact: Impact, view: ImpactView) {
  const waiting = view === "syncing" || view === "linking";
  return (
    <>
      {!waiting && showsCode(impact) && <DataModelsCard impact={impact} />}
      {!showsPlanning(impact) && <NotReadable what="beyond_code" />}
    </>
  );
}

export function ImpactTab({ id, cr }: { id: string; cr: Cr | undefined }) {
  const { impact, retry } = useImpactRetry(id, cr?.status);
  if (impact.isPending) return <ImpactSkeleton overlaps={overlapsOf(cr)} />;
  if (impact.isError)
    return <TabError what="Impact" error={impact.error} onRetry={() => void impact.refetch()} />;
  const data = impact.data;
  const view = viewOf(data);
  if (view === "not_started") return <NotReadable what="impact" />;
  if (view === "no_code")
    return (
      <>
        <NoCodeCard />
        <Overlaps impact={data} cr={cr} />
        <NotReadable what="beyond_code" />
      </>
    );
  const risk = cr?.risk ?? null;
  const editor = editorOf(cr);
  return (
    <>
      {lead({
        view,
        impact: data,
        crId: id,
        risk,
        editor,
        overlaps: <Overlaps impact={data} cr={cr} />,
      })}
      <ExplorationCard
        impact={data}
        crId={id}
        errorKind={cr?.run.stage === "explore" ? cr.run.error_kind : null}
        retry={retry}
      />
      {below(data, view)}
    </>
  );
}
