"use client";

// Try your own's form state: the title and kind Keep stores, each field's text (a copy's values, cents
// as an amount), and Run in the sandbox: each field parsed by its type, the first error focused, then
// every run's code on the record.
import { useState } from "react";
import type { Tried, TryCopy } from "./context";
import { useSimulateView } from "./context";
import { formFields, inputOf, recordOf } from "./try-record";
import { useTryRecord } from "./hooks";
import type { Scenario } from "./schemas";

export function useTryForm({
  copy,
  onRan,
}: {
  copy: TryCopy | null;
  onRan: (tried: Omit<Tried, "n">) => void;
}) {
  const { id, sim } = useSimulateView();
  const run = useTryRecord(id);
  const fields = formFields(sim.record_schema?.fields ?? []);
  const [title, setTitle] = useState(copy ? `A copy of ${copy.id}` : "Your record");
  const [kind, setKind] = useState<Scenario["kind"]>("normal");
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(fields.map((f) => [f.name, inputOf(f, copy?.record[f.name])])),
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  return {
    fields,
    title,
    setTitle,
    kind,
    setKind,
    values,
    errors,
    run,
    set: (name: string, value: string) => {
      setValues((now) => ({ ...now, [name]: value }));
    },
    submit: () => {
      const parsed = recordOf(fields, values);
      setErrors(parsed.errors);
      const first = fields.find((f) => parsed.errors[f.name]);
      if (first) {
        document.getElementById(`try-${first.name}`)?.focus();
        return;
      }
      const name = title.trim() || "Your record";
      run.mutate(parsed.record, {
        onSuccess: (out) => {
          onRan({
            title: name,
            kind,
            record: parsed.record,
            cells: out.cells,
            simulationId: out.simulation_id,
          });
        },
      });
    },
  };
}
