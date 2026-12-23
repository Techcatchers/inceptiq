// One field of the token form (ADR 0019 §11): where the token reads is code (mono, never translated,
// no autocomplete or spellcheck); the token itself is a password field, write-only. Its own error
// shows under it and the input points at it.
import type { RefObject } from "react";
import { CircleX } from "@/ui/icons";
import { Description, FieldError, Input, Label, TextField } from "@/ui/text-field";

interface Props {
  name: "account" | "secret";
  copy: { label: string; hint: string };
  value: string;
  onChange: (value: string) => void;
  error: string | null;
  readOnly: boolean;
  inputRef: RefObject<HTMLInputElement | null>;
}

export function TokenField({ name, copy, value, onChange, error, readOnly, inputRef }: Props) {
  const secret = name === "secret";
  const errorId = `token-${name}-error`;
  return (
    <TextField
      value={value}
      onChange={onChange}
      name={name}
      type={secret ? "password" : undefined}
      isReadOnly={readOnly}
      isInvalid={Boolean(error)}
      className="grid min-w-0 gap-1"
    >
      <Label>{copy.label}</Label>
      <Input
        ref={inputRef}
        mono={!secret}
        aria-errormessage={error ? errorId : undefined}
        {...(secret
          ? { autoComplete: "new-password" }
          : { autoComplete: "off", spellCheck: false, translate: "no" as const })}
        className="h-touch w-full min-w-0 min-[40rem]:h-9"
      />
      <Description className="text-meta text-ink-muted block">{copy.hint}</Description>
      {error && (
        <FieldError>
          <span
            id={errorId}
            role="alert"
            className="text-danger text-body inline-flex items-start gap-1.5"
          >
            <CircleX aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {error}
          </span>
        </FieldError>
      )}
    </TextField>
  );
}
