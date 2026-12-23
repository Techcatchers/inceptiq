"use client";

// Request a change (ADR 0015 §5; the component keeps its name):
// a secondary
// in the stage's action slot, and right of the Contract page's title. Shown only with `can_change`,
// never disabled: while it can't be used the banner or the stage says why. It opens Home's composer
// prefilled (`/?follows=<id>`); when the CR's project isn't the tab's, the press chooses it first, as
// the archived banner's link does. Full width at the touch height under 40rem.
import { useId } from "react";
import { useCurrentProject } from "@/features/profile/hooks";
import { ButtonLink } from "@/ui/button";
import type { Cr } from "../schemas";

export function ChangeThis({ cr }: { cr: Cr }) {
  const hint = useId();
  const { project, projects, select } = useCurrentProject();
  if (!cr.can_change) return null;
  const home = projects.find((p) => p.id === cr.project_id);
  const version =
    cr.contract_version === null ? "contract" : `contract v${String(cr.contract_version)}`;
  return (
    <>
      <span id={hint} className="sr-only">
        Starts a new request that changes {cr.id}&apos;s {version}. {cr.id} and its contract stay as
        they are.
      </span>
      <ButtonLink
        variant="secondary"
        href={`/?follows=${encodeURIComponent(cr.id)}`}
        aria-describedby={hint}
        className="max-sm:h-11 max-sm:w-full"
        onPress={() => {
          if (home && home.id !== project?.id) select(home);
        }}
      >
        Request a change
      </ButtonLink>
    </>
  );
}
