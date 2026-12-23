// How much of a change (ADR 0016, the approved impact-areas design): code-counted facts
// only, from ImpactOut.size. Never a model's estimate, never a big number, and no figure computed
// here: each one is the server's, worded. A ledger on three fixed tracks, so every figure shares one
// right edge; under a 30rem card the detail drops under the label and figure. Until LOGIQ has read
// the code it says when the counts come, so they never shrink while someone looks.
import type { ReactNode } from "react";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Info } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { RiskLevel } from "@/ui/risk-level";
import { crHref, splitPath } from "../helpers";
import { count, sizedFiles, sizeLead } from "../impact";
import type { Impact, Size } from "../impact-schemas";
import type { Cr } from "../schemas";
import { InkWords } from "./InkWords";

const base = (path: string) => splitPath(path).base;

export const ledgerRow = (label: string, figure: number | undefined, children: ReactNode) => (
  <div className="border-hairline px-card-x grid grid-cols-[10rem_2.5rem_minmax(0,1fr)] items-baseline gap-x-4 gap-y-0.5 border-t py-2.5 @max-[30rem]:grid-cols-[minmax(0,1fr)_2.5rem]">
    <dt className="text-ink-muted">{label}</dt>
    <dd data-figure className="text-right font-medium tabular-nums">
      {figure}
    </dd>
    <dd className="text-ink-muted min-w-0 text-pretty @max-[30rem]:col-span-2">{children}</dd>
  </div>
);

function callSites(size: Size): ReactNode {
  const files = [...new Set(size.call_site_files)].map(base);
  const [one] = files;
  if (size.call_sites === 0) return "Nothing outside these functions calls them";
  if (files.length === 1 && one)
    return (
      <>
        {size.call_sites === 2 ? "Both in " : size.call_sites === 1 ? "In " : "All in "}
        <InkWords words={[one]} mono />
      </>
    );
  return (
    <>
      In <InkWords words={files} and mono />
    </>
  );
}

function untested(size: Size, impact: Impact): ReactNode {
  if (size.untested_files > 0) return <InkWords words={size.untested_paths.map(base)} and mono />;
  const files = sizedFiles(impact);
  // A null `test_files` wasn't measured: never counted as having a test, nor as untested.
  if (files.some((f) => f.test_files === null))
    return files.length === 1 ? "Not measured" : "Not measured for some files";
  const [one, ...more] = files;
  if (!one || more.length > 0 || !one.test_files) return "Every file has a test file";
  return (
    <>
      <InkWords words={[base(one.path)]} mono /> has {count(one.test_files.length, "test file")}
    </>
  );
}

function owners(size: Size, crId: string): ReactNode {
  const known = size.owners_known.map((o) => o.name);
  const who = <TextLink href={crHref(crId, "foryou")}>Who is this?</TextLink>;
  if (size.owners_unknown === 0) return <InkWords words={known} and />;
  const unknown = count(size.owners_unknown, "author");
  return known.length === 0 ? (
    <>
      {unknown}, not in the profile · {who}
    </>
  ) : (
    <>
      <InkWords words={known} and />, and {unknown} not in the profile · {who}
    </>
  );
}

function shas(size: Size) {
  const list = Object.values(size.commits).map((sha) => sha.slice(0, 7));
  return (
    <>
      {list.map((sha, i) => (
        <span key={sha}>
          {i > 0 && (i === list.length - 1 ? " and " : ", ")}
          <code translate="no" className="font-mono">
            {sha}
          </code>
        </span>
      ))}
    </>
  );
}

export function SizeCard({
  impact,
  risk,
  crId,
}: {
  impact: Impact;
  risk: Cr["risk"] | null;
  crId: string;
}) {
  const { size } = impact;
  const files = sizedFiles(impact).map((f) => base(f.path));
  return (
    <Card className="@container">
      <CardHeader>
        <CardTitle className="flex-[1_1_12rem]">How much of a change</CardTitle>
        {size && (
          <span className="text-meta text-ink-muted">Counted from the code at {shas(size)}</span>
        )}
      </CardHeader>
      {!size ? (
        <CardBody>
          <p className="text-meta text-ink-muted max-w-[62ch]">
            Counted once LOGIQ has read the code, so the numbers never shrink while you look.
          </p>
        </CardBody>
      ) : (
        <>
          <CardBody>
            <p className="max-w-[62ch] text-pretty">{sizeLead(size)}</p>
          </CardBody>
          <dl>
            {ledgerRow(
              "Files",
              size.files,
              files.length === size.files && <InkWords words={files} and mono />,
            )}
            {ledgerRow(
              "Functions",
              size.functions,
              size.functions_unread > 0
                ? `LOGIQ expects these to change, and ${String(size.functions_unread)} ${size.functions_unread === 1 ? "is" : "are"} ranked but not read`
                : "LOGIQ expects these to change",
            )}
            {ledgerRow("Call sites", size.call_sites, callSites(size))}
            {ledgerRow("Files without tests", size.untested_files, untested(size, impact))}
            {ledgerRow("Owners", size.owners, owners(size, crId))}
            {ledgerRow(
              "Risk",
              undefined,
              <>
                <RiskLevel risk={risk} className="inline-flex align-baseline" /> · from the risk
                rubric, which reads these counts ·{" "}
                <TextLink href={crHref(crId, "risk")}>Risk</TextLink>
              </>,
            )}
          </dl>
          <CardFooter className="text-meta text-ink-muted flex-nowrap items-start justify-start gap-x-2">
            <Info aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
            <span className="min-w-0">
              Every count is from the index. No model estimates the size.
            </span>
          </CardFooter>
        </>
      )}
    </Card>
  );
}
