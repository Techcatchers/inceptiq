// A signature or formula as stored (DESIGN.md, Knowledge base's entry page): mono on surface, in a
// focusable region that scrolls sideways, so a long line never hides past the card's edge. Text,
// never HTML.
export function MonoBlock({ label, text }: { label: string; text: string }) {
  return (
    <pre
      tabIndex={0}
      role="region"
      aria-label={label}
      translate="no"
      className="bg-surface text-mono focus-visible:outline-accent overflow-x-auto rounded-md px-4 py-3 font-mono whitespace-pre outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
    >
      <code>{text}</code>
    </pre>
  );
}
