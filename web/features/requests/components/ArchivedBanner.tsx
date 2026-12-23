"use client";

// An archived request's page banner (DESIGN.md, The CR stage), under the tab bar at the `cr` measure:
// who archived it and when, that nothing runs or asks (its questions are paused, and no one can approve
// or sign), and who can bring it back: Unarchive, at the top, for its requester. It says where the
// request went: Archived in its own project. Lists follow the tab's project, and opening a request from
// another project never changes it, so when they differ the banner links to that project's Archived:
// the person's click chooses it (as Home's picker does), then Requests opens on Archived.
import { useCurrentProject } from "@/features/profile/hooks";
import { formatExact, formatRelative } from "@/lib/dates";
import { TextLink } from "@/ui/link";
import { Banner } from "@/ui/banner";
import { MEASURE } from "@/ui/page";
import { cn } from "@/ui/cn";
import { useMe } from "../hooks";
import type { Cr } from "../schemas";

export function ArchivedBanner({
  cr,
  archived,
}: {
  cr: Cr;
  archived: NonNullable<Cr["archived"]>;
}) {
  const me = useMe();
  const { project, projects, select } = useCurrentProject();
  const home = projects.find((p) => p.id === cr.project_id);
  const by = archived.by.id === me ? "you" : archived.by.display_name;
  return (
    <Banner tone="neutral" className={cn(MEASURE, "border-border-strong rounded-lg")}>
      <p>
        <strong className="font-semibold">
          Archived by {by},{" "}
          <time dateTime={archived.at} title={formatExact(archived.at)}>
            {formatRelative(archived.at)}
          </time>
          .
        </strong>{" "}
        Nothing runs or asks while it&apos;s archived: its questions are paused, and no one can
        approve or sign.{" "}
        {cr.can_unarchive
          ? "Unarchive, at the top, brings it back."
          : `Only ${cr.owner.display_name} can unarchive it.`}{" "}
        {home && (
          <>
            Moved to Archived in {home.name}.
            {home.id !== project?.id && (
              <>
                {" "}
                <TextLink
                  href="/requests/?list=archived"
                  onPress={() => {
                    select(home);
                  }}
                >
                  Open {home.name}&apos;s Archived
                </TextLink>
              </>
            )}
          </>
        )}
      </p>
    </Banner>
  );
}
