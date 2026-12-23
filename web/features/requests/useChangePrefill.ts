"use client";

// Change this's arrival on Home (ADR 0015 §5):
// `/?follows=CR-1042` reads that CR and seeds the composer once from its `change_prefill`: the text,
// its departments and people as mention chips (named from the CR's own mentions), and the link,
// which sends `follows` until it's removed. With no prefill (the CR can't be changed any more) the box
// opens empty, saying so. A refusal of the send (409, or 422 for another project's CR) shows the
// server's words with a link to the request it points at. The API decides; nothing here derives it.
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { ApiError, messageOf } from "@/lib/api/client";
import type { Chip } from "./components/DepartmentChips";
import { useCr } from "./hooks";
import type { Cr } from "./schemas";

export interface ChangeLink {
  cr: string;
  /** The signed version it changes, and when that closed (`change_prefill`). */
  version: number;
  closed_at: string;
}

export interface FollowRefusal {
  text: string;
  /** "Open CR-1061": the request the refusal points at, when there's one. */
  open: string | null;
}

/** The parent's text and mentions, for the composer; null with no prefill. */
function seedOf(parent: Cr): { text: string; chips: Chip[] } | null {
  const prefill = parent.change_prefill;
  if (!prefill) return null;
  const departments = parent.auto_route_departments
    .filter((d) => prefill.auto_route_departments.includes(d.id))
    .map((d): Chip => ({ id: d.id, name: d.name, kind: "department" }));
  const people = parent.auto_route_people
    .filter((p) => prefill.auto_route_people.includes(p.id))
    .map((p): Chip => ({ id: p.id, name: p.display_name, kind: "person" }));
  return { text: prefill.text, chips: [...departments, ...people] };
}

/** The CR a `not_followable` problem points at ("Open CR-1061"), from its body. */
function crOf(body: unknown): string | null {
  return body && typeof body === "object" && "cr" in body && typeof body.cr === "string"
    ? body.cr
    : null;
}

/** Why a send with `follows` was refused, by the problem's `type`: `not_followable` (409) in the
 * server's words with the CR to open, `unknown_parent` (422) for another project's CR; null for any
 * other failure (no connected system, a reused key), which SendFailed shows. Every `reason` reads
 * as the server words it, so none needs its own copy. */
function refusalOf(error: unknown): FollowRefusal | null {
  if (!(error instanceof ApiError)) return null;
  if (error.type === "unknown_parent") return { text: `${error.message}.`, open: null };
  if (error.type !== "not_followable") return null;
  return { text: `${error.message.replace(/\.$/, "")}.`, open: crOf(error.body) };
}

interface Seeded {
  parent: Cr;
  chips: Chip[];
  linked: boolean;
}

/** Why the box opened unlinked: the CR didn't load, or can't be changed any more. */
function missingOf(id: string, error: unknown, seeded: Seeded | null): FollowRefusal | null {
  if (error) return { text: `${id} didn't load: ${messageOf(error)}`, open: null };
  if (seeded && !seeded.parent.change_prefill)
    return { text: `${id} can't be changed now: open it to see why.`, open: id };
  return null;
}

/** What the composer takes: the link while it stays, the chips, and why a send was refused. */
export interface Follow {
  link: ChangeLink | null;
  onUnlink: () => void;
  chips: Chip[];
  refusal: FollowRefusal | null;
}

/** The link while it stays: the CR and its signed version. */
function linkOf(seeded: Seeded | null): ChangeLink | null {
  const prefill = seeded?.linked ? seeded.parent.change_prefill : null;
  if (!seeded || !prefill) return null;
  return { cr: seeded.parent.id, version: prefill.version, closed_at: prefill.closed_at };
}

export function useChangePrefill(seed: (text: string) => void) {
  const id = useSearchParams().get("follows") ?? "";
  const parent = useCr(id);
  const [seeded, setSeeded] = useState<Seeded | null>(null);
  // Seeded once per CR, while rendering, so the first paint already holds the text and chips.
  const data = parent.data;
  if (data && seeded?.parent.id !== data.id) {
    const from = seedOf(data);
    setSeeded({ parent: data, chips: from?.chips ?? [], linked: from !== null });
    if (from) seed(from.text);
  }
  const link = linkOf(seeded);
  return {
    /** Changes once the composer is seeded, so it remounts with the chips. */
    key: seeded ? `follows:${seeded.parent.id}` : "plain",
    /** `follows` for CrIn while the link stays. */
    follows: link?.cr ?? null,
    /** The composer's `follow`, given the send's error: a lineage refusal, or why it's unlinked. */
    follow: (error: unknown): Follow => ({
      link,
      onUnlink: () => {
        if (seeded) setSeeded({ ...seeded, linked: false });
      },
      chips: seeded?.chips ?? [],
      refusal:
        (link && refusalOf(error)) ??
        missingOf(id, id && parent.isError ? parent.error : null, seeded),
    }),
  };
}
