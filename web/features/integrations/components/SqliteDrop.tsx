"use client";

// The SQLite file (approved database-connect design): a dashed drop zone over a real, visually hidden
// file input, whose focus shows on its "Choose a file" button. A chosen file becomes a row with its
// name, size and a remove button. The file's own refusals and the size check show here, inline, never
// as a banner. On edit, the stored file shows until another replaces it.
import { useState, type DragEvent, type Ref } from "react";
import { IconButton } from "@/ui/button";
import { cn } from "@/ui/cn";
import { CircleX, FileText, Upload, X } from "@/ui/icons";
import { sizeWords, type Words as Parts } from "../database-helpers";
import { Words } from "./Words";

const ACCEPT = ".sqlite,.sqlite3,.db,application/vnd.sqlite3,application/x-sqlite3";

interface Props {
  file: File | null;
  /** Editing: the file INCEPTIQ keeps now. */
  stored: { name: string; size: number } | null;
  onFile: (file: File | null) => void;
  error: Parts | null;
  disabled: boolean;
  /** The error line, which takes focus after a refusal: the hidden input can't show it. */
  errorRef: Ref<HTMLParagraphElement>;
}

function fileRow({ name, meta, onRemove }: { name: string; meta: string; onRemove?: () => void }) {
  return (
    <div className="bg-surface border-hairline flex items-center gap-3 rounded-md border px-4 py-3">
      <FileText aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
      <span className="grid min-w-0 flex-1 gap-0.5">
        <code translate="no" className="[overflow-wrap:anywhere]">
          {name}
        </code>
        <span className="text-meta text-ink-muted tabular-nums">{meta}</span>
      </span>
      {onRemove && <IconButton label={`Remove ${name}`} icon={X} onPress={onRemove} />}
    </div>
  );
}

function errorLine(error: Parts, ref: Ref<HTMLParagraphElement>) {
  return (
    <p
      ref={ref}
      id="db-file-error"
      role="alert"
      tabIndex={-1}
      className="text-danger focus-visible:outline-accent flex items-start gap-1.5 rounded-sm [overflow-wrap:anywhere] focus-visible:outline-2 focus-visible:outline-offset-2"
    >
      <CircleX aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span>
        <Words words={error} />
      </span>
    </p>
  );
}

const PICK =
  "border-border-strong bg-card text-ink hover:bg-surface-muted inline-flex min-h-9 cursor-pointer items-center rounded-md border px-3.5 font-semibold has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent has-[:focus-visible]:outline-solid";

export function SqliteDrop({ file, stored, onFile, error, disabled, errorRef }: Props) {
  const [over, setOver] = useState(false);
  const drop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    const dropped = event.dataTransfer.files[0];
    if (dropped && !disabled) onFile(dropped);
  };
  const remove = disabled
    ? undefined
    : () => {
        onFile(null);
      };
  return (
    <div className="grid gap-2">
      <span className="font-medium">Database file</span>
      {file
        ? fileRow({
            name: file.name,
            meta: `${sizeWords(file.size)} · chosen just now`,
            onRemove: remove,
          })
        : stored && fileRow({ name: stored.name, meta: `${sizeWords(stored.size)} · stored` })}
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => {
          setOver(false);
        }}
        onDrop={drop}
        hidden={Boolean(file)}
        className={cn(
          "border-border-strong flex flex-wrap items-center justify-center gap-x-3 gap-y-2 rounded-md border border-dashed px-4 py-6 text-center",
          over && "bg-accent-tint border-accent",
          error && "border-danger",
        )}
      >
        <Upload aria-hidden="true" className="text-ink-muted size-4" />
        <span>{stored ? "Drop another file here, or" : "Drop a SQLite file here, or"}</span>
        <label className={PICK}>
          {stored ? "Replace the file" : "Choose a file"}
          <input
            type="file"
            accept={ACCEPT}
            aria-label="Database file"
            aria-invalid={error ? true : undefined}
            aria-describedby="db-file-hint"
            aria-errormessage={error ? "db-file-error" : undefined}
            disabled={disabled}
            className="sr-only"
            onChange={(event) => {
              onFile(event.target.files?.[0] ?? null);
              event.target.value = ""; // the same file again still fires
            }}
          />
        </label>
      </div>
      <p id="db-file-hint" className="text-meta text-ink-muted">
        Up to 20 MB. INCEPTIQ keeps a copy and reads it in memory; your file isn&apos;t changed.
      </p>
      {error && errorLine(error, errorRef)}
    </div>
  );
}
