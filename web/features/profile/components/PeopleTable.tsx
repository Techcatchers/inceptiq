// The people table: who is in the project, their departments
// (those they sign off for first, with the Signs off chip), their app role from sign-in, when they
// last signed in, and Edit. Below 40rem each row stacks, with Edit at its top right.
import { Table, TBody, Th, THead } from "@/ui/table";
import type { BusinessUser } from "../api";
import { PersonRow } from "./PersonRow";

interface Props {
  users: BusinessUser[];
  me: string | null;
  project: string;
  onEdit: (user: BusinessUser) => void;
}

export function PeopleTable({ users, me, project, onEdit }: Props) {
  return (
    <Table
      caption={`People in ${project}, with their departments, app role and sign-in`}
      className="border-hairline border-t"
    >
      <THead>
        <Th>Person</Th>
        <Th>Departments</Th>
        <Th>App role</Th>
        <Th>Sign-in</Th>
        <Th>
          <span className="sr-only">Actions</span>
        </Th>
      </THead>
      <TBody>
        {users.map((user) => (
          <PersonRow key={user.id} user={user} me={me} onEdit={onEdit} />
        ))}
      </TBody>
    </Table>
  );
}
