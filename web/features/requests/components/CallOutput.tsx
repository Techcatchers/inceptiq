// What a call returned, as stored, by its purpose: a frame's params, outputs and scenarios; Run 2's
// cases; each system's program, today and after lines, and draft as a diff; an evaluation order's
// scores and reasons; LOGIQ's reading and questions; the title. Any other output, or one whose shape
// moved, is a plain outline (call-outline), never a raw dump. Untrusted text: shown as text.
import type { ReactNode } from "react";
import type { z } from "zod";
import { PatchDiff } from "@/ui/patch-diff";
import { SourceLines } from "@/ui/source-lines";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import { OUTPUTS } from "../call-detail";
import { outline } from "./call-outline";
import { CallParams } from "./CallParams";

type Out<K extends keyof typeof OUTPUTS> = z.infer<(typeof OUTPUTS)[K]>;

const part = (title: string, children: ReactNode) => (
  <section key={title} className="grid gap-1.5">
    <h4 className="text-meta text-ink-muted font-medium">{title}</h4>
    {children}
  </section>
);

const lines = (items: string[]) => (
  <ul className="grid list-disc gap-1 pl-4.5">
    {items.map((t, i) => (
      // Stored in order; a line may repeat, so the index is the key.
      <li key={i} className="text-pretty">
        {t}
      </li>
    ))}
  </ul>
);

const caseList = (cases: { id: string; title: string }[]) => (
  <ul className="grid gap-1">
    {cases.map((c) => (
      <li key={c.id} className="flex gap-2">
        <code translate="no" className="text-mono shrink-0 font-mono">
          {c.id}
        </code>
        <span className="text-pretty">{c.title}</span>
      </li>
    ))}
  </ul>
);

const boxed = (children: ReactNode) => (
  <div className="ring-hairline overflow-hidden rounded-md ring-1">{children}</div>
);

const frame = (out: Out<"frame">) => [
  part("Params", <CallParams caption="The frame's params" params={out.params} />),
  part("Outputs", lines(out.outputs.map((o) => (o.unit ? `${o.name} (${o.unit})` : o.name)))),
  part("Scenarios", caseList(out.scenarios)),
];

function logic(out: Out<"logic">) {
  return out.logic.map((sys) => (
    <section key={sys.system} className="grid gap-3">
      <h4 className="font-medium">{sys.system}</h4>
      {part(
        "Program",
        boxed(
          <SourceLines
            system={sys.system}
            source={{
              label: "The to-be the sandbox ran",
              startLine: 1,
              text: sys.to_be.code,
              cited: [],
            }}
          />,
        ),
      )}
      {sys.today.length > 0 && part("Today", lines(sys.today.map((l) => l.text)))}
      {sys.after.length > 0 && part("After", lines(sys.after.map((l) => l.text)))}
      {sys.draft &&
        part(
          "Draft",
          sys.draft.kind === "code" ? (
            boxed(
              <PatchDiff label={`The draft for ${sys.draft.target_ref}`} patch={sys.draft.text} />,
            )
          ) : (
            <p className="bg-surface text-mono rounded-md px-3 py-2 font-mono">{sys.draft.text}</p>
          ),
        )}
      {sys.to_be.cites.length > 0 && part("Cites", lines(sys.to_be.cites.map((c) => c.ref)))}
    </section>
  ));
}

const evaluation = (out: Out<"evaluate">) => [
  ...out.systems.map((sys) =>
    part(
      sys.system,
      <Table caption={`Scores for ${sys.system}`} dense cols={["28%", "12%", "12%", "12%", "36%"]}>
        <THead>
          <Th>Section</Th>
          <Th num>A</Th>
          <Th num>B</Th>
          <Th>Pick</Th>
          <Th>Why</Th>
        </THead>
        <TBody>
          {sys.sections.map((s) => (
            <Tr key={s.section}>
              <Td label="Section">{s.section.replaceAll("_", " ")}</Td>
              <Td label="A" num>
                {s.a.score}
              </Td>
              <Td label="B" num>
                {s.b.score}
              </Td>
              <Td label="Pick">{s.pick}</Td>
              <Td label="Why" className="text-pretty">
                {[...s.a.reasons, ...s.b.reasons].join(" ")}
              </Td>
            </Tr>
          ))}
        </TBody>
      </Table>,
    ),
  ),
  part(`Overall: ${out.overall.pick}`, lines(out.overall.reasons)),
];

const read = (out: Out<"read">) => [
  out.understood && part("Understood", <p className="text-pretty">{out.understood}</p>),
  out.questions.length > 0 &&
    part("Questions", lines(out.questions.map((q) => `${q.label}: ${q.text}`))),
];

const RENDER: { [K in keyof typeof OUTPUTS]: (out: Out<K>) => ReactNode } = {
  frame,
  cases: (out) => part("Cases", caseList(out.scenarios)),
  logic,
  evaluate: evaluation,
  read,
  title: (out) => part("Title", <p>{out.title}</p>),
};

function parts(purpose: string | null, output: unknown): ReactNode {
  const key = Object.keys(OUTPUTS).find((k) => k === purpose) as keyof typeof OUTPUTS | undefined;
  const got = key && OUTPUTS[key].safeParse(output);
  if (key && got?.success) return (RENDER[key] as (out: unknown) => ReactNode)(got.data);
  return outline(output);
}

export function CallOutput({ purpose, output }: { purpose: string | null; output: unknown }) {
  return <>{parts(purpose, output)}</>;
}
