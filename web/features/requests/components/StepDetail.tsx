// An admin's open step: each model's calls, time, tokens and estimated cost,
// then the calls on the step's own clock. A model's time is the wall time it was busy, so calls side
// by side count once. A step whose calls weren't timed one by one shows its total alone and draws no
// call: its stored ends are the job's, not the calls'.
import { formatCount, formatMicroUsd } from "@/lib/numbers";
import { cn } from "@/ui/cn";
import { Info } from "@/ui/icons";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import { drawable, stepLabel, type StepModel, type TimelineStep } from "../steps";
import { CallsList } from "./CallsList";
import { Duration } from "./Duration";

const plural = (n: number, one: string, many: string) =>
  `${formatCount(n)} ${n === 1 ? one : many}`;

function callsWords(m: StepModel) {
  const parts = [plural(m.calls, "call", "calls")];
  if (m.refused) parts.push(`${formatCount(m.refused)} refused`);
  if (m.failed) parts.push(`${formatCount(m.failed)} failed`);
  return parts.join(" · ");
}

// Under 40rem a model is two lines: its alias and cost, then its calls, time and tokens in meta.
const REST = "max-sm:order-2 max-sm:text-ink-muted";

function models(step: TimelineStep, estimate: boolean) {
  const cost = estimate ? "Est. cost" : "Cost";
  return (
    <Table
      caption={`Models for ${stepLabel(step)}`}
      stack="compact"
      dense
      cols={["18%", "30%", "13%", "13%", "13%", "13%"]}
    >
      <THead>
        <Th>Model</Th>
        <Th num>Calls</Th>
        <Th num>Time</Th>
        <Th num>Tokens in</Th>
        <Th num>Tokens out</Th>
        <Th num>{cost}</Th>
      </THead>
      <TBody>
        {(step.models ?? []).map((m) => (
          <Tr key={m.alias}>
            <Td className="max-sm:grow max-sm:basis-[calc(100%-6rem)]">
              <code translate="no" className="font-mono">
                {m.alias}
              </code>
            </Td>
            <Td num className={cn("whitespace-normal", REST)}>
              {callsWords(m)}
            </Td>
            <Td num className={REST}>
              {m.seconds === null ? (
                <span className="text-ink-muted">not recorded</span>
              ) : (
                <Duration seconds={m.seconds} />
              )}
            </Td>
            <Td num label="in" className={REST}>
              {formatCount(m.tokens_in)}
            </Td>
            <Td num label="out" className={REST}>
              {formatCount(m.tokens_out)}
            </Td>
            <Td num className="max-sm:order-1 max-sm:text-right">
              {formatMicroUsd(m.cost_microusd)}
            </Td>
          </Tr>
        ))}
      </TBody>
    </Table>
  );
}

export function StepDetail({ step, estimate }: { step: TimelineStep; estimate: boolean }) {
  return (
    <div className="mt-2 grid gap-3">
      {models(step, estimate)}
      {drawable(step) ? (
        <CallsList step={step} />
      ) : (
        <p className="text-meta text-ink-muted flex max-w-[66ch] items-start gap-1.5 text-pretty">
          <Info aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
          <span>
            Each call&apos;s own end wasn&apos;t recorded for this step, so only its total time
            shows: <Duration seconds={step.seconds ?? 0} />, from its first call to its last.
          </span>
        </p>
      )}
    </div>
  );
}
