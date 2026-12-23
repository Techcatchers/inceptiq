"use client";

// The read-only user's script (approved database-connect design): a disclosure, then a surface box
// with what to do, a copy button that announces "Copied", and the script in a focusable mono block
// that scrolls sideways. Filled with the database name from the form.
import { useId, useState } from "react";
import { TextButton } from "@/ui/button";
import { CopyButton } from "@/ui/copy-button";
import { ChevronDown, ChevronRight } from "@/ui/icons";
import { scriptText, type Engine } from "../database-helpers";

const WHO: Record<Engine, string> = {
  postgres: "Postgres",
  mysql: "MySQL or MariaDB",
  sqlite: "SQLite",
  bigquery: "BigQuery",
};

export function ScriptBlock({
  engine,
  database,
  open: startOpen = false,
}: {
  engine: Engine;
  database: string;
  open?: boolean;
}) {
  const [open, setOpen] = useState(startOpen);
  const id = useId();
  const script = scriptText(engine, database);
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <div className="grid gap-2">
      <TextButton
        aria-expanded={open}
        aria-controls={id}
        onPress={() => {
          setOpen(!open);
        }}
      >
        <Chevron aria-hidden="true" className="size-4" />
        {startOpen ? "The script for a read-only user" : "Show the script for a read-only user"}
      </TextButton>
      <div id={id} hidden={!open} className="bg-surface border-hairline min-w-0 rounded-md border">
        <div className="border-hairline flex items-center justify-between gap-3 border-b px-3 py-2">
          <p className="text-meta text-ink-muted">
            {WHO[engine]} · run it as an admin, then enter <code translate="no">iq_reader</code>{" "}
            here
          </p>
          <CopyButton text={script} label="Copy the script" />
        </div>
        {/* Focusable, so a keyboard can scroll it sideways. */}
        <pre
          tabIndex={0}
          translate="no"
          aria-label={`The script for a read-only user, ${WHO[engine]}`}
          className="text-mono overflow-x-auto px-3 py-3 font-mono"
        >
          {script}
        </pre>
      </div>
    </div>
  );
}
