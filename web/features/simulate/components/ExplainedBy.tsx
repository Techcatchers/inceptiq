// What explains an inherited case's change (ADR 0015 §4, `explained_by`): decision labels as tags,
// the params by name as code, joined "D5, rate_bp and cap_cents".
import { DecisionTags } from "@/features/contract/components/DecisionTags";

const LABEL = /^D\d+[a-z]?$/;

export function ExplainedBy({ names }: { names: string[] }) {
  return (
    <span>
      {names.map((name, i) => (
        <span key={name}>
          {i > 0 && (i === names.length - 1 ? " and " : ", ")}
          {LABEL.test(name) ? (
            <DecisionTags labels={[name]} />
          ) : (
            <code translate="no" className="font-mono">
              {name}
            </code>
          )}
        </span>
      ))}
    </span>
  );
}
