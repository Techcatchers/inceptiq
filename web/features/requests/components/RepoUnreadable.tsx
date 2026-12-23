"use client";

// The approved "Repo unreadable" banner, in the CR's header: a repo's sync failed or INCEPTIQ lost
// access to it, so Impact shows only what was readable and the risk is raised one step (ADR 0007 §2).
// Reads the Impact tab's own query; says nothing while it loads or if it failed.
import { Banner } from "@/ui/banner";
import { useImpact } from "../hooks";
import { unreadable } from "../impact";

export function RepoUnreadable({ id }: { id: string }) {
  const impact = useImpact(id);
  const missing = impact.data ? unreadable(impact.data) : [];
  if (missing.length === 0) return null;
  return (
    <Banner
      tone="warning"
      title={
        <>
          <code translate="no" className="font-mono">
            {missing.map((s) => s.object).join(", ")}
          </code>{" "}
          can&apos;t be read right now
        </>
      }
    >
      <p>Impact shows what was readable. Risk is raised one step and stays provisional.</p>
    </Banner>
  );
}
