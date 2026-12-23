"use client";

// "Which tables does comp-fy27 use?" (approved database-connect design, ADR 0013 §6, §7): the tables
// by schema, filterable, and once read each one's columns, personal-data marks and sample rows. "Use
// N tables" saves the tables and the admin's marks together; at most 200. A mark changed here is
// counted in the footer, and saving reads that table again.
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { Info } from "@/ui/icons";
import { Skeleton } from "@/ui/skeleton";
import { Input, Label, TextField } from "@/ui/text-field";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { MAX_TABLES } from "../database-helpers";
import { connectionHealth } from "../database-refusals";
import { connectReads, count } from "../helpers";
import { useTablePicker } from "../table-picker-state";
import { FocusTitle } from "./FocusTitle";
import { ScopeEmpty } from "./ScopeEmpty";
import { ScopeProblems } from "./ScopeProblems";
import { TableChecklist } from "./TableChecklist";
import { Words } from "./Words";

interface Props {
  connection: Connection;
  project: Project;
  /** Its tables were read: check the marks, rather than a first pick. */
  review: boolean;
}

type Picker = ReturnType<typeof useTablePicker>;

function footerMeta({ picked, granted, changed }: Picker) {
  const n = changed.count;
  const marks =
    n > 0
      ? ` · ${String(n)} ${n === 1 ? "mark" : "marks"} changed · saving reads ${changed.tables.join(", ")} again`
      : "";
  return `${String(picked.length)} of ${String(granted.length)} selected · at most ${String(MAX_TABLES)} · change this any time${marks}`;
}

function list(p: Picker, exact: boolean) {
  return (
    <>
      <div className="flex flex-wrap items-end gap-x-4 gap-y-1">
        <TextField
          value={p.find}
          onChange={p.setFind}
          type="search"
          className="grid w-full max-w-[20rem] gap-1"
        >
          <Label>Filter tables</Label>
          <Input autoComplete="off" spellCheck={false} className="h-touch sm:h-9" />
        </TextField>
        <span role="status" className="text-meta text-ink-muted tabular-nums">
          {p.find.trim() && `Showing ${String(p.shown.length)} of ${String(p.granted.length)}`}
        </span>
      </div>
      {p.tablesError && (
        <p role="status" className="text-meta text-ink-muted flex items-start gap-2">
          <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          The columns didn&apos;t load ({messageOf(p.tablesError)}). You can still pick tables;
          reload to check the marks.
        </p>
      )}
      {p.tablesLoading && (
        <div aria-hidden="true" className="flex items-center gap-2">
          <Skeleton className="size-4 rounded-sm" />
          <Skeleton className="h-3 w-2/3 rounded-sm" />
        </div>
      )}
      {!p.anyRead && !p.tablesError && !p.tablesLoading && (
        <p className="text-meta text-ink-muted flex items-start gap-2">
          <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          Columns, personal-data marks and sample rows show here once a table is read, which happens
          as soon as you save.
        </p>
      )}
      {p.shown.length > 0 ? (
        <TableChecklist
          resources={p.shown}
          read={p.read}
          picked={p.picked}
          onPick={p.pick}
          marks={p.marks}
          onMark={p.mark}
          exact={exact}
        />
      ) : (
        <p className="border-hairline text-ink-muted border-y px-4 py-3">
          No table&apos;s name has &ldquo;{p.find.trim()}&rdquo; in it.
        </p>
      )}
      <p role="status" className="sr-only">
        {p.said}
      </p>
    </>
  );
}

/** Saved, but the health check behind it failed: why, from its code (ADR 0013 §9). */
function checkFailed(checked: Connection, projectName: string) {
  const copy = connectionHealth(checked, projectName);
  return (
    <Banner tone="danger" title={copy.title}>
      <p>
        <Words words={copy.body} />
      </p>
      <p>The tables are saved. Change the connection details, then save them again.</p>
    </Banner>
  );
}

export function TableScopePicker({ connection: c, project, review }: Props) {
  const p = useTablePicker(c, project.id);
  const reads = connectReads(c.plugin_id);
  return (
    <Card variant="focus">
      <CardHeader>
        <FocusTitle>Which tables does {project.name} use?</FocusTitle>
        {p.granted.length > 0 && (
          <span className="text-meta text-ink-muted ml-auto tabular-nums">
            {count(p.granted.length, reads)}
          </span>
        )}
      </CardHeader>
      <CardBody className="gap-4">
        <p className="max-w-[68ch]">
          {review
            ? "Check the personal-data marks against the sample rows, and add or drop tables. Saving reads any table whose marks changed again."
            : "PROTOLAB maps a change to these tables from their names, columns and codes. It reads their rows fresh only when it simulates, and rows never reach a model."}
        </p>
        {p.granted.length === 0 ? (
          <ScopeEmpty connection={c} />
        ) : (
          list(p, c.credentials?.config.engine === "sqlite")
        )}
        {p.checked && checkFailed(p.checked, project.name)}
        <ScopeProblems
          plugin={c.plugin_id}
          projectId={project.id}
          checked={null}
          error={p.save.error}
        />
      </CardBody>
      <CardFooter>
        <p className="text-meta text-ink-muted tabular-nums" id="tables-meta">
          {footerMeta(p)}
          {p.over && (
            <span className="text-danger block font-medium">
              At most {MAX_TABLES} tables: {p.picked.length} are picked.
            </span>
          )}
        </p>
        <Button
          variant="primary"
          isDisabled={p.picked.length === 0 || p.over}
          isPending={p.save.isPending}
          aria-describedby="tables-meta"
          onPress={p.submit}
        >
          Use {count(p.picked.length, reads)}
        </Button>
      </CardFooter>
    </Card>
  );
}
