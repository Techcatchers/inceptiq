"use client";

// The two-run summary's facts: Runs (the chips) and Results
// (§3's tally from `matrix`, the close calls' questions linked to For you) on one 4.5rem label
// column, then the findings (TwoRunFindings). Every count is the API's.
import { crHref } from "@/features/requests/helpers";
import { AgreementMark } from "@/ui/agreement-mark";
import { TextLink } from "@/ui/link";
import { useSimulateView } from "../context";
import { andList } from "@/features/requests/question-words";
import { twoTally } from "../two-runs";
import { PairRunChips } from "./PairRunChips";
import { TwoRunFindings as Findings } from "./TwoRunFindings";

const ROW = "grid gap-x-3 gap-y-1 sm:grid-cols-[4.5rem_minmax(0,1fr)] sm:items-baseline";
const LABEL = "text-meta text-ink-muted font-medium";
export function PairRunFacts() {
  const { id, sim } = useSimulateView();
  return (
    <>
      <dl className="grid gap-2">
        <div className={ROW}>
          <dt className={LABEL}>Runs</dt>
          <dd>
            <PairRunChips sim={sim} />
          </dd>
        </div>
        <div className={ROW}>
          <dt className={LABEL}>Results</dt>
          <dd>
            <ul aria-label="Results" className="flex flex-wrap gap-x-4 gap-y-1">
              {twoTally(sim).map((t) => (
                <li key={t.mark}>
                  <AgreementMark agreement={t.mark}>
                    {t.label}
                    {t.asked.length > 0 && (
                      <>
                        {" · asked as "}
                        <TextLink href={crHref(id, "foryou")}>{andList(t.asked)}</TextLink>
                      </>
                    )}
                  </AgreementMark>
                </li>
              ))}
            </ul>
          </dd>
        </div>
      </dl>
      <Findings />
    </>
  );
}
