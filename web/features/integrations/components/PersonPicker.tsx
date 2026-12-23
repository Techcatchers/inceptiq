"use client";

// "This is":
// ui/picker in single mode, anchored to the held issue's button, listing the
// org's people. The confirm, "This is Lena", writes the reporter's account to that person's
// identities, so the next 30-s check makes the issue their request. Esc, Cancel or a click outside
// closes it and focus returns to the button.
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { TextLink } from "@/ui/link";
import { Picker } from "@/ui/picker";
import type { Person } from "@/features/profile/api";
import type { HeldIssue } from "../api";
import { pluginName } from "../helpers";
import { personMeta } from "../tickets-helpers";
import { useLinkReporter } from "../tickets-hooks";

interface Props {
  issue: HeldIssue;
  /** The reporter's account in the system: what's saved. */
  account: string;
  people: Person[];
  plugin: string;
  /** The project's name, for the button's accessible name. */
  project: string;
  open: boolean;
  onOpen: (open: boolean) => void;
  onSaved: (person: Person) => void;
}

const nameOf = (p: Person) => p.display_name || p.login;

export function PersonPicker({
  issue,
  account,
  people,
  plugin,
  project,
  open,
  onOpen,
  onSaved,
}: Props) {
  const link = useLinkReporter(plugin);
  const reporter = issue.reporter_name ?? "This reporter";
  const system = pluginName(plugin);
  return (
    <Picker
      mode="single"
      isOpen={open}
      onOpenChange={(next) => {
        if (!next) link.reset();
        onOpen(next);
      }}
      trigger={
        <Button variant="secondary" className="max-sm:h-touch">
          This is{" "}
          <span className="sr-only">
            Who is {issue.reporter_name ?? "this reporter"} in {project}?
          </span>
        </Button>
      }
      title={`${reporter} in ${system} is`}
      meta={
        <>
          Saves this {system} account to that person&apos;s business profile.{" "}
          <span translate="no" className="text-ink font-mono">
            {issue.key}
          </span>{" "}
          becomes their request at the next check, within 30 s, and its questions go to them.
        </>
      }
      filterLabel="Filter people"
      groups={[
        {
          label: "People",
          items: people.map((p) => ({
            id: p.id,
            name: nameOf(p),
            login: p.login,
            meta: personMeta(p, plugin),
            kind: "person" as const,
          })),
        },
      ]}
      footerMeta={
        <>
          Not listed? <TextLink href="/settings/profile/">Add them in Business profile</TextLink>{" "}
          first.
        </>
      }
      confirmLabel={(chosen) =>
        chosen ? `This is ${chosen.name.split(" ")[0] ?? chosen.name}` : "This is"
      }
      pending={link.isPending}
      error={link.error ? `Couldn't save: ${messageOf(link.error)}` : null}
      onConfirm={(chosen) => {
        const person = people.find((p) => p.id === chosen.id);
        if (person)
          link.mutate(
            { person, account },
            {
              onSuccess: () => {
                onSaved(person);
              },
            },
          );
      }}
    />
  );
}
