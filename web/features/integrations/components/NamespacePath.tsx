// A project's namespace as a path (projects by name since ADR 0014): "Commission FY27 /",
// or "Commission FY27 / github" for one of its integrations. The project is its name, never its ID;
// the plugin is an ID, so it stays mono. The slash is quieter than the names.
export function NamespacePath({
  project,
  plugin,
  className,
}: {
  project: string;
  plugin?: string;
  className?: string;
}) {
  return (
    <span className={className}>
      {project}
      <span className="text-ink-subtle px-1">/</span>
      {plugin && (
        <span className="text-mono font-mono" translate="no">
          {plugin}
        </span>
      )}
    </span>
  );
}
