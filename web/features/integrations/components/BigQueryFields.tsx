// BigQuery uses the deployment's application default credentials. The form identifies
// one billing project, dataset and location; no service-account key reaches the browser.
import type { RefObject } from "react";
import { CircleX } from "@/ui/icons";
import { Description, FieldError, Input, Label, TextField } from "@/ui/text-field";
import type { DbForm, Field } from "../database-helpers";
import { REFUSAL_ID } from "./RefusalBanner";

type Name = "project" | "dataset" | "location";

interface Props {
  form: DbForm;
  set: (patch: Partial<DbForm>) => void;
  inline: { field: Field; message: string } | null;
  flagged: Field[];
  readOnly: boolean;
  refs: Record<Name, RefObject<HTMLInputElement | null>>;
}

const LABELS: Record<Name, { label: string; hint: string }> = {
  project: { label: "GCP project", hint: "Runs and bills the read-only query jobs." },
  dataset: { label: "Dataset", hint: "Only this dataset is listed and read." },
  location: { label: "Location", hint: "For example US, EU or asia-south1." },
};

function field(name: Name, props: Props) {
  const error = props.inline?.field === name ? props.inline.message : null;
  const flagged = props.flagged.includes(name);
  const errorId = `db-${name}-error`;
  return (
    <TextField
      value={props.form[name]}
      onChange={(value) => {
        props.set({ [name]: value });
      }}
      name={name}
      isReadOnly={props.readOnly}
      isInvalid={Boolean(error) || flagged}
      className="grid min-w-0 gap-1"
    >
      <Label>{LABELS[name].label}</Label>
      <Input
        ref={props.refs[name]}
        mono
        autoComplete="off"
        spellCheck={false}
        translate="no"
        aria-errormessage={error ? errorId : flagged ? REFUSAL_ID : undefined}
        className="h-touch w-full min-w-0 min-[40rem]:h-9"
      />
      <Description className="text-meta text-ink-muted block">{LABELS[name].hint}</Description>
      {error && (
        <FieldError>
          <span id={errorId} role="alert" className="text-danger inline-flex items-start gap-1.5">
            <CircleX aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {error}
          </span>
        </FieldError>
      )}
    </TextField>
  );
}

export function BigQueryFields(props: Props) {
  return (
    <div className="grid items-start gap-4 sm:grid-cols-2">
      {field("project", props)}
      {field("dataset", props)}
      <div className="sm:max-w-[18rem]">{field("location", props)}</div>
    </div>
  );
}
