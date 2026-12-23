"use client";

// A parent CR's lineage banner (ADR 0015 §5),
// under the tab bar at the `cr` measure, before the archived banner: the archived banner's
// neutral look, a labelled region and never an alert. Exactly one of: being changed in a follow-up,
// that follow-up archived, some systems replaced by a later contract, or all of them (lineageNotice).
// A rejected or withdrawn follow-up shows nothing. The Contract page mounts it too.
import { contractHref } from "@/features/contract/helpers";
import { Banner } from "@/ui/banner";
import { cn } from "@/ui/cn";
import { TextLink } from "@/ui/link";
import { MEASURE } from "@/ui/page";
import { crHref } from "../helpers";
import { useMe } from "../hooks";
import { lineageNotice, replacedBy, type LineageNotice, type ReplacedBy } from "../lineage";
import { andList } from "../question-words";
import type { Cr } from "../schemas";
import { When } from "./When";
import { WithIds } from "./WithIds";

/** "CR-1061's contract v1", linked to that version's Contract page. */
function contractLink(group: ReplacedBy) {
  return (
    <TextLink href={contractHref(group.cr, "overview", { v: String(group.version) })}>
      <span translate="no" className="whitespace-nowrap">
        {group.cr}
      </span>
      &apos;s contract v{group.version}
    </TextLink>
  );
}

/** "CR-1061's contract v1 and CR-1070's contract v1", each linked. */
function contractLinks(groups: ReplacedBy[]) {
  return groups.map((g, i) => (
    <span key={`${g.cr}@${String(g.version)}`}>
      {i > 0 && (i === groups.length - 1 ? " and " : ", ")}
      {contractLink(g)}
    </span>
  ));
}

/** "Contract v2", the parent's own contract as the banner names it. */
const ownOf = (cr: Cr) =>
  cr.contract_version === null ? "Its contract" : `Contract v${String(cr.contract_version)}`;

/** Being changed in a follow-up, open or archived. */
function followWords(
  notice: Extract<LineageNotice, { kind: "changing" | "paused" }>,
  cr: Cr,
  me: string | null,
) {
  const own = ownOf(cr);
  const f = notice.by;
  const link = (
    <TextLink href={crHref(f.cr)}>
      <span translate="no" className="whitespace-nowrap">
        {f.cr}
      </span>
    </TextLink>
  );
  if (notice.kind === "changing")
    return (
      <p>
        <strong className="font-semibold">Being changed in {link}</strong>, raised by{" "}
        {f.requester.id === me ? "you" : f.requester.display_name} <When at={f.created_at} />. {own}{" "}
        stays in force, and is what conformance checks, until <WithIds text={f.cr} />
        &apos;s contract is approved.
      </p>
    );
  const by = f.archived_by && (f.archived_by.id === me ? "You" : f.archived_by.display_name);
  return (
    <p>
      <strong className="font-semibold">Being changed in {link} (archived).</strong>{" "}
      {by && f.archived_at ? (
        <>
          {by} archived it <When at={f.archived_at} />, so the change is paused
        </>
      ) : (
        "It's archived, so the change is paused"
      )}
      , and <WithIds text={cr.id} /> can&apos;t be changed again while it waits. Unarchive{" "}
      <WithIds text={f.cr} /> to carry on, or withdraw it to change <WithIds text={cr.id} /> afresh.{" "}
      {own} stays in force.
    </p>
  );
}

/** Replaced by a later contract: every system, or some. */
function replacedWords(notice: Extract<LineageNotice, { kind: "part" | "whole" }>, cr: Cr) {
  const own = ownOf(cr);
  const groups = replacedBy(notice.replaced);
  const now = andList(groups.map((g) => g.cr));
  if (notice.kind === "whole")
    return (
      <p>
        <strong className="font-semibold">Replaced by {contractLinks(groups)}</strong>,{" "}
        <When at={notice.replaced.at} />. {andList(groups.flatMap((g) => g.labels))}{" "}
        {groups.flatMap((g) => g.labels).length === 1 ? "is" : "are"} checked against{" "}
        <WithIds text={now} />
        &apos;s contract now. {own} stays as it was signed, on the Contract tab. To change this
        behaviour again, change <WithIds text={groups.map((g) => g.cr).join(" or ")} />.
      </p>
    );
  const labels = andList(groups.flatMap((g) => g.labels));
  // A system's name never breaks across lines ("IQ Comp Plan").
  const kept = andList(notice.replaced.kept.map((k) => k.label.replaceAll(" ", "\u00a0")));
  return (
    <p>
      <strong className="font-semibold">
        {groups.map((g, i) => (
          <span key={`${g.cr}@${String(g.version)}`}>
            {i > 0 && "; "}
            {andList(g.labels)} replaced by {contractLink(g)}
          </span>
        ))}
      </strong>
      , <When at={notice.replaced.at} />. Conformance checks {labels} against <WithIds text={now} />{" "}
      now.{" "}
      {kept.length > 0
        ? `${kept} ${notice.replaced.kept.length === 1 ? "is" : "are"} still checked against ${own.toLowerCase()}, which stays as it was signed.`
        : `${own} stays as it was signed.`}
    </p>
  );
}

export function LineageBanner({ cr, className }: { cr: Cr; className?: string }) {
  const me = useMe();
  const notice = lineageNotice(cr);
  if (!notice) return null;
  return (
    <Banner
      tone="neutral"
      className={cn(MEASURE, "border-border-strong rounded-lg", className)}
      row={{ label: `${cr.id}'s lineage` }}
    >
      {notice.kind === "changing" || notice.kind === "paused"
        ? followWords(notice, cr, me)
        : replacedWords(notice, cr)}
    </Banner>
  );
}
