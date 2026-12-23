"use client";

// The database's credentials form (approved database-connect design, ADR 0013 §2): the body and footer
// of the card it sits in, the connect step's or the connection details'. Saving is the test: the
// button says "Testing…" and the fields go read-only while the server connects, signs in and checks
// the user can only read. A refusal keeps everything typed, the password included, and says why in
// our words: a banner that takes focus, or inline under the field or the file it's about.
// `edit`: the engine is fixed and shown as text, and a blank password keeps the stored one unless the
// host or port changed.
import { Banner } from "@/ui/banner";
import { Button, ButtonLink } from "@/ui/button";
import { CardBody, CardFooter } from "@/ui/card";
import { Users } from "@/ui/icons";
import { ToggleGroup } from "@/ui/toggle-group";
import type { Connection, Credentials } from "../api";
import { useCredentialsForm } from "../credentials-form-state";
import {
  ENGINES,
  caKept,
  engineWords,
  passwordRequired,
  withEngine,
  type DbForm,
  type Engine,
} from "../database-helpers";
import { connectReads } from "../helpers";
import { failureCopy } from "../database-refusals";
import { RefusalBanner } from "./RefusalBanner";
import { ScriptBlock } from "./ScriptBlock";
import { ServerFields } from "./ServerFields";
import { SqliteDrop } from "./SqliteDrop";
import { TlsChoice } from "./TlsChoice";
import { BigQueryFields } from "./BigQueryFields";

interface Props {
  projectId: string;
  pluginId: string;
  projectName: string;
  /** Editing: the form as stored, and what the API says of it. Absent: a first connect. */
  edit?: { initial: DbForm; credentials: Credentials; onCancel: () => void };
  onSaved: (connection: Connection) => void;
}

function intro({
  pluginId,
  projectName,
  form,
}: {
  pluginId: string;
  projectName: string;
  form: DbForm;
}) {
  const sqlite = form.engine === "sqlite";
  const bigquery = form.engine === "bigquery";
  // A file has no user: the read-only user's line and its script are for a server.
  const lines = connectReads(pluginId)
    .grants.slice(0, sqlite ? 1 : undefined)
    .map((line, index) =>
      bigquery && index === 1
        ? {
            ...line,
            text: "Use a deployment identity with BigQuery Data Viewer on the dataset and BigQuery Job User on the project.",
          }
        : line,
    );
  return (
    <>
      <ul className="grid gap-2">
        {lines.map(({ icon: Icon, text }) => (
          <li key={text} className="flex items-start gap-2">
            <Icon aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
            {text}
          </li>
        ))}
        <li className="flex items-start gap-2">
          <Users aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          <span>Everyone in {projectName} uses this connection.</span>
        </li>
      </ul>
      {!sqlite && !bigquery && <ScriptBlock engine={form.engine} database={form.database} />}
    </>
  );
}

function engineField({
  engine,
  stored,
  onSelect,
  disabled,
}: {
  engine: Engine;
  stored: Credentials | null;
  onSelect: (engine: Engine) => void;
  disabled: boolean;
}) {
  const fixed = stored && engineWords(stored);
  return (
    <div className="grid justify-items-start gap-1.5">
      <span className="font-medium">Engine</span>
      {fixed ? (
        <p>
          {fixed.name}
          {fixed.note && <span className="text-ink-muted"> ({fixed.note})</span>}. For another
          engine, disconnect and connect again.
        </p>
      ) : (
        <>
          <ToggleGroup
            label="Engine"
            items={ENGINES}
            selected={engine}
            onSelect={onSelect}
            fill
            disabled={disabled}
            describedBy="db-engine-hint"
          />
          <p id="db-engine-hint" className="text-meta text-ink-muted">
            MariaDB connects as MySQL. SQLite is a file. BigQuery uses this deployment&apos;s Google
            Cloud identity.
          </p>
        </>
      )}
    </div>
  );
}

function footerLine({
  testing,
  engine,
  edit,
}: {
  testing: boolean;
  engine: Engine;
  edit: boolean;
}) {
  if (testing) {
    if (engine === "sqlite") return "Checking the file…";
    if (engine === "bigquery") {
      return "Connecting with the deployment identity and checking the dataset. Up to 30 s.";
    }
    return "Connecting, signing in and checking the user can only read. Up to 15 s.";
  }
  if (edit) return "Saving tests it again. Leave the password blank to keep it.";
  return "Nothing is stored until the test passes.";
}

