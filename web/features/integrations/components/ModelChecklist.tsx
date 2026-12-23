"use client";

// Anaplan's models by workspace, to tick for this project (approved OAuth delta, screen 3). The sandbox
// comes first, labelled "recommended"; a workspace's box ticks all of its models, and shows "some"
// when only part of it is picked. Jira's projects are grouped by site the same way, each with its key,
// and no site is recommended; a grouped code host's repos by project.
import type { Resource } from "../api";
import { connectReads, count, groupsBy, modelGroups } from "../helpers";
import { isTickets, projectKey, siteGroups } from "../tickets-helpers";
import { ProjectKey } from "./ProjectKey";

interface Props {
  plugin: string;
  resources: Resource[];
  picked: string[];
  all: boolean;
  onChange: (refs: string[], on: boolean) => void;
}

const BOX = "accent-accent size-4 shrink-0";

/** A model's name, a project's or a repo's: the catalog's `item.name`. */
function rowName(resource: Resource, key: string | null): string {
  const name = key ? resource.attrs[key] : null;
  return typeof name === "string" ? name : resource.name;
}

/** By site, by the catalog's `item.where` for code (a repo's project), or by workspace. */
function groupsOf(plugin: string, resources: Resource[]) {
  if (isTickets(plugin)) return siteGroups(resources);
  const reads = connectReads(plugin);
  if (reads.what === "code") return groupsBy(resources, reads.item.where, `Other ${reads.many}`);
  return modelGroups(resources);
}

/** A row's tag: a model's state ("active"), or a project's key. */
function rowTag(resource: Resource, tickets: boolean) {
  if (tickets) return <ProjectKey>{projectKey(resource.ref)}</ProjectKey>;
  const state = resource.attrs.active_state;
  if (typeof state !== "string") return null;
  return (
    <span className="text-tag text-ink-muted bg-surface-muted rounded-sm px-1.5 py-0.5 capitalize">
      {state.toLowerCase()}
    </span>
  );
}

function groupMeta(plugin: string, n: number, recommended: boolean): string {
  if (isTickets(plugin)) return `${String(n)} ${n === 1 ? "project" : "projects"}`;
  const reads = connectReads(plugin);
  if (reads.what === "code") return count(n, reads);
  return `${String(n)} ${n === 1 ? "model" : "models"} · ${recommended ? "recommended" : "not the sandbox"}`;
}

export function ModelChecklist({ plugin, resources, picked, all, onChange }: Props) {
  const tickets = isTickets(plugin);
  const groups = groupsOf(plugin, resources);
  const nameKey = connectReads(plugin).item.name;
  return (
    <div className="border-hairline border-y">
      {groups.map((group, i) => {
        const refs = group.models.map((m) => m.ref);
        const on = refs.filter((r) => all || picked.includes(r)).length;
        const id = `workspace-${String(i)}`;
        return (
          <div
            key={group.workspace}
            role="group"
            aria-labelledby={id}
            className="not-first:border-hairline not-first:border-t"
          >
            <div className="bg-surface border-hairline flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
              <label className="flex cursor-pointer items-center gap-3 font-semibold">
                <input
                  type="checkbox"
                  className={BOX}
                  checked={on === refs.length}
                  disabled={all}
                  aria-describedby={`${id}-meta`}
                  ref={(el) => {
                    if (el) el.indeterminate = on > 0 && on < refs.length;
                  }}
                  onChange={(event) => {
                    onChange(refs, event.target.checked);
                  }}
                />
                <span id={id}>{group.workspace}</span>
              </label>
              <span id={`${id}-meta`} className="text-meta text-ink-muted">
                {groupMeta(plugin, refs.length, group.recommended)}
              </span>
            </div>
            <ul>
              {group.models.map((model) => (
                <li
                  key={model.ref}
                  className="border-hairline flex items-center justify-between gap-3 py-2.5 pr-4 pl-8 not-first:border-t"
                >
                  <label className="flex cursor-pointer items-center gap-3">
                    <input
                      type="checkbox"
                      className={BOX}
                      checked={all || picked.includes(model.ref)}
                      disabled={all}
                      onChange={(event) => {
                        onChange([model.ref], event.target.checked);
                      }}
                    />
                    {rowName(model, nameKey)}
                  </label>
                  {rowTag(model, tickets)}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
