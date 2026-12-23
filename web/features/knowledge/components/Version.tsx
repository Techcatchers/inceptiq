// A stored version as text: a commit's first 7 in mono (the full SHA on hover), or a planning
// revision's time ("revision 14 Nov 09:39", exact on hover). `named` leads it: "erpnext at 0993447".
import { formatDayTime, formatExact } from "@/lib/dates";
import { isTime, shortVersion } from "../helpers";

export function Version({ version, named }: { version: string; named?: string }) {
  if (isTime(version))
    return (
      <>
        {named && <>{named} at </>}revision{" "}
        <time dateTime={version} title={formatExact(version)}>
          {formatDayTime(version)}
        </time>
      </>
    );
  return (
    <>
      {named && (
        <>
          <code translate="no" className="text-mono font-mono">
            {named}
          </code>{" "}
        </>
      )}
      at{" "}
      <code translate="no" className="text-mono font-mono" title={version}>
        {shortVersion(version)}
      </code>
    </>
  );
}
