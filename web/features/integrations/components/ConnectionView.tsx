"use client";

// The connection page itself, once loaded (approved OAuth delta, screen 4): who connected it and who it
// reads as, then what's wrong (reconnect, access removed), the strip, what the project uses, and
// Disconnect for admins; reads that failed are summed up right above the list they're in. Non-admins
// get the same page without the actions, and a note naming the admin. A tickets connection adds the
// issues waiting for an owner above its projects, and "Make CRs from" below them (jira-intake delta).
// A row connected by a pasted token has its own card (admins) and failed-check banner (ADR 0019 §11).
import { useRef, useState } from "react";
import { Banner } from "@/ui/banner";
import { Page } from "@/ui/page";
import type { Person, Project } from "@/features/profile/api";
import { usePeople } from "@/features/profile/hooks";
import type { Connection } from "../api";
import { isCredentials } from "../database-helpers";
import { adminNames } from "@/features/profile/helpers";
import { connectHref, needsReconnect } from "../helpers";
import { isTokenRow } from "../token-helpers";
import { AccessRemovedBanner } from "./AccessRemovedBanner";
import { ConnectionDetailsCard } from "./ConnectionDetailsCard";
import { ConnectionStrip } from "./ConnectionStrip";
import { DatabaseHealthBanner } from "./DatabaseHealthBanner";
import { isTickets } from "../tickets-helpers";
import { DisconnectCard } from "./DisconnectCard";
import { ConnectionHeader } from "./ConnectionHeader";
import { HeldIssues } from "./HeldIssues";
import { IntakeCard } from "./IntakeCard";
import { ReadsFailedBanner } from "./ReadsFailedBanner";
import { ReconnectBanner } from "./ReconnectBanner";
import { ResourcesCard } from "./ResourcesCard";
import { StaleBanner } from "./StaleBanner";
import { TokenCard } from "./TokenCard";
import { TokenHealthBanner } from "./TokenHealthBanner";

interface Props {
  project: Project;
  connection: Connection;
  isAdmin: boolean;
  /** The re-check on the vendor failed just now; this is the stored check. */
  stale: boolean;
  /** Runs the re-check again (StaleBanner's "Check again"); true when it went through this time.
   * `checking` while it runs. */
  onCheckAgain: () => Promise<boolean>;
  checking: boolean;
  /** Just back from changing repo access on GitHub. */
  updated: boolean;
}

/** A database's details card, admins only, and its form: the health banner can open it too. */
function useDetails(c: Connection, isAdmin: boolean) {
  const [editing, setEditing] = useState(false);
  const details = isAdmin && isCredentials(c.plugin_id) ? (c.credentials ?? null) : null;
  const edit = details
    ? () => {
        setEditing(true);
        document.getElementById("connection-details")?.scrollIntoView();
      }
    : null;
  return { details, editing, setEditing, edit };
}

/** Opens a token row's form, in its card. */
function useTokenEdit() {
  const [editing, setEditing] = useState(false);
  const edit = () => {
    setEditing(true);
    document.getElementById("connection-token")?.scrollIntoView();
  };
  return { editing, setEditing, edit };
}

/** Why the connection can't read: a database's health banner, a token row's, or the sign-in's
 * reconnect banner. */
function failingBanner(
  { connection: c, project, isAdmin, onCheckAgain, checking }: Props,
  {
    people,
    admins,
    edit,
    editToken,
  }: { people: Person[]; admins: string | null; edit: (() => void) | null; editToken: () => void },
) {
  if (!needsReconnect(c) && c.health !== "failed") return null;
  if (isTokenRow(c)) {
    return (
      <TokenHealthBanner
        connection={c}
        isAdmin={isAdmin}
        onPaste={editToken}
        onCheckAgain={() => void onCheckAgain()}
        checking={checking}
      />
    );
  }
  if (!isCredentials(c.plugin_id)) {
    return <ReconnectBanner connection={c} project={project} isAdmin={isAdmin} people={people} />;
  }
  return (
    <DatabaseHealthBanner
      connection={c}
      project={project}
      admins={admins}
      onChange={edit}
      onCheckAgain={() => void onCheckAgain()}
      checking={checking}
    />
  );
}

export function ConnectionView(props: Props) {
  const { project, connection: c, isAdmin, stale, updated, onCheckAgain, checking } = props;
  const people = usePeople().data ?? [];
  const title = useRef<HTMLHeadingElement>(null);
  const admins = adminNames(people);
  const { details, editing, setEditing, edit } = useDetails(c, isAdmin);
  const token = useTokenEdit();
  return (
    <Page width="flow">
      <ConnectionHeader
        connection={c}
        project={project}
        isAdmin={isAdmin}
        admins={admins}
        titleRef={title}
      />
      {stale && (
        <StaleBanner
          connection={c}
          checking={checking}
          // The banner goes once the re-check works: focus lands on the page's heading, not the body.
          onCheckAgain={() => {
            void onCheckAgain().then((fresh) => {
              if (fresh) title.current?.focus();
            });
          }}
        />
      )}
      {updated && !stale && (
        <Banner tone="success" title="Repository access changed on GitHub">
          <p>INCEPTIQ re-checked it just now: below is what the sign-in can read today.</p>
        </Banner>
      )}
      {failingBanner(props, { people, admins, edit, editToken: token.edit })}
      {c.missing.length > 0 && (
        <AccessRemovedBanner
          projectName={project.name}
          missing={c.missing}
          manageUrl={isAdmin ? c.manage_url : null}
          changeHref={isAdmin ? connectHref(c.plugin_id, "scope") : null}
        />
      )}
      <ConnectionStrip connection={c} />
      <ReadsFailedBanner connection={c} projectId={project.id} />
      {details && (
        <ConnectionDetailsCard
          connection={c}
          credentials={details}
          project={project}
          editing={editing}
          onEditing={setEditing}
        />
      )}
      {isTokenRow(c) && (
        <TokenCard connection={c} project={project} isAdmin={isAdmin} edit={token} />
      )}
      {isTickets(c.plugin_id) && (
        <HeldIssues
          connection={c}
          project={project}
          isAdmin={isAdmin}
          people={people}
          admins={admins}
          // Two frames on: after the picker's own focus restore, which, with the row's button gone,
          // lands on the page and would win the race under load.
          onSaved={() => {
            requestAnimationFrame(() => {
              requestAnimationFrame(() => title.current?.focus());
            });
          }}
        />
      )}
      <ResourcesCard connection={c} project={project} isAdmin={isAdmin} />
      <IntakeCard connection={c} project={project} isAdmin={isAdmin} people={people} />
      {isAdmin && <DisconnectCard connection={c} project={project} />}
    </Page>
  );
}
