// A Jira project's key as a mono tag beside its name ("Change requests REQ"): never translated.
export function ProjectKey({ children }: { children: string }) {
  return (
    <span
      translate="no"
      className="text-tag text-ink bg-surface-muted rounded-sm px-1.5 py-0.5 font-mono font-medium whitespace-nowrap"
    >
      {children}
    </span>
  );
}
