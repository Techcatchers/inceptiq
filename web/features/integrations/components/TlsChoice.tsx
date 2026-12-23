"use client";

// Encryption (approved database-connect design): Verify (recommended), Require or Off, each with what
// it means. Off is always choosable; the server refuses it outside an allow-listed network
// (`tls_off`). With Verify, an optional CA certificate, for a server signed by the business's own
// authority. On edit, a stored one is kept while the host, port and encryption stay the same (the
// API's rule); its contents are never sent back to show.
import { useId, useState, type Ref } from "react";
import { TextButton } from "@/ui/button";
import { ChevronDown, ChevronRight } from "@/ui/icons";
import { OptionGroup, OptionRow } from "@/ui/option-group";
import { TextArea } from "@/ui/text-area";
import type { Tls } from "../database-helpers";

const OPTIONS: { id: Tls; title: string; hint: string }[] = [
  {
    id: "verify",
    title: "Verify",
    hint: "Encrypted, and the server's certificate is checked against trusted authorities, or the CA certificate you add.",
  },
  {
    id: "require",
    title: "Require",
    hint: "Encrypted, but the certificate isn't checked, so a server pretending to be yours wouldn't be noticed. The connection shows a warning.",
  },
  {
    id: "off",
    title: "Off",
    hint: "Not encrypted. Only for a database on a network INCEPTIQ's operator has allow-listed, such as the demo database; anywhere else, saving refuses it.",
  },
];

interface Props {
  tls: Tls;
  ca: string;
  onTls: (tls: Tls) => void;
  onCa: (ca: string) => void;
  disabled: boolean;
  /** Editing with a CA stored: true while it's kept, false once the host, port or encryption
   * changed; null when none is stored. */
  stored: boolean | null;
  /** The server refused the certificate (`invalid_field` `ca_pem`). */
  error: string | null;
  caRef: Ref<HTMLTextAreaElement>;
}

function caHint(stored: boolean | null): string {
  if (stored === true) return "A CA certificate is stored and kept; paste another to replace it.";
  if (stored === false) {
    return "Paste the CA certificate again: the stored one isn't kept for a new host, port or encryption.";
  }
  return "For a server signed by your own authority. It's config, not a secret.";
}

function caField(
  props: Props,
  { id, open, toggle }: { id: string; open: boolean; toggle: () => void },
) {
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <div className="grid gap-2">
      <span className="flex flex-wrap items-baseline gap-x-1">
        <TextButton aria-expanded={open} aria-controls={id} onPress={toggle}>
          <Chevron aria-hidden="true" className="size-4" />
          Add a CA certificate
        </TextButton>
        <span className="text-meta text-ink-muted">(optional)</span>
      </span>
      <div id={id} hidden={!open}>
        <TextArea
          ref={props.caRef}
          label="CA certificate (PEM)"
          value={props.ca}
          onChange={props.onCa}
          rows={5}
          mono
          readOnly={props.disabled}
          placeholder="-----BEGIN CERTIFICATE-----"
          hint={caHint(props.stored)}
          error={props.error}
          errorId="db-ca-error"
        />
      </div>
    </div>
  );
}

export function TlsChoice(props: Props) {
  const { tls, onTls, disabled, stored, error } = props;
  const [open, setOpen] = useState(Boolean(props.ca) || stored !== null);
  const id = useId();
  return (
    <div className="grid min-w-0 gap-2">
      {/* The group's name is its aria-label; this is the same words, seen. */}
      <p aria-hidden="true" className="mb-2 font-medium">
        Encryption (TLS)
      </p>
      <OptionGroup
        label="Encryption (TLS)"
        value={tls}
        disabled={disabled}
        onChange={(value) => {
          const next = OPTIONS.find((o) => o.id === value);
          if (next) onTls(next.id);
        }}
      >
        {OPTIONS.map((o) => (
          <OptionRow
            key={o.id}
            value={o.id}
            title={
              <span className="inline-flex flex-wrap items-center gap-2">
                {o.title}
                {o.id === "verify" && (
                  <span className="text-tag text-ink-muted bg-surface-muted rounded-sm px-1.5 py-0.5 font-medium">
                    Recommended
                  </span>
                )}
              </span>
            }
            detail={o.hint}
          />
        ))}
      </OptionGroup>
      {tls === "verify" &&
        caField(props, {
          id,
          // A refused certificate opens it, so the error is seen where it's fixed.
          open: open || Boolean(error),
          toggle: () => {
            setOpen(!open);
          },
        })}
    </div>
  );
}