type State = ReturnType<typeof useCredentialsForm>;

const caError = (state: State) => (state.inline?.field === "ca" ? state.inline : null);

function alternateFields(state: State, edit: Props["edit"]) {
  const { form, set, testing, fieldRef } = state;
  if (form.engine === "sqlite") {
    return (
      <SqliteDrop
        file={form.file}
        stored={edit?.credentials.file ?? null}
        onFile={(file) => {
          set({ file });
        }}
        error={state.fileError}
        disabled={testing}
        errorRef={fieldRef.file}
      />
    );
  }
  if (form.engine === "bigquery") {
    return (
      <BigQueryFields
        form={form}
        set={set}
        inline={state.inline}
        flagged={state.refusal?.fields ?? []}
        readOnly={testing}
        refs={fieldRef}
      />
    );
  }
  return null;
}

/** The server's fields and encryption, or an engine's alternate fields. */
function fields(state: State, { edit, initial }: { edit: Props["edit"]; initial: DbForm | null }) {
  const alternate = alternateFields(state, edit);
  if (alternate) return alternate;
  const { form, set, testing, fieldRef } = state;
  const caInline = caError(state);
  return (
    <>
      <ServerFields
        form={form}
        set={set}
        state={{ inline: caInline ? null : state.inline, flagged: state.refusal?.fields ?? [] }}
        readOnly={testing}
        refs={fieldRef}
        keepPassword={Boolean(edit) && !passwordRequired(form, initial)}
        edit={Boolean(edit)}
      />
      <TlsChoice
        tls={form.tls}
        ca={form.ca}
        onTls={(tls) => {
          set({ tls });
        }}
        onCa={(ca) => {
          set({ ca });
        }}
        disabled={testing}
        stored={caKept(form, initial, Boolean(edit?.credentials.ca_set))}
        error={caInline ? caInline.message : null}
        caRef={fieldRef.ca}
      />
    </>
  );
}

function footer(state: State, edit: Props["edit"]) {
  return (
    <CardFooter>
      <p className="text-meta text-ink-muted" role="status">
        {footerLine({
          testing: state.testing,
          engine: state.form.engine,
          edit: Boolean(edit),
        })}
      </p>
      <span className="flex flex-wrap items-center justify-end gap-2">
        {edit ? (
          <Button variant="secondary" onPress={edit.onCancel}>
            Cancel
          </Button>
        ) : (
          <ButtonLink variant="ghost" href="/integrations/">
            Cancel
          </ButtonLink>
        )}
        <Button type="submit" variant="primary" isPending={state.testing}>
          {state.testing ? "Testing…" : "Test and save"}
        </Button>
      </span>
    </CardFooter>
  );
}

export function CredentialsForm({ projectId, pluginId, projectName, edit, onSaved }: Props) {
  const initial = edit?.initial ?? null;
  const state = useCredentialsForm({ projectId, pluginId, initial, onSaved });
  const { form, set, testing, refusal, other, sent, bannerRef } = state;
  return (
    <form onSubmit={state.submit} noValidate className="contents">
      <CardBody className="gap-5">
        {!edit && intro({ pluginId, projectName, form })}
        {engineField({
          engine: form.engine,
          stored: edit?.credentials ?? null,
          onSelect: (id) => {
            set(withEngine(form, id));
          },
          disabled: testing,
        })}
        <div className="border-hairline grid gap-5 border-t pt-5">
          {fields(state, { edit, initial })}
        </div>
        {refusal && (
          <RefusalBanner
            ref={bannerRef}
            refusal={refusal}
            engine={sent?.engine ?? form.engine}
            database={sent?.database ?? form.database}
          />
        )}
        {other && (
          <Banner
            tone="danger"
            title="The details weren't saved"
            focusRef={bannerRef}
            tabIndex={-1}
          >
            <p>{failureCopy(other)}</p>
          </Banner>
        )}
      </CardBody>
      {footer(state, edit)}
    </form>
  );
}
