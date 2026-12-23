// The breadcrumb above a connect flow or a connection (approved): Integrations › comp-fy27 / github.
import { ChevronRight } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { NamespacePath } from "./NamespacePath";

export function IntegrationsCrumbs({
  projectName,
  plugin,
}: {
  projectName: string;
  plugin: string;
}) {
  return (
    <>
      <TextLink href="/integrations/" muted>
        Integrations
      </TextLink>
      <ChevronRight aria-hidden="true" className="text-ink-subtle size-3" />
      <NamespacePath project={projectName} plugin={plugin} className="text-ink" />
    </>
  );
}
