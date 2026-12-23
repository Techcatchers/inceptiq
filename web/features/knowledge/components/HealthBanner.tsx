// The health page's warning banner (DESIGN.md, Knowledge base): each resource that needs attention,
// with its stored reason's fixed words, and the one fix it keeps: change what's in scope. Sync now in
// the header is the live check.
import { count, connectHref, nounsOf } from "@/features/integrations/helpers";
import { sentence } from "@/features/integrations/reads";
import { Banner } from "@/ui/banner";
import { ButtonLink } from "@/ui/button";
import { hasProblem } from "../health";
import type { KbSource } from "../schemas";

export function HealthBanner({ source }: { source: KbSource }) {
  const c = source.connection;
  const problems = source.resources.filter(hasProblem);
  if (problems.length === 0) return null;
  const nouns = nounsOf(c.plugin_id);
  const verb = problems.length === 1 ? "needs" : "need";
  return (
    <Banner
      tone="warning"
      title={`${String(problems.length)} of ${count(source.resources.length, nouns)} ${verb} attention`}
      actions={
        <ButtonLink variant="secondary" href={connectHref(c.plugin_id, "scope")}>
          Change {nouns.many}
        </ButtonLink>
      }
    >
      <ul className="grid gap-1">
        {problems.map((r) => (
          <li key={r.ref}>
            <strong className="font-semibold">{r.name}:</strong>{" "}
            {sentence(
              r.missing ? "access to it was removed" : (r.error ?? r.reason ?? "it needs a look"),
            )}
          </li>
        ))}
      </ul>
    </Banner>
  );
}
