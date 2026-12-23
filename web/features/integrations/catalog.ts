// The store's catalog. The API leaves the catalog out, so the tiles' copy lives here; an installed
// plugin's capabilities and whether it's enabled come from its manifest instead. What connects today
// comes first, then the roadmap. Each sign-in line names who you sign in with, in plain words.
import {
  Building2,
  Code,
  KeyRound,
  Lock,
  Monitor,
  Table2,
  Ticket,
  type LucideIcon,
} from "@/ui/icons";
import type { Capability } from "@/ui/store-tile";

export type Category = "code" | "tickets" | "crm" | "planning" | "database";

export const CATEGORIES: { id: Category; label: string }[] = [
  { id: "code", label: "Code" },
  { id: "tickets", label: "Tickets" },
  { id: "crm", label: "CRM" },
  { id: "planning", label: "Planning" },
  { id: "database", label: "Database" },
];

type Arrival = "available" | "roadmap";

export interface CatalogEntry {
  id: string;
  name: string;
  category: Category;
  description: string;
  caps: Capability[] | null;
  auth: string;
  arrival: Arrival;
  /** "credentials": an admin fills in a form that saving tests (ADR 0013 §2), in place of the sign-in
   * on the vendor. Absent: OAuth. */
  connect?: "credentials";
  /** What a connection reads, for the connect flow and the connection page. Available entries only. */
  reads?: Reads;
  /** Who the sign-in is with, when it isn't the plugin's own name: "Sign in with Microsoft". */
  signInWith?: string;
  /** A token an admin pastes, beside the sign-in, when the manifest's `fallback_auth` is `api_key`
   * (ADR 0019 §11). The form is the same for any plugin; only these words differ. */
  token?: TokenCopy;
}

/** A token connection's words: the form's two fields, its refusals and the connection page's. */
export interface TokenCopy {
  /** The fields (the API's keys), and the form's lines before "Everyone in … uses this connection". */
  account: { key: string; label: string; hint: string };
  secret: { key: string; label: string; hint: string };
  intro: string[];
  /** `auth_refused`, the account field's `invalid_field` and `unreachable`, in our words. */
  refused: string;
  unknownAccount: string;
  unreachable: string;
  /** The failure step's lead-in to its link, "use a … instead". */
  failed: string;
  /** A failed check's banner: the token refused, the vendor silent, or (for non-admins) either. */
  dead: Record<"refused" | "unanswered" | "unknown", { title: string; body: string }>;
}

/** What any connection is spoken of in: "repo" / "repos", and what requests can't read without it. */
export interface Nouns {
  one: string;
  many: string;
  /** "code": "requests can't read code until…". */
  what: string;
}

/** A [title, hint] pair, for one option of a choice. */
interface Option {
  title: string;
  hint: string;
}

/** One plugin's connect flow, in words (the oauth-connect design, applied to every plugin):
 * the same three steps for all, so a plugin that connects needs only this. */
export interface Reads extends Nouns {
  /** Where to revoke the sign-in at the vendor: we revoke nothing (ADR 0003, consequences). */
  revoke: string;
  /** "Sign in with …": what the sign-in grants, one line each, before "Everyone in … uses this". */
  grants: { icon: LucideIcon; text: string }[];
  /** "Connected as … · <prefix> <tenant>": who signed in, and where the sign-in reads. The login's
   * row reads "<Name> account". */
  account: {
    /** The connection's `tenant`, as a row's label ("Installed on") and a phrase's word ("on");
     * `plural` labels a tenant that lists several ("Sites"). */
    where: { label: string; plural?: string; prefix: string };
    /** Shown when the vendor didn't say where (rows stored before it did, until a reconnect). */
    unknown: string;
    /** "Wrong account or tenant?" */
    wrong: string;
  };
  /** The scope step's list: flat by ref (any plugin's default), or grouped by workspace. */
  checklist: "list" | "grouped";
  /** One resource as listed: its icon, the attribute that names it (null: its ref, in code), and
   * the one that says where it lives (the branch, the workspace). */
  item: { icon: LucideIcon; name: string | null; where: string };
  /** "One, several or all": offered where "all" is safe. A planning connection never offers it:
   * its token can read colleagues' models (ADR 0006 §8). */
  all?: { pick: Option; all: (n: number) => Option };
  /** "This account can't read any …": what to do instead. */
  empty: string;
  /** "Grant repos on GitHub": the empty state's link to the vendor's page for it (`manage_url`). */
  grantMore?: string;
  /** Reconnect and Sign in again's label, when the vendor's page does more than sign in: GitHub's
   * opens its install page, where the repositories are chosen. */
  reconnect?: string;
}

