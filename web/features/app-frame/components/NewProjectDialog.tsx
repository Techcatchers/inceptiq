"use client";

// New project (ADR 0014 §1): a small dialog asking for the
// name only; the server makes the project's ID from it. A name the org already has (trimmed, any
// case) is refused, since the name is the only label anyone sees, and so is one over 60 characters
// (Home's headline wraps it). A 409 from the server reads through `projectConflict`, so a refusal
// that isn't about the name keeps its own reason. It opens from Home;
// after Create it makes the new project the current one and goes on to
// the Business profile, where Add a person takes focus.
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { CircleX } from "@/ui/icons";
import { Modal, ModalBody, ModalFooter, ModalHeader } from "@/ui/modal";
import { Input, Label, TextField } from "@/ui/text-field";
import {
  requestAddFocus,
  useCreateProject,
  useCurrentProject,
  useOrg,
} from "@/features/profile/hooks";
import { MAX_PROJECT_NAME, projectConflict, projectNameRefusal } from "@/features/profile/helpers";

interface Props {
  onClose: () => void;
}

/** The dialog's state: the name, its refusal, any other failure, and Create. */
function useNewProject(onClose: Props["onClose"]) {
  const router = useRouter();
  const { projects, select } = useCurrentProject();
  const create = useCreateProject();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const submit = () => {
    const typed = name.trim();
    setFailure(null);
    const refusal = projectNameRefusal(projects, typed);
    setError(refusal);
    if (refusal) return;
    create.mutate(typed, {
      onSuccess: (made) => {
        select(made);
        requestAddFocus(`Created ${made.name} and switched to it. Add its people here.`);
        onClose();
        router.push("/settings/profile/");
      },
      onError: (failed) => {
        if (failed instanceof ApiError && failed.status === 409)
          setError(projectConflict(projects, typed, { detail: failed.message }));
        else setFailure(messageOf(failed));
      },
    });
  };
  const rename = (next: string) => {
    setName(next);
    setError(null);
  };
  return { name, rename, error, failure, pending: create.isPending, submit };
}

export function NewProjectDialog({ onClose }: Props) {
  const org = useOrg().data?.name ?? "your organisation";
  const { name, rename, error, failure, pending, submit } = useNewProject(onClose);

  return (
    <Modal
      isOpen
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <ModalHeader title="New project" />
      <form
        noValidate
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <ModalBody>
          <TextField
            value={name}
            onChange={rename}
            isInvalid={Boolean(error)}
            isReadOnly={pending}
            isRequired
            name="project-name"
            className="grid gap-1"
          >
            <Label>Name</Label>
            <Input
              autoFocus
              autoComplete="off"
              maxLength={MAX_PROJECT_NAME}
              placeholder="e.g. Comp plan FY28"
              aria-errormessage={error ? "new-project-error" : undefined}
              aria-describedby="new-project-hint"
            />
            {error && (
              <p
                id="new-project-error"
                role="alert"
                className="text-meta text-danger flex items-start gap-1.5"
              >
                <CircleX aria-hidden="true" className="mt-px size-3.5 shrink-0" />
                {error}
              </p>
            )}
            {/* Not HeroUI's Description, which hides itself while the field is invalid. */}
            <p id="new-project-hint" className="text-meta text-ink-muted">
              Everyone in {org} can choose it on Home. You add its people next, on the Business
              profile.
            </p>
          </TextField>
          {failure && (
            <Banner tone="danger" title="The project wasn't created">
              <p>{failure} Everything you entered is still here.</p>
            </Banner>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="ghost" slot="close" isDisabled={pending}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" isPending={pending}>
            {pending ? "Creating…" : "Create project"}
          </Button>
        </ModalFooter>
      </form>
    </Modal>
  );
}
