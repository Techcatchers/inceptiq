"use client";

// The token form's state (ADR 0019 §11): what's typed, what the last save said, and where focus goes
// after it. A refusal clears nothing. The token never leaves this hook's state except in the request
// itself: the save takes no mutation variables, so it never sits in the query cache.
import { useEffect, useRef, useState, type SubmitEvent } from "react";
import type { Connection } from "./api";
import type { TokenCopy } from "./catalog";
import { useSaveCredentials } from "./database-hooks";
import { missingToken, tokenRefusal, type TokenField } from "./token-helpers";

type Values = { account: string; secret: string };

export function useTokenForm({
  projectId,
  pluginId,
  copy,
  fixed,
  onSaved,
}: {
  projectId: string;
  pluginId: string;
  copy: TokenCopy;
  fixed: string | null;
  onSaved: (connection: Connection) => void;
}) {
  const [values, setValues] = useState<Values>({ account: fixed ?? "", secret: "" });
  const [check, setCheck] = useState<ReturnType<typeof missingToken>>(null);
  // The values to send, read by the save's own closure: never mutation variables.
  const outgoing = useRef<Values | null>(null);
  const save = useSaveCredentials(projectId, pluginId, () =>
    outgoing.current
      ? {
          config: { [copy.account.key]: outgoing.current.account.trim() },
          secrets: { [copy.secret.key]: outgoing.current.secret.trim() },
          file: null,
        }
      : null,
  );
  const said = check ?? (save.error ? tokenRefusal(save.error, copy) : null);
  const accountRef = useRef<HTMLInputElement>(null);
  const secretRef = useRef<HTMLInputElement>(null);
  const bannerRef = useRef<HTMLDivElement>(null);

  // After a check or a failed save, focus goes to what says why.
  useEffect(() => {
    if (!said) return;
    const target = { account: accountRef, secret: secretRef, banner: bannerRef }[said.at];
    target.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per check or failed save
  }, [check, save.error]);

  const set = (patch: Partial<Values>) => {
    setValues((v) => ({ ...v, ...patch }));
    setCheck(null);
  };

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (save.isPending) return;
    const missing = missingToken(values, copy);
    if (missing) {
      save.reset();
      setCheck(missing);
      return;
    }
    setCheck(null);
    outgoing.current = values;
    save.mutate(undefined, {
      onSuccess: onSaved,
      onSettled: () => {
        outgoing.current = null;
      },
    });
  };

  return {
    values,
    set,
    submit,
    testing: save.isPending,
    /** The message under a field, if it's the one named. */
    inline: (at: TokenField) => (said?.at === at ? said.message : null),
    banner: said?.at === "banner" ? said.message : null,
    accountRef,
    secretRef,
    bannerRef,
  };
}
