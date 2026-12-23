"use client";

// The credentials form's state (ADR 0013 §2): what's typed, what the last save said, and where focus
// goes after it. Nothing typed is ever cleared by a refusal, the password included. The password
// never leaves this component's state except in the request itself: the save takes no mutation
// variables (they'd sit in the query cache), and what's kept of a sent form has no secret or file.
import { useEffect, useRef, useState, type SubmitEvent } from "react";
import type { Connection } from "./api";
import { isTooBig, problemOf } from "./database-api";
import {
  EMPTY_FORM,
  MAX_FILE_BYTES,
  missingField,
  requestOf,
  tooBig,
  type DbForm,
  type Field,
  type Words,
} from "./database-helpers";
import { useSaveCredentials } from "./database-hooks";
import { refusalCopy, type Refusal } from "./database-refusals";

type Inline = { field: Field; message: string } | null;
/** A sent form as kept for the refusal's words: no password, no file, only its size. */
type Sent = DbForm & { fileSize: number | null };

/** What a failed save says: a refusal in our words, a file's (inline), or another error. */
function outcome(error: unknown, sent: Sent | null) {
  const none = { banner: null, field: null, file: null, other: null };
  if (!error || !sent) return none;
  if (isTooBig(error)) return { ...none, file: tooBig(sent.fileSize ?? MAX_FILE_BYTES + 1) };
  const problem = problemOf(error);
  if (!problem) return { ...none, other: error };
  const refusal: Refusal = refusalCopy(problem, sent);
  if (refusal.at === "file") return { ...none, file: refusal.body };
  if (refusal.at === "banner") return { ...none, banner: refusal };
  const field = refusal.fields[0];
  const message = refusal.body.map((p) => (typeof p === "string" ? p : p.code)).join("");
  return { ...none, field: field ? { field, message } : null };
}

const kept = (form: DbForm): Sent => ({
  ...form,
  password: "",
  file: null,
  fileSize: form.file?.size ?? null,
});

function useFieldRefs() {
  return {
    host: useRef<HTMLInputElement>(null),
    port: useRef<HTMLInputElement>(null),
    database: useRef<HTMLInputElement>(null),
    user: useRef<HTMLInputElement>(null),
    password: useRef<HTMLInputElement>(null),
    ca: useRef<HTMLTextAreaElement>(null),
    /** The file's error line: the hidden input can't show focus. */
    file: useRef<HTMLParagraphElement>(null),
    project: useRef<HTMLInputElement>(null),
    dataset: useRef<HTMLInputElement>(null),
    location: useRef<HTMLInputElement>(null),
  };
}

export function useCredentialsForm({
  projectId,
  pluginId,
  initial,
  onSaved,
}: {
  projectId: string;
  pluginId: string;
  initial: DbForm | null;
  onSaved: (connection: Connection) => void;
}) {
  const [form, setForm] = useState<DbForm>(initial ?? EMPTY_FORM);
  /** A client-side check (an empty field, a file over 20 MB), new on each submit. */
  const [check, setCheck] = useState<{ inline: Inline; file: Words | null } | null>(null);
  const [sent, setSent] = useState<Sent | null>(null);
  // The form to send, read by the save's own closure: never mutation variables.
  const outgoing = useRef<DbForm | null>(null);
  const save = useSaveCredentials(projectId, pluginId, () =>
    outgoing.current ? requestOf(outgoing.current) : null,
  );
  const said = outcome(save.error, sent);
  const inline = check?.inline ?? said.field;
  const fileError = check?.file ?? said.file;
  const bannerRef = useRef<HTMLDivElement>(null);
  const fieldRef = useFieldRefs();
  const fileLine = inline?.field === "file" ? [inline.message] : fileError;

  // After a check or a failed save, focus goes to what says why: the banner, the field, or the
  // file's error line, once they're rendered.
  useEffect(() => {
    if (said.banner || said.other) bannerRef.current?.focus();
    else if (inline && inline.field !== "file") fieldRef[inline.field].current?.focus();
    else if (fileLine) fieldRef.file.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per check or failed save
  }, [check, save.error]);

  const set = (patch: Partial<DbForm>) => {
    setForm((f) => ({ ...f, ...patch }));
    if (check) setCheck(null);
  };

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (save.isPending) return;
    const missing = missingField(form, initial);
    const big = form.engine === "sqlite" && form.file && form.file.size > MAX_FILE_BYTES;
    if (missing || big) {
      save.reset();
      setCheck(
        big && form.file
          ? { inline: null, file: tooBig(form.file.size) }
          : { inline: missing, file: null },
      );
      return;
    }
    setCheck(null);
    setSent(kept(form));
    outgoing.current = form;
    save.mutate(undefined, {
      onSuccess: onSaved,
      onSettled: () => {
        outgoing.current = null;
      },
    });
  };

  return {
    form,
    set,
    submit,
    testing: save.isPending,
    inline: inline?.field === "file" ? null : inline,
    fileError: fileLine,
    refusal: said.banner,
    other: said.other,
    sent,
    bannerRef,
    fieldRef,
  };
}
