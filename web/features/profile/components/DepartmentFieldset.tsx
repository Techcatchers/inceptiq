"use client";

// The person dialog's departments: one row per org department
// in the question-option look, a checkbox labelled by its name and, under it, who is in it in this
// project. A chosen row is on the accent tint, with the "Signs off" switch on its right (under the
// name below 40rem). Turning off a department's last sign-off warns inside its row; it never blocks.
// Create department follows the list.
import { cn } from "@/ui/cn";
import { CircleX } from "@/ui/icons";
import type { BusinessUser, Department } from "../api";
import { departmentMeta, losesLastSignOff } from "../helpers";
import type { PersonForm } from "../usePersonForm";
import { CreateDepartment } from "./CreateDepartment";
import { DepartmentRow, departmentBoxId } from "./DepartmentRow";

interface Props {
  form: PersonForm;
  /** The org's departments; those created in this dialog are added after them. */
  departments: Department[];
  users: BusinessUser[];
  project: string;
  /** The org's name, for Create department's hint. */
  org: string;
}

export function DepartmentFieldset(props: Props) {
  const { form, users, project } = props;
  const { picks, editing, departmentsError: error, pending: isReadOnly } = form;
  const newIds = form.created.map((c) => c.id);
  const known = new Set(props.departments.map((d) => d.id));
  const departments = [...props.departments, ...form.created.filter((c) => !known.has(c.id))];
  return (
    <fieldset
      aria-describedby={cn("departments-hint", error && "departments-error")}
      className="grid min-w-0 gap-2"
    >
      <legend className="text-ink font-medium">Departments</legend>
      <p id="departments-hint" className="text-meta text-ink-muted -mt-1">
        Choose one or more, then say for each whether they sign off.{" "}
        <b className="text-ink font-semibold">Signs off</b> means: gets the department&apos;s
        questions first, can assign one to anyone in it, and signs for it. One signature counts for
        the department.
      </p>
      {error && (
        <p id="departments-error" className="text-meta text-danger flex items-start gap-1.5">
          <CircleX aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          {error}
        </p>
      )}
      <ul className="grid gap-2">
        {departments.map((d) => {
          return (
            <DepartmentRow
              key={d.id}
              department={d}
              pick={picks.find((p) => p.department_id === d.id)}
              meta={departmentMeta(d.id, users, { editing: editing?.id ?? null, project })}
              warn={losesLastSignOff(d.id, { user: editing, users, picks })}
              isNew={newIds.includes(d.id)}
              isReadOnly={isReadOnly}
              onToggle={form.toggle}
              onSignsOff={form.setSignsOff}
            />
          );
        })}
      </ul>
      <CreateDepartment
        org={props.org}
        departments={departments}
        isReadOnly={isReadOnly}
        onChoose={(department, isNew) => {
          form.choose(department, isNew);
          // Focus moves to its checkbox once it's listed and chosen.
          requestAnimationFrame(() =>
            document.getElementById(departmentBoxId(department.id))?.focus(),
          );
        }}
      />
    </fieldset>
  );
}
