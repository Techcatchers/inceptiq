"use client";

// The call dialog's body: the call's line, "What it was given" (by reference) and "What it
// returned" (as stored), or its loading and error states. Read when the dialog opens.
import { useContext, type ReactNode } from "react";
import { messageOf } from "@/lib/api/client";
import { formatCount, formatMicroUsd } from "@/lib/numbers";
import { ErrorAlert } from "@/ui/error-alert";
import { Skeleton } from "@/ui/skeleton";
import { ExactValue } from "@/ui/exact-value";
import { callOutcome, figureOf, frameWords, missingWords, type CallDetail } from "../call-detail";
import { useCallDetail } from "../hooks";
import { CallOutput } from "./CallOutput";
import { CallParams } from "./CallParams";
import { Duration } from "./Duration";
import { TimelineContext } from "./timeline-context";

type Input = CallDetail["input"];

const section = (title: string, children: ReactNode) => (
  <section className="grid gap-3">
    <h3 className="text-title font-semibold">{title}</h3>
    {children}
  </section>
);

const labelled = (title: string, children: ReactNode) => (
  <section key={title} className="grid gap-1.5">
    <h4 className="text-meta text-ink-muted font-medium">{title}</h4>
    {children}
  </section>
);

const muted = (text: string) => <p className="text-ink-muted text-pretty">{text}</p>;
const plural = (n: number, one: string, many: string) =>
  `${formatCount(n)} ${n === 1 ? one : many}`;

function callLine(call: CallDetail["call"], now: number) {
  const end = call.ended_at ? new Date(call.ended_at).getTime() : now;
  const seconds = (end - new Date(call.started_at).getTime()) / 1000;
  const refused = call.refusals > 0 && ` · ${plural(call.refusals, "reply", "replies")} refused`;
  return (
    <div className="text-meta text-ink-muted grid gap-0.5">
      <p>
        <code translate="no" className="text-ink font-mono">
          {call.alias}
        </code>
        {" · "}
        {call.timed ? <Duration seconds={seconds} /> : "time not recorded"}
        {` · ${plural(call.tries, "try", "tries")} · ${callOutcome(call)}`}
        {refused}
      </p>
      <p className="tabular-nums">
        {formatCount(call.tokens_in)} tokens in · {formatCount(call.tokens_out)} out · est.{" "}
        {formatMicroUsd(call.cost_microusd)}
        {call.prompt_hash && (
          <>
            {" · prompt "}
            <code translate="no" className="font-mono">
              {call.prompt_hash.slice(0, 8)}
            </code>
          </>
        )}
      </p>
    </div>
  );
}

const refs = (input: Input) => (
  <ul className="grid gap-1">
    {input.systems.map((s) => (
      <li key={s.id}>
        {s.label}
        {s.commit && (
          <span className="text-meta text-ink-muted">
            {" at "}
            <code translate="no" className="font-mono">
              {s.commit.slice(0, 12)}
            </code>
          </span>
        )}
      </li>
    ))}
    {input.slices.map((s) => (
      <li key={s.ref} className="[overflow-wrap:anywhere]">
        <code translate="no" className="text-mono font-mono">
          {s.path ? `${s.path}${s.start_line ? `:${String(s.start_line)}` : ""}` : s.ref}
        </code>
      </li>
    ))}
  </ul>
);

/** "D3 · `commission_rate` 0.08": each decision the frame bound to a param, as it bound it. */
const decisions = (input: Input) => (
  <ul className="grid gap-1">
    {input.decisions.map((d) => (
      <li key={`${d.label}:${d.param}`} className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-medium">{d.label}</span>
        <code translate="no" className="text-mono font-mono [overflow-wrap:anywhere]">
          {d.param}
        </code>
        <span className="tabular-nums">
          <ExactValue {...figureOf(d.value)} />
        </span>
      </li>
    ))}
  </ul>
);

function request(data: CallDetail) {
  const { input } = data;
  const frame = frameWords(input.frame_of, data.simulation_id);
  return labelled(
    "The request",
    <>
      <p className="bg-surface rounded-md px-3 py-2 text-pretty">{input.request}</p>
      {input.edited_since && muted("The request has been edited since this call.")}
      {input.replies !== null &&
        muted(`${plural(input.replies, "reply", "replies")} from the owner`)}
      {frame && muted(frame)}
    </>,
  );
}

function given(data: CallDetail) {
  const { input } = data;
  const { records, params, cases } = input;
  return [
    request(data),
    // LOGIQ's calls carry none.
    input.decisions.length > 0 && labelled("Decisions", decisions(input)),
    params &&
      params.length > 0 &&
      labelled("Params", <CallParams caption="The params it was given" params={params} />),
    input.systems.length + input.slices.length > 0 &&
      labelled("Code and models it read", refs(input)),
    // A frame call that read no records says nothing of them.
    records !== null &&
      records > 0 &&
      labelled("Records", <p>{plural(records, "record", "records")}</p>),
    cases &&
      cases.length > 0 &&
      labelled(
        "Cases",
        <ul className="grid gap-1">
          {cases.map((c) => (
            <li key={c.id}>
              <code translate="no" className="text-mono mr-2 font-mono">
                {c.id}
              </code>
              {c.title}
            </li>
          ))}
        </ul>,
      ),
  ];
}

function loaded(data: CallDetail, now: number) {
  const returned =
    data.output === null || data.output === undefined ? (
      muted(missingWords(data.missing))
    ) : (
      <CallOutput purpose={data.call.purpose} output={data.output} />
    );
  return (
    <>
      {callLine(data.call, now)}
      {section("What it was given", given(data))}
      {section(
        "What it returned",
        <>
          {returned}
          {data.refused &&
            data.refused.length > 0 &&
            labelled("Why its replies were refused", refusals(data.refused, data.call))}
        </>,
      )}
    </>
  );
}

/** Each refused reply's problem, by position: the same check often fails twice, so the text is no
 * key. Every reply but the last was asked again; the last too when the call still answered. */
const refusals = (problems: string[], call: CallDetail["call"]) => (
  <ol className="grid gap-1.5">
    {problems.map((problem, i) => {
      const last = i === problems.length - 1 && call.outcome !== "ok";
      return (
        // Stored in order; the same problem may repeat, so its position is the key.
        <li key={i} className="grid gap-0.5">
          <span className="text-meta text-ink-muted">
            Reply {i + 1} · {last ? "the last reply" : "asked again"}
          </span>
          <span className="text-pretty">{problem}</span>
        </li>
      );
    })}
  </ol>
);

const loading = (
  <div aria-hidden="true" className="grid gap-3">
    <Skeleton className="h-3 w-3/5 rounded-sm" />
    <Skeleton className="h-5 w-2/5 rounded-sm" />
    <Skeleton className="h-16 rounded-md" />
    <Skeleton className="h-5 w-2/5 rounded-sm" />
    <Skeleton className="h-24 rounded-md" />
  </div>
);

export function CallBody({ run }: { run: string }) {
  const { cr, now } = useContext(TimelineContext);
  const detail = useCallDetail(cr, run);
  if (detail.isPending) return loading;
  if (detail.isError)
    return (
      <ErrorAlert
        title="This call didn't load"
        message={messageOf(detail.error)}
        onRetry={() => {
          void detail.refetch();
        }}
      >
        The rest of the Timeline still works.
      </ErrorAlert>
    );
  return loaded(detail.data, now);
}
