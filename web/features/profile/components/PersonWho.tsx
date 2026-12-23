"use client";

// Who, in the person dialog. Add: the "Username or email" combobox, suggesting the org's people not
// in this project, then those already in it; anything typed is sent as is. A refusal stands under it,
// with "Edit Priya instead" for someone already in the project. Edit: who they are, read-only.
import { ROLE_LABEL } from "@/lib/auth/status";
import { Avatar } from "@/ui/avatar";
import { TextButton } from "@/ui/button";
import { ComboBox, type ComboSection } from "@/ui/combo-box";
import type { BusinessUser, Person } from "../api";
import { firstName, userName } from "../helpers";
import { useOrg, usePeople } from "../hooks";
import type { LoginError } from "../usePersonForm";

interface Props {
  editing: BusinessUser | null;
  login: string;
  onLogin: (login: string) => void;
  error: LoginError | null;
  users: BusinessUser[];
  project: string;
  isReadOnly: boolean;
  onEditInstead: (user: BusinessUser) => void;
}

function suggestions(people: Person[], users: BusinessUser[], project: string): ComboSection[] {
  const inProject = new Set(users.map((u) => u.person.id));
  const option = (p: Person, note?: string) => ({
    id: p.id,
    name: p.display_name || p.login,
    login: p.login,
    note,
  });
  const elsewhere = people.filter((p) => !inProject.has(p.id)).map((p) => option(p));
  const already = people
    .filter((p) => inProject.has(p.id))
    .map((p) => option(p, `Already in ${project}`));
  return [
    { label: "Suggestions", options: elsewhere },
    { label: `Already in ${project}`, options: already },
  ];
}

export function PersonWho({ editing, error, users, project, onEditInstead, ...field }: Props) {
  const org = useOrg().data?.name ?? "your organisation";
  const people = usePeople().data ?? [];
  if (editing) {
    const name = userName(editing);
    return (
      <div className="border-hairline bg-surface flex items-center gap-3 rounded-md border px-4 py-3">
        <Avatar name={name} />
        <span className="grid min-w-0 flex-1">
          <span className="[overflow-wrap:anywhere]">{name}</span>
          <span className="text-meta text-ink-muted [overflow-wrap:anywhere]">{editing.login}</span>
        </span>
        <span className="text-meta text-ink-muted text-right">
          {editing.app_role
            ? `${ROLE_LABEL[editing.app_role]} · from sign-in`
            : "Not signed in yet"}
        </span>
      </div>
    );
  }
  const instead = error?.editInstead;
  return (
    <ComboBox
      label="Username or email"
      name="login"
      autoFocus
      value={field.login}
      onChange={field.onLogin}
      isReadOnly={field.isReadOnly}
      placeholder="priya.shah or priya.shah@kestrel.example"
      description={`Someone in ${org}, or anyone by email. They're listed as not signed in until they first sign in.`}
      sections={suggestions(people, users, project)}
      error={
        error && (
          <>
            {error.text}
            {instead && (
              <>
                {" "}
                <TextButton
                  className="text-meta underline underline-offset-2"
                  onPress={() => {
                    onEditInstead(instead);
                  }}
                >
                  Edit {firstName(userName(instead))} instead
                </TextButton>
              </>
            )}
          </>
        )
      }
    />
  );
}
