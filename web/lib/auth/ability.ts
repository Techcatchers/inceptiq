// The three app roles, mirroring the backend gate (PRD 12 §8).
// The UI only hides controls; the backend is the real gate. Stakeholder roles drive routing
// (PRD 03), not access, until more roles are added.
import {
  AbilityBuilder,
  createMongoAbility,
  type ForcedSubject,
  type MongoAbility,
} from "@casl/ability";
import type { Identity } from "@/lib/auth/status";

type OwnedName = "ChangeRequest" | "Question" | "Approval" | "Contract" | "Knowledge";
// "Sync" re-reads a connected system: editors may (ADR 0002 §4, §9); connecting stays admin-only.
export type SubjectName = OwnedName | "Project" | "Integration" | "Settings" | "Sync";
// A record, for owner checks: <Can I="delete" this={subject("ChangeRequest", cr)}>.
type Owned = { [S in OwnedName]: ForcedSubject<S> & { createdBy: string } }[OwnedName];
type Action = "read" | "edit" | "delete";
export type AppAbility = MongoAbility<[Action, SubjectName | Owned | "all"]>;

const ADMIN_ONLY: SubjectName[] = ["Settings", "Integration", "Project"];
const OWNED: OwnedName[] = ["ChangeRequest", "Question", "Approval", "Contract", "Knowledge"];

/** `null` means auth is disabled (development): everything is allowed, as on the backend. */
export function defineAbilityFor(identity: Identity | null): AppAbility {
  const { can, cannot, build } = new AbilityBuilder<AppAbility>(createMongoAbility);
  if (!identity || identity.role === "admin") {
    can(["read", "edit", "delete"], "all");
    return build();
  }
  can("read", "all");
  if (identity.role === "editor") {
    can("edit", "all");
    cannot("edit", ADMIN_ONLY);
    can("delete", OWNED, { createdBy: identity.user });
  }
  return build();
}
