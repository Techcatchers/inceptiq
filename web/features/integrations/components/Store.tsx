"use client";

// The store: every integration and the roadmap, filterable by category. Non-admins see who to ask.
import { messageOf } from "@/lib/api/client";
import { ErrorAlert } from "@/ui/error-alert";
import { Lock } from "@/ui/icons";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { CATALOG, CATEGORIES, type Category } from "../catalog";
import type { useManifests } from "../hooks";
import { listed } from "../helpers";
import { CatalogTile } from "./CatalogTile";
import { StoreFilters } from "./StoreFilters";

interface Props {
  manifests: ReturnType<typeof useManifests>;
  filter: Category | "all";
  project: Project | null;
  /** The current project's connections. */
  connections: Connection[];
  isAdmin: boolean;
  /** Who non-admins ask, by name. */
  admins: string | null;
}

function counts(): Record<Category | "all", number> {
  const result = { all: CATALOG.length } as Record<Category | "all", number>;
  for (const c of CATEGORIES) result[c.id] = CATALOG.filter((e) => e.category === c.id).length;
  return result;
}

/** "GitHub and Anaplan connect today.", from the catalog. */
function today(): string {
  const names = CATALOG.filter((e) => e.arrival === "available").map((e) => e.name);
  return `${listed(names)} ${names.length === 1 ? "connects" : "connect"} today.`;
}

export function Store({ manifests, filter, project, connections, isAdmin, admins }: Props) {
  const shown = CATALOG.filter((e) => filter === "all" || e.category === filter);

  return (
    <section aria-labelledby="store-title" className="grid gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        <div className="grid max-w-[64ch] gap-0.5">
          <h2 id="store-title" className="text-title font-semibold">
            Store
          </h2>
          <p className="text-meta text-ink-muted">
            {today()} The rest arrive one at a time, in the order shown.
          </p>
        </div>
        <span aria-live="polite" className="text-meta text-ink-muted tabular-nums">
          Showing {shown.length} of {CATALOG.length}
        </span>
      </div>
      {!isAdmin && (
        <p className="flex items-start gap-2">
          <Lock aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          <span>
            Only admins connect. Ask {admins ?? "an admin"} to connect anything{" "}
            {project ? project.name : "your project"} needs.
          </span>
        </p>
      )}
      {manifests.isError ? (
        <ErrorAlert
          title="The store didn't load"
          message={messageOf(manifests.error)}
          onRetry={() => void manifests.refetch()}
        >
          What the project already uses, above, is unaffected.
        </ErrorAlert>
      ) : (
        <>
          <StoreFilters
            value={filter}
            counts={counts()}
            onChange={(next) => {
              // Next 16 keeps useSearchParams in sync with the native history API, so the pill checks
              // at once with no navigation. replaceState: a filter is a view, not a step for Back.
              const url = next === "all" ? "/integrations/" : `/integrations/?filter=${next}`;
              window.history.replaceState(null, "", url);
            }}
          />
          <ul className="gap-card-gap grid sm:grid-cols-2 xl:grid-cols-3">
            {shown.map((entry) => (
              <CatalogTile
                key={entry.id}
                entry={entry}
                manifest={manifests.data?.find((m) => m.id === entry.id)}
                project={project}
                connection={connections.find((c) => c.plugin_id === entry.id)}
                isAdmin={isAdmin}
              />
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
