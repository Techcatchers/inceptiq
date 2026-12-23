"use client";

// "Create department", in place inside the person dialog (never a nested dialog): a ghost button
// that becomes the new-department box. A department created there is chosen for this person and
// announced; Esc or Cancel closes the box and focuses Create department again.
import { useRef, useState } from "react";
import { Button } from "@/ui/button";
import { Plus } from "@/ui/icons";
import type { Department } from "../api";
import { NewDepartmentBox } from "./NewDepartmentBox";

interface Props {
  org: string;
  departments: Department[];
  /** A department to choose: `isNew` once it was just created. */
  onChoose: (department: Department, isNew: boolean) => void;
  isReadOnly?: boolean;
}

export function CreateDepartment({ org, departments, onChoose, isReadOnly }: Props) {
  const [open, setOpen] = useState(false);
  const [said, say] = useState("");
  const button = useRef<HTMLButtonElement>(null);
  return (
    <>
      <p role="status" className="sr-only">
        {said}
      </p>
      {open ? (
        <NewDepartmentBox
          org={org}
          departments={departments}
          onChoose={(department, isNew) => {
            setOpen(false);
            if (isNew) say(`Created ${department.name} and chose it for this person.`);
            onChoose(department, isNew);
          }}
          onCancel={() => {
            setOpen(false);
            requestAnimationFrame(() => button.current?.focus());
          }}
        />
      ) : (
        <Button
          ref={button}
          variant="ghost"
          className="justify-self-start"
          isDisabled={isReadOnly}
          onPress={() => {
            setOpen(true);
          }}
        >
          <Plus aria-hidden="true" />
          Create department
        </Button>
      )}
    </>
  );
}
