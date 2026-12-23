"use client";

// The person dialog, one component for Add and Edit (ADR 0014).
// Add asks who (a username or an email, suggested from the org); Edit shows who, read-only.
// Then the departments, with who signs off, and Create department in place. Remove from the project
// confirms in place in the footer. Saving shows on the button and makes the fields read-only; a
// refusal stands under its field, and any other failure is a danger banner at the body's end.
import { useRef } from "react";
import { Banner } from "@/ui/banner";
import { Modal, ModalBody, ModalHeader } from "@/ui/modal";
import type { BusinessUser, Department, Project } from "../api";
import { userName } from "../helpers";
import { useOrg } from "../hooks";
import { usePersonForm, type Opened, type Outcome } from "../usePersonForm";
import { DepartmentFieldset } from "./DepartmentFieldset";
import { PersonDialogFooter } from "./PersonDialogFooter";
import { PersonWho } from "./PersonWho";

interface Props {
  opened: Opened;
  project: Project;
  users: BusinessUser[];
  departments: Department[];
  /** Switch the dialog to another person ("Edit Priya instead"). */
  onSwitch: (opened: Opened) => void;
  onClose: (outcome?: Outcome) => void;
}

export function PersonDialog({ opened, project, users, departments, onSwitch, onClose }: Props) {
  const form = usePersonForm({ opened, project, users, onClose });
  const org = useOrg().data?.name ?? "your organisation";
  const body = useRef<HTMLDivElement>(null);
  const { editing, pending: busy } = form;

  const submit = () => {
    if (form.submit()) return;
    // Focus the first field to fix, once React has marked it.
    requestAnimationFrame(() => {
      body.current
        ?.querySelector<HTMLElement>('[aria-invalid="true"], [aria-errormessage], fieldset input')
        ?.focus();
    });
  };

  return (
    <Modal
      isOpen
      onOpenChange={(open) => {
        if (!open && !form.confirming) onClose();
      }}
    >
      <ModalHeader
        title={editing ? `Edit ${userName(editing)}` : `Add a person to ${project.name}`}
        hideClose={form.confirming}
        focusTitle={Boolean(editing)}
      />
      <form
        noValidate
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <ModalBody>
          <div ref={body} className="grid gap-5">
            <PersonWho
              editing={editing}
              login={form.login}
              onLogin={form.setLogin}
              error={form.loginError}
              users={users}
              project={project.name}
              isReadOnly={busy}
              onEditInstead={(user) => {
                onSwitch({ mode: "edit", user });
              }}
            />
            <DepartmentFieldset
              form={form}
              departments={departments}
              users={users}
              project={project.name}
              org={org}
            />
            {form.failure && (
              <Banner
                tone="danger"
                title={editing ? `${userName(editing)} wasn't saved` : "They weren't added"}
              >
                <p>{form.failure} Everything you entered is still here.</p>
              </Banner>
            )}
          </div>
        </ModalBody>
        <PersonDialogFooter
          editing={editing}
          users={users}
          project={project.name}
          busy={busy}
          removing={form.removing}
          confirming={form.confirming}
          onConfirming={form.setConfirming}
          onRemove={form.remove}
        />
      </form>
    </Modal>
  );
}
