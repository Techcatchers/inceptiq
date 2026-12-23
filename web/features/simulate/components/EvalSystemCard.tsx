"use client";

// One system's scores: an article card, its icon, name (h4,
// the target of See both runs' scores) and roles, the verdict at the right ("Run 2 picked · scored
// 11.5 to 7, of 12"), then EvalTable. An open close call adds a footer: why the business decides,
// and Answer D3, to the CR's For you question.
import { AgreementMark } from "@/ui/agreement-mark";
import { ButtonLink } from "@/ui/button";
import { Card, CardFooter } from "@/ui/card";
import { Code, Database, Layers, type LucideIcon } from "@/ui/icons";
import { RoleChip } from "@/ui/role-chip";
import { useSimulateView } from "../context";
import { SECTIONS, type EvalSection, type Pick } from "../pick-schemas";
import type { System } from "../schemas";
import { answerHref, evalSystemId, isOpenCall, scoreLine, scored, systemMark } from "../two-runs";
import { EvalTable } from "./EvalTable";

const ICONS: Record<System["kind"], LucideIcon> = {
  code: Code,
  planning: Layers,
  database: Database,
};

/** The verdict's words: "Run 2 picked · scored 11.5 to 7, of 12", or the system mark's. */
function verdict(sim: ReturnType<typeof useSimulateView>["sim"], p: Pick) {
  const mark = systemMark(sim, p);
  const score = scored(sim) ? scoreLine(p) : null;
  if (isOpenCall(p) || p.run === null)
    return {
      mark: mark.mark,
      text: [mark.text, score && `scored ${score}`].filter(Boolean).join(" · "),
    };
  const lead =
    mark.mark === "agree"
      ? `Runs agree · Run ${String(p.run)} picked`
      : `Run ${String(p.run)} picked`;
  return { mark: mark.mark, text: [lead, score && `scored ${score}`].filter(Boolean).join(" · ") };
}

/** With no scores, the rows still show each run's work: the rubric's sections, unscored. */
const unscored = (drafted: boolean): EvalSection[] =>
  SECTIONS.filter((s) => s !== "draft" || drafted).map((section) => ({
    section,
    pick: "tie",
    order_flip: false,
    runs: {},
  }));

export function EvalSystemCard({ system, only }: { system: System; only: number }) {
  const { id, sim } = useSimulateView();
  const pick = sim.picks.find((p) => p.system === system.id);
  const Icon = ICONS[system.kind];
  const scores = scored(sim);
  const found = sim.evaluation?.systems.find((s) => s.system === system.id)?.sections ?? [];
  const drafted = sim.runs.some((r) => r.code.some((c) => c.system === system.id && c.draft));
  const sections = scores && found.length ? found : unscored(drafted);
  const v = pick ? verdict(sim, pick) : null;
  const heading = evalSystemId(system.id);
  const open = pick && isOpenCall(pick) ? pick.question : null;
  return (
    <article aria-labelledby={heading}>
      <Card>
        <div className="px-card-x pt-card-y flex flex-wrap items-center gap-x-3 gap-y-2 pb-3">
          <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
          <h4
            id={heading}
            tabIndex={-1}
            className="focus-visible:outline-accent max-tablet:scroll-mt-31 scroll-mt-19 rounded-sm font-semibold outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            {system.label}
          </h4>
          {system.roles.map((r) => (
            <RoleChip key={r} role={r} />
          ))}
          {v && (
            <span className="ml-auto">
              <AgreementMark agreement={v.mark}>{v.text}</AgreementMark>
            </span>
          )}
        </div>
        <EvalTable
          sim={sim}
          system={system}
          pick={pick}
          sections={sections}
          scored={scores}
          only={only}
        />
        {open && (
          <CardFooter>
            <span className="text-meta text-ink-muted max-w-[60ch]">
              Close on the sections that decide figures, and the figures differ: the business
              decides, not the evaluator.
            </span>
            <ButtonLink variant="secondary" href={answerHref(id, open)}>
              Answer {open.label}
            </ButtonLink>
          </CardFooter>
        )}
      </Card>
    </article>
  );
}
