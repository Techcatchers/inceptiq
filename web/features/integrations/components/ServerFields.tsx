// A database server's fields (approved database-connect design): host and port on one row, database
// and user on the next, then the password. Names are code: mono, never translated, no autocomplete or
// spellcheck. The password is write-only. A field's own error shows under it; a banner's refusal marks
// the fields it names and points them at it.
import type { RefObject } from "react";
import { CircleX } from "@/ui/icons";
import { Description, FieldError, Input, Label, TextField } from "@/ui/text-field";
import type { DbForm, Field } from "../database-helpers";
import { REFUSAL_ID } from "./RefusalBanner";

type Server = "host" | "port" | "database" | "user" | "password";

interface FieldState {
  /** The message under one field, client-side or the server's `invalid_field`. */
  inline: { field: Field; message: string } | null;
  /** The fields a banner's refusal names. */
  flagged: Field[];
}

interface Props {
  form: DbForm;
  set: (patch: Partial<DbForm>) => void;
  state: FieldState;
  readOnly: boolean;
  refs: Record<Server, RefObject<HTMLInputElement | null>>;
  /** Editing: the stored password is kept when this is blank, unless the host or port changed. */
  keepPassword: boolean;
  edit: boolean;
}

const CODE = { autoComplete: "off", spellCheck: false, translate: "no" } as const;

function serverField({
  name,
  label,
  hint,
  props,
  type,
}: {
  name: Server;
  label: string;
  hint?: string;
  props: Props;
  type?: "password";
}) {
  const { form, set, state, readOnly, refs } = props;
  const inline = state.inline?.field === name ? state.inline.message : null;
  const flagged = state.flagged.includes(name);
  const errorId = `db-${name}-error`;
  const placeholder =
    name === "password" && props.keepPassword
      ? "Leave blank to keep the stored password"
      : undefined;
  return (
    <TextField
      value={form[name]}
      onChange={(value) => {
        set({ [name]: value });
      }}
      name={name}
      isReadOnly={readOnly}
      isInvalid={Boolean(inline) || flagged}
      type={type}
      className="grid min-w-0 gap-1"
    >
      <Label>{label}</Label>
      <Input
        ref={refs[name]}
        mono={name !== "password"}
        placeholder={placeholder}
        aria-errormessage={inline ? errorId : flagged ? REFUSAL_ID : undefined}
        {...(name === "password" ? { autoComplete: "new-password" } : CODE)}
        {...(name === "port" && { inputMode: "numeric" as const })}
        className="h-touch w-full min-w-0 min-[40rem]:h-9"
      />
      {hint && <Description className="text-meta text-ink-muted block">{hint}</Description>}
      {inline && (
        <FieldError>
          <span
            id={errorId}
            role="alert"
            className="text-danger text-body inline-flex items-start gap-1.5"
          >
            <CircleX aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {inline}
          </span>
        </FieldError>
      )}
    </TextField>
  );
}

export function ServerFields(props: Props) {
  const { keepPassword, edit } = props;
  const passwordHint = keepPassword
    ? "Stored · never shown again. Type a new one only to change it."
    : edit
      ? "Type the password again: it isn't sent to a new host."
      : "Stored for this connection and never shown again.";
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-[minmax(0,1fr)_8rem] items-start gap-x-4 gap-y-1">
        {serverField({
          name: "host",
          label: "Host",
          hint: "A name or an IP address, as the database is reached from outside.",
          props,
        })}
        {serverField({ name: "port", label: "Port", props })}
      </div>
      <div className="grid items-start gap-4 sm:grid-cols-2">
        {serverField({ name: "database", label: "Database", props })}
        {serverField({ name: "user", label: "User", props })}
      </div>
      <div className="max-w-[28rem]">
        {serverField({
          name: "password",
          label: "Password",
          type: "password",
          hint: passwordHint,
          props,
        })}
      </div>
    </div>
  );
}
