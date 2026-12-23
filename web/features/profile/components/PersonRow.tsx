// One person in the project. The app role comes from sign-in, so it's text, never a control; someone
// not signed in yet shows a dash, read as "Comes from their first sign-in". Edit carries their name.
import { ROLE_LABEL } from "@/lib/auth/status";
import { Avatar } from "@/ui/avatar";
import { Button } from "@/ui/button";
import { Pencil } from "@/ui/icons";
import { SignsOffChip } from "@/ui/role-chip";
import { StatusLabel } from "@/ui/status-label";
import { Td, Tr } from "@/ui/table";
import type { BusinessUser } from "../api";
import { invitedByEmail, memberships, signedIn, userName } from "../helpers";

interface Props {
  user: BusinessUser;
  me: string | null;
  onEdit: (user: BusinessUser) => void;
}

export function PersonRow({ user, me, onEdit }: Props) {
  const name = userName(user);
  const you = me !== null && user.login.toLowerCase() === me.toLowerCase();
  return (
    <Tr>
      <Td className="max-sm:col-span-1">
        <span className="flex min-w-0 items-center gap-3">
          <Avatar name={name} />
          <span className="grid min-w-0">
            <span className="[overflow-wrap:anywhere]">{name}</span>
            <span className="text-meta text-ink-muted [overflow-wrap:anywhere]">
              {invitedByEmail(user) ? "Invited by email" : user.login}
              {you && " · you"}
            </span>
          </span>
        </span>
      </Td>
      <Td label="Departments" wide>
        <ul className="grid gap-1">
          {memberships(user).map(({ department, signs_off }) => (
            <li key={department.id} className="flex flex-wrap items-center gap-2">
              {department.name}
              {signs_off && <SignsOffChip />}
            </li>
          ))}
        </ul>
      </Td>
      <Td label="App role">
        {user.app_role ? (
          ROLE_LABEL[user.app_role]
        ) : (
          <>
            <span aria-hidden="true" className="text-meta text-ink-muted">
              —
            </span>
            <span className="sr-only">Comes from their first sign-in</span>
          </>
        )}
      </Td>
      <Td label="Sign-in">
        {user.last_seen_at ? (
          <StatusLabel tone="ok" className="text-meta">
            <span className="text-ink-muted">{signedIn(user.last_seen_at)}</span>
          </StatusLabel>
        ) : (
          <StatusLabel tone="stated" className="text-meta">
            Not signed in yet
          </StatusLabel>
        )}
      </Td>
      <Td className="text-right max-sm:col-start-2 max-sm:row-start-1 max-sm:self-start">
        <Button
          variant="ghost"
          onPress={() => {
            onEdit(user);
          }}
        >
          <Pencil aria-hidden="true" />
          Edit <span className="sr-only">{name}</span>
        </Button>
      </Td>
    </Tr>
  );
}
