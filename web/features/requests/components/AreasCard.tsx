// What changes behind the scenes (ADR 0016 §3, the approved impact-areas design, option A):
// one card, a row per area the Linker found, in its order. While the repos sync it says when areas show;
// while LOGIQ links, one line; while LOGIQ reads, each area's label, the Linker's why and Reading; then
// the server's rolled-up states and one code-written line summing them. A run that stopped shows the
// areas Not read, with no line. The line is the card's only live region, so each change is heard once.
import type { ReactNode } from "react";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { LoaderCircle } from "@/ui/icons";
import { areaRows, count, MARK, repoName, rollupLine, type ImpactView } from "../impact";
import type { Impact } from "../impact-schemas";
import { AreaRow } from "./AreaRow";
import { When } from "./When";

/** The card's one live line: linking, then reading, then the rollup; none once a run stopped. */
function line(view: ImpactView, impact: Impact): ReactNode {
  if (view === "linking")
    return (
      <span className="inline-flex items-center gap-2">
        <AgentMark agent="LOGIQ" size="sm" />
        LOGIQ is linking your words to the code
        <LoaderCircle
          aria-hidden="true"
          className="text-ink-muted size-3.5 motion-safe:animate-spin"
        />
      </span>
    );
  if (view === "reading")
    return `LOGIQ linked your request to ${count(impact.areas.length, "area")} and is reading the code behind them.`;
  return MARK[view] ? null : rollupLine(impact.areas);
}

/** "In PyLyrics-Extractor · read by LOGIQ 2 hours ago": the repo only when there's one. */
function meta(view: ImpactView, impact: Impact): ReactNode {
  const [only, ...more] = impact.systems;
  const repo = only && more.length === 0 && (
    <code translate="no" className="font-mono">
      {repoName(only.object)}
    </code>
  );
  const done = view !== "reading" && !MARK[view] && impact.at;
  const who =
    view === "reading"
      ? "linked by LOGIQ, now reading"
      : done && (
          <>
            read by LOGIQ <When at={done} />
          </>
        );
  if (!repo && !who) return null;
  return (
    <span className="text-meta text-ink-muted">
      {repo && <>In {repo}</>}
      {repo && who && " · "}
      {who}
    </span>
  );
}

export function AreasCard({
  impact,
  view,
  crId,
}: {
  impact: Impact;
  view: ImpactView;
  crId: string;
}) {
  const waiting = view === "syncing" || view === "linking";
  const lead = line(view, impact);
  return (
    <Card className="@container">
      <CardHeader>
        <CardTitle className="flex-[1_1_12rem]">What changes behind the scenes</CardTitle>
        {!waiting && meta(view, impact)}
      </CardHeader>
      {view === "syncing" ? (
        <CardBody>
          <p className="text-meta text-ink-muted max-w-[62ch]">
            Areas show once the code is synced and LOGIQ has linked your words to it.
          </p>
        </CardBody>
      ) : (
        // The one live region: linking, reading and the rollup each say their line once. A run that
        // stopped has no line, so no body either.
        lead !== null && (
          <CardBody>
            <p aria-live="polite" className="max-w-[62ch] text-pretty">
              {lead}
            </p>
          </CardBody>
        )
      )}
      {!waiting && impact.areas.length > 0 && (
        <ul aria-label="Areas">
          {areaRows(impact).map(({ area, files }, i) => (
            <AreaRow
              key={area.n}
              id={`area-${String(i)}`}
              area={area}
              files={files}
              impact={impact}
              crId={crId}
              mark={MARK[view]}
            />
          ))}
        </ul>
      )}
    </Card>
  );
}