type Slot = "config" | "transactions" | "probe" | "webhooks" | "writeback";

/** The five slots, each a value ("Yes", "Issues"…) or "No" when left out. */
const caps = (slots: Partial<Record<Slot, string>>): Capability[] => [
  { name: "Config", value: slots.config ?? null },
  { name: "Transactions", value: slots.transactions ?? null },
  { name: "Probe", value: slots.probe ?? null },
  { name: "Webhooks", value: slots.webhooks ?? null },
  { name: "Writeback", value: slots.writeback ?? null },
];

export const CATALOG: CatalogEntry[] = [
  {
    id: "github",
    name: "GitHub",
    category: "code",
    description:
      "Indexes code, CODEOWNERS and commit history to find what a change touches and who owns it.",
    caps: caps({ config: "Yes" }), // replaced by the manifest's, when installed
    auth: "Sign in with GitHub · read-only",
    arrival: "available",
    reads: {
      one: "repo",
      many: "repos",
      what: "code",
      revoke: "To revoke it there too, remove INCEPTIQ under your GitHub settings, Applications.",
      grants: [
        { icon: Lock, text: "Read-only: INCEPTIQ reads the repos you pick and changes nothing." },
        {
          icon: Building2,
          text: "You'll pick repositories on GitHub. If INCEPTIQ is already installed, choose Configure, then Save.",
        },
      ],
      account: {
        where: { label: "Installed on", prefix: "on" },
        unknown: "GitHub didn't say where INCEPTIQ is installed. Sign in again.",
        wrong: "Wrong account?",
      },
      checklist: "list",
      item: { icon: Code, name: null, where: "default_branch" },
      all: {
        pick: {
          title: "Only the repos I pick",
          hint: "Repos granted on GitHub later aren't added until you pick them.",
        },
        all: (n) => ({
          title: `All ${String(n)}, and any granted later`,
          hint: "Follows what GitHub lets INCEPTIQ read.",
        }),
      },
      empty: "Sign in again with an account that can read the project's repos.",
      grantMore: "Grant repos on GitHub",
      reconnect: "Choose repositories on GitHub",
    },
  },
  {
    id: "azure_devops",
    name: "Azure DevOps",
    category: "code",
    description:
      "Indexes code and commit history to find what a change touches and who has worked on it.",
    caps: caps({ config: "Yes" }),
    auth: "Sign in with Microsoft · or a personal access token",
    arrival: "available",
    signInWith: "Microsoft",
    reads: {
      one: "repo",
      many: "repos",
      what: "code",
      revoke:
        "To revoke it there too, remove INCEPTIQ under your Microsoft account, Apps, or revoke the token in Azure DevOps.",
      grants: [
        { icon: Lock, text: "Read-only: INCEPTIQ reads the repos you pick and changes nothing." },
        {
          icon: Building2,
          text: "One sign-in reaches every organization your account can read; you pick the repos next.",
        },
      ],
      account: {
        where: { label: "Organization", plural: "Organizations", prefix: "in" },
        unknown: "Azure DevOps didn't say which organizations this account reads. Sign in again.",
        wrong: "Wrong account?",
      },
      checklist: "grouped",
      item: { icon: Code, name: "repo", where: "project_name" },
      empty: "Sign in again with an account that can read the project's repos.",
    },
    token: {
      account: {
        key: "organization",
        label: "Organization",
        hint: "The name after dev.azure.com/",
      },
      secret: {
        key: "pat",
        label: "Personal access token",
        hint: "Create one under User settings, Personal access tokens, with Code (Read) only.",
      },
      intro: [
        "For when Microsoft sign-in isn't available. INCEPTIQ reads as the person who made the token, and can't renew it: paste a new one before it expires.",
        "Read-only: INCEPTIQ reads the repos you pick and changes nothing.",
      ],
      refused:
        "Azure DevOps refused this token. Check it's for this organization, has Code (Read) and hasn't expired.",
      unknownAccount: "No organization by that name.",
      unreachable: "Azure DevOps didn't answer. Try again.",
      failed: "If your organization needs an administrator to approve INCEPTIQ,",
      dead: {
        refused: {
          title: "Azure DevOps refused the token",
          body: "It may have expired or been revoked. Paste a new one.",
        },
        unanswered: {
          title: "Azure DevOps didn't answer",
          body: "The token wasn't refused. Check again; what was read stays, marked out of date.",
        },
        unknown: {
          title: "INCEPTIQ can't read Azure DevOps",
          body: "The token was refused or Azure DevOps didn't answer. Ask an admin to paste a new token.",
        },
      },
    },
  },
  {
    id: "anaplan",
    name: "Anaplan",
    category: "planning",
    description:
      "Reads the comp and forecast models' line items and actions, and probes a sandbox copy of a model.",
    caps: caps({ config: "Yes", probe: "Sandbox" }),
    auth: "Sign in with Anaplan · read-only",
    arrival: "available",
    reads: {
      one: "model",
      many: "models",
      what: "models",
      revoke: "To revoke it there too, ask your Anaplan administrator.",
      grants: [
        { icon: Lock, text: "Read-only: INCEPTIQ reads the models you pick and changes nothing." },
      ],
      account: {
        where: { label: "Tenant", prefix: "tenant" },
        unknown: "Anaplan didn't say which tenant this is. Check the account before you pick.",
        wrong: "Wrong account or tenant?",
      },
      checklist: "grouped",
      item: { icon: Monitor, name: "model_name", where: "workspace_name" },
      empty: "Sign in again with an account that can see the sandbox models.",
    },
  },
  {
    id: "jira",
    name: "Jira",
    category: "tickets",
    description:
      "Reads a project's issues and components, and makes requests from the issues that match your filter.",
    caps: caps({ transactions: "Issues", webhooks: "Later", writeback: "Later" }),
    auth: "Sign in with Atlassian · read-only",
    arrival: "available",
    reads: {
      one: "project",
      many: "projects",
      what: "issues",
      revoke:
        "To revoke it there too, remove INCEPTIQ under your Atlassian account settings, Connected apps.",
      grants: [
        {
          icon: Lock,
          text: "Read-only: INCEPTIQ reads the projects you pick and changes nothing.",
        },
      ],
      account: {
        where: { label: "Site", plural: "Sites", prefix: "on" },
        unknown: "Jira didn't say which site this is. Sign in again to check.",
        wrong: "Wrong account or site?",
      },
      checklist: "grouped",
      item: { icon: Ticket, name: "project_name", where: "site_url" },
      empty: "Sign in again with an account that can browse the project's Jira projects.",
    },
  },
  {
    // The approved database-connect design (ADR 0013 §9).
    id: "database",
    name: "Database",
    category: "database",
    description:
      "Indexes the tables and columns of Postgres, MySQL, SQLite or a GCP BigQuery dataset. PROTOLAB reads fresh rows only when it simulates a change.",
    caps: caps({ config: "Schema" }),
    auth: "A read-only database user · SQLite file · or GCP runtime identity",
    arrival: "available",
    connect: "credentials",
    reads: {
      one: "table",
      many: "tables",
      what: "tables",
      revoke: "To revoke it there too, drop the read-only user on the database.",
      // The credentials form's intro lines, before "Everyone in … uses this connection".
      grants: [
        {
          icon: Lock,
          text: "INCEPTIQ reads the tables' structure now, and rows only when PROTOLAB simulates. It never writes.",
        },
        {
          icon: KeyRound,
          text: "Use a read-only user. Saving tests the connection and checks the user can only read; a user that can change data is refused.",
        },
      ],
      account: {
        where: { label: "Server", prefix: "" },
        unknown: "The database didn't say where it is. Change the details to check.",
        wrong: "Wrong database?",
      },
      checklist: "grouped",
      item: { icon: Table2, name: null, where: "schema" },
      empty:
        "This user can't read any tables. Grant it SELECT on the tables INCEPTIQ should read, then change the details to test it again.",
    },
  },
  {
    id: "salesforce",
    name: "Salesforce",
    category: "crm",
    description:
      "Accounts, opportunities and their history, through Google Integration Connectors.",
    caps: null,
    auth: "Through Google Integration Connectors",
    arrival: "roadmap",
  },
  {
    id: "servicenow",
    name: "ServiceNow",
    category: "tickets",
    description: "Change requests and incidents, through Google Integration Connectors.",
    caps: null,
    auth: "Through Google Integration Connectors",
    arrival: "roadmap",
  },
];
