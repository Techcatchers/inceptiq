"use client";

// What INCEPTIQ tried when it couldn't link a request (the approved impact-areas design):
// ruled definition rows (stacked under a 30rem card): the repos it searched, the request's words, the
// code's words the Linker kept, and each area LOGIQ looked at, with its state and Show the code, as
// an area row. The code opens under the rows, inside the same card.
import { useState, type ReactNode } from "react";
import { StateMark } from "@/ui/state-mark";
import { STATE_CELL, TEXT_CELL } from "../area-grid";
import { areaRows, codeTerms } from "../impact";
import type { Impact } from "../impact-schemas";
import { AreaCode } from "./AreaCode";
import { InkWords } from "./InkWords";
import { ShowTheCode } from "./ShowTheCode";
import { When } from "./When";

const tried = (label: string, children: ReactNode) => (
  <div className="border-hairline px-card-x grid grid-cols-[8rem_minmax(0,1fr)] gap-x-4 gap-y-0.5 border-t py-2.5 @max-[30rem]:grid-cols-1">
    <dt className="text-ink-muted">{label}</dt>
    <dd className="min-w-0 text-pretty">{children}</dd>
  </div>
);

/** Each repo searched: "kestrel-co/erpnext at a91f0c2 · explored 2 hours ago". */
function searched(impact: Impact): ReactNode {
  return (
    <>
      {impact.systems.map((s) => (
        <span key={s.object} className="block">
          <code translate="no" className="text-mono font-mono break-all">
            {s.object}
          </code>{" "}
          <span className="text-meta text-ink-muted">
            {s.commit && (
              <>
                at{" "}
                <code translate="no" className="font-mono">
                  {s.commit.slice(0, 7)}
                </code>
              </>
            )}
            {s.commit && s.synced_at && " · "}
            {s.synced_at && (
              <>
                explored <When at={s.synced_at} />
              </>
            )}
          </span>
        </span>
      ))}
    </>
  );
}

export function NotLinkedTried({ impact, crId }: { impact: Impact; crId: string }) {
  const [open, setOpen] = useState<number[]>([]);
  const rows = areaRows(impact);
  const toggle = (i: number) => {
    setOpen(open.includes(i) ? open.filter((x) => x !== i) : [...open, i]);
  };
  return (
    <>
      <dl>
        {tried("Searched", searched(impact))}
        {tried("Your words", <InkWords words={impact.link?.query_terms ?? []} />)}
        {tried("The code's words", <InkWords words={codeTerms(impact)} />)}
        {rows.length > 0 &&
          tried(
            "Looked at",
            <ul className="grid gap-2">
              {rows.map(({ area, files }, i) => (
                <li
                  key={area.n}
                  className="grid grid-cols-[minmax(0,1fr)_7.5rem] items-start gap-x-4 gap-y-1 @max-[30rem]:grid-cols-1"
                >
                  <span className={`font-medium ${TEXT_CELL}`}>{area.label}</span>
                  <StateMark kind={area.state} className={STATE_CELL} />
                  {files.length > 0 && (
                    <span className={TEXT_CELL}>
                      <ShowTheCode
                        label={area.label}
                        files={files}
                        controls={`looked-${String(i)}`}
                        open={open.includes(i)}
                        onToggle={() => {
                          toggle(i);
                        }}
                      />
                    </span>
                  )}
                </li>
              ))}
            </ul>,
          )}
      </dl>
      {rows.map(({ area, files }, i) =>
        files.length > 0 ? (
          <AreaCode
            key={area.n}
            id={`looked-${String(i)}`}
            files={files}
            impact={impact}
            crId={crId}
            hidden={!open.includes(i)}
          />
        ) : null,
      )}
    </>
  );
}
