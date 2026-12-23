// "Changed in Jira, not re-read" under a project (ADR 0011 §5–6): an
// edit or a comment stored on a CR after its questions had closed, so LOGIQ didn't read it. The same
// words as the Conversation's mark, so nobody thinks INCEPTIQ re-read it. Never a button: Reopen is
// parked.
import { formatClock } from "@/lib/dates";
import { StatusLabel } from "@/ui/status-label";
import { TextLink } from "@/ui/link";
import { HttpsUrl } from "@/lib/navigate";
import { crHref } from "@/features/requests/helpers";

interface Props {
  /** The project's ref, for the heading's id. */
  id: string;
  stored: { key: string; cr_id?: string | null; at: string }[];
  /** The site's URL, for each issue's link; none (or not https): the key alone. */
  site: string | null;
  /** "Jira". */
  system: string;
}

export function StoredNotRead({ id, stored, site: url, system }: Props) {
  const site = url && HttpsUrl.safeParse(url).success ? url : null;
  const heading = `stored-${id.replace(/\W/g, "-")}`;
  return (
    <section
      aria-labelledby={heading}
      className="border-hairline col-span-2 col-start-2 grid gap-2 border-t border-dashed pt-3"
    >
      <h3 id={heading} className="text-meta font-semibold">
        Changed in {system}, not re-read
      </h3>
      <ul className="grid gap-2">
        {stored.map((s) => (
          <li key={s.key} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <p className="min-w-0">
              {site ? (
                <TextLink
                  external
                  href={`${site.replace(/\/+$/, "")}/browse/${encodeURIComponent(s.key)}`}
                  label={`${s.key} (opens in ${system})`}
                  className="font-mono"
                >
                  <span translate="no">{s.key}</span>
                </TextLink>
              ) : (
                <code translate="no">{s.key}</code>
              )}{" "}
              changed at <time dateTime={s.at}>{formatClock(s.at)}</time>.{" "}
              {s.cr_id ? (
                <>
                  Stored on{" "}
                  <TextLink
                    href={crHref(s.cr_id, "conversation")}
                    className="font-mono whitespace-nowrap"
                  >
                    <span translate="no">{s.cr_id}</span>
                  </TextLink>
                  , not
                </>
              ) : (
                "Stored, not"
              )}{" "}
              re-read: LOGIQ re-reads only while questions are open.
            </p>
            <StatusLabel tone="idle" className="text-meta">
              Not re-read
            </StatusLabel>
          </li>
        ))}
      </ul>
    </section>
  );
}
