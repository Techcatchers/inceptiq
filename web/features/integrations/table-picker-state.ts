"use client";

// The table picker's state (ADR 0013 §6, §7): what's picked, the admin's personal-data overrides, the
// filter, and the save, which sends the tables and the marks together and moves on once the check
// passes. A mark change is announced politely, with the table saving reads again.
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { Connection, Mark } from "./api";
import type { Column } from "./database-api";
import { changedMarks, MAX_TABLES, setMark, tableName } from "./database-helpers";
import { useTables } from "./database-hooks";
import { connectHref } from "./helpers";
import { useSaveScope } from "./hooks";

export function useTablePicker(c: Connection, projectId: string) {
  const router = useRouter();
  const granted = c.resources ?? [];
  const tables = useTables(projectId, c);
  const read = new Map((tables.data ?? []).map((t) => [t.ref, t]));
  const [picked, setPicked] = useState<string[]>(c.scope.resources);
  const [marks, setMarks] = useState<Mark[]>(c.scope.marks ?? []);
  const [find, setFind] = useState("");
  const [said, setSaid] = useState("");
  const save = useSaveScope(projectId, c.id);
  const needle = find.trim().toLowerCase();
  const details = [...read.values()].flatMap((t) =>
    t.detail ? [{ ref: t.ref, columns: t.detail.columns }] : [],
  );
  return {
    granted,
    read,
    picked,
    marks,
    find,
    setFind,
    said,
    save,
    shown: granted.filter((r) => r.name.toLowerCase().includes(needle)),
    changed: changedMarks(marks, details),
    over: picked.length > MAX_TABLES,
    anyRead: details.length > 0,
    /** The columns are on their way: a skeleton line, never "once a table is read". */
    tablesLoading: tables.isPending,
    /** The columns didn't load: the tables can still be picked. */
    tablesError: tables.isError ? tables.error : null,
    checked: save.data && save.data.health !== "ok" ? save.data : null,
    pick: (refs: string[], on: boolean) => {
      setPicked((p) => (on ? [...new Set([...p, ...refs])] : p.filter((r) => !refs.includes(r))));
    },
    mark: (table: string, column: Column, sensitive: boolean) => {
      setMarks((m) =>
        setMark(m, { table, column: column.name, sensitive, suggested: column.suggested }),
      );
      const did = sensitive ? "marked" : "unmarked";
      setSaid(`${column.name} ${did} as personal data. Saving reads ${tableName(table)} again.`);
    },
    submit: () => {
      save.mutate(
        { all: false, resources: picked, marks },
        {
          onSuccess: (result) => {
            if (result.health === "ok") router.push(connectHref(c.plugin_id, "done"));
          },
        },
      );
    },
  };
}
