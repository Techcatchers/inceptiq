// One person on the request (ADR 0014 §6): avatar, name (or the department nobody in it signs off
// for), their part (RACI), why, and what puts them on it: the requester, a code owner, a department
// (and whether they sign off for it), or a mention. Never a role slug.
import { Avatar } from "@/ui/avatar";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { RACI_LABEL } from "../helpers";
import type { PersonOnCr } from "../schemas";

/** "Finance · signs off", "Requirement owner", "Code owner", "Mentioned". */
function partLine(p: PersonOnCr): string {
  if (p.kind === "requirement-owner") return "Requirement owner";
  if (p.kind === "code-owner") return "Code owner";
  if (p.kind === "tagged") return p.department ? `Mentioned · ${p.department.name}` : "Mentioned";
  const dept = p.department?.name ?? "A department";
  return p.signs_off ? `${dept} · signs off` : dept;
}

export function PersonCard({ person, muted }: { person: PersonOnCr; muted?: boolean }) {
  const name = person.person?.display_name;
  return (
    <li className="grid">
      <Card variant={muted ? "muted" : "default"}>
        <CardHeader>
          {name && <Avatar name={name} />}
          <CardTitle as="h3">{name ?? person.department?.name ?? "Nobody yet"}</CardTitle>
          <span className="text-tag bg-surface-muted text-ink-muted ml-auto rounded-full px-2 py-0.5 font-medium">
            {RACI_LABEL[person.raci]}
          </span>
        </CardHeader>
        <CardBody>
          <p>{person.reason}</p>
          {name && <p className="text-meta text-ink-muted">{partLine(person)}</p>}
        </CardBody>
      </Card>
    </li>
  );
}
