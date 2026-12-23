// Every refused credentials form and every failed health check, in the approved design's words
// (ADR 0013 §2, §9). The API sends a reason and a
// code, never the server's text; the host, port, database and user are what the admin typed. Pure.
import { ZodError } from "zod";
import { ApiError } from "@/lib/api/client";
import { formatClock } from "@/lib/dates";
import type { Connection } from "./api";
import { formFrom, type DbForm, type Field, type Words } from "./database-helpers";

/** A 422 `credentials_refused`, as database-api.ts parses it. */
export interface Problem {
  reason: string;
  code: string | null;
  privileges: string[];
  /** For `invalid_field`: the fields the server named. */
  fields: string[];
}

export interface Refusal {
  /** "banner": the card's danger banner; "field" and "file": inline, under what it names. */
  at: "banner" | "field" | "file";
  title: string;
  body: Words;
  /** The fields marked invalid, pointing at the message. */
  fields: Field[];
  /** `role_can_write`: the privileges as tags, and the script, open. */
  privileges: string[];
  script: boolean;
}

const SAVED = " Nothing was saved.";
const banner = (title: string, body: Words, fields: Field[] = []): Refusal => ({
  at: "banner",
  title,
  body,
  fields,
  privileges: [],
  script: false,
});

const ADDRESS_ANYWHERE: Words = [
  " Use the address the database is reached at from outside.",
  SAVED,
];

function addressRefused(code: string | null, f: DbForm): Refusal {
  const host = { code: f.host };
  switch (code) {
    case "private":
      return banner(
        "This host is on a private network",
        [
          host,
          " points to a private address. INCEPTIQ connects to a private network only when its operator allow-lists it. Use the address the database is reached at from outside, or ask your INCEPTIQ operator to allow-list its network.",
          SAVED,
        ],
        ["host"],
      );
    case "own_service":
      return banner(
        "This is one of INCEPTIQ's own services",
        [
          { code: `${f.host}:${f.port}` },
          " is where INCEPTIQ keeps its own data, so it's refused. Connect your business's database instead.",
          SAVED,
        ],
        ["host", "port"],
      );
    case "unresolved":
      return banner(
        "This host wasn't found",
        [
          "No address answers to ",
          host,
          ". Check the spelling, and that the name resolves from outside your network.",
          SAVED,
        ],
        ["host"],
      );
    case "tls_off":
      return banner("Off is only for allow-listed networks", [
        host,
        " isn't on a network INCEPTIQ's operator allow-listed, so the connection must be encrypted. Choose Verify, or Require.",
        SAVED,
      ]);
    default:
      // loopback, metadata, link_local, unspecified, multicast, reserved, and any code added later.
      return banner(
        "INCEPTIQ won't connect to this address",
        [
          host,
          " points to an address INCEPTIQ never connects to: its own machine, a link-local address or the cloud's metadata server.",
          ...ADDRESS_ANYWHERE,
        ],
        ["host"],
      );
  }
}

const FILE_WORDS: Record<string, string> = {
  not_sqlite:
    "This isn't a SQLite database file. Choose the database file itself (often .sqlite or .db).",
  damaged: "The file is damaged: SQLite's own check failed. Upload a fresh copy.",
  no_tables: "The file has no tables, so there's nothing to read.",
};

function badFile(code: string | null): Refusal {
  const body: Words =
    code === "wal"
      ? [
          "This file is in WAL mode, so recent changes may sit in a separate ",
          { code: "-wal" },
          " file. Run ",
          { code: "PRAGMA wal_checkpoint(TRUNCATE); PRAGMA journal_mode=DELETE;" },
          " on it, then upload it again.",
          SAVED,
        ]
      : [
          `${(code && FILE_WORDS[code]) ?? "This file couldn't be read as a SQLite database."}${SAVED}`,
        ];
  return { at: "file", title: "", body, fields: ["file"], privileges: [], script: false };
}

const FIELD_WORDS: Partial<Record<string, string>> = {
  port: "Enter a port from 1 to 65535.",
  host: "Enter a host name or an IP address, with no mysql:// or path.",
  database: "Enter a database name, with no control characters.",
  user: "Enter a user name, with no control characters.",
  password: "Type the password again: it isn't sent to a new host.",
  ca: "Paste the CA certificate as PEM, from -----BEGIN CERTIFICATE-----.",
};
/** The API's field names, where they differ from the form's. */
const FIELD_OF: Record<string, string> = { ca_pem: "ca" };

function invalidField(names: string[]): Refusal {
  const fields = names.map((f) => FIELD_OF[f] ?? f);
  const known = fields.filter((f): f is Field => f in FIELD_WORDS);
  const first = known[0];
  if (!first || known.length !== fields.length) {
    return banner("The form didn't match this connection", [
      `Reload the page and try again.${SAVED}`,
    ]);
  }
  return {
    at: "field",
    title: "",
    body: [FIELD_WORDS[first] ?? ""],
    fields: [first],
    privileges: [],
    script: false,
  };
}

/** What a refused form says, and where. */
export function refusalCopy(problem: Problem, f: DbForm): Refusal {
  switch (problem.reason) {
    case "role_can_write":
      return {
        ...banner(
          "This user can change data, so nothing was saved",
          [
            "INCEPTIQ connects only as a user that can read. ",
            { code: f.user },
            " holds these privileges on ",
            { code: f.database },
            ":",
          ],
          ["user"],
        ),
        privileges: problem.privileges,
        script: true,
      };
    case "auth_refused":
      return banner(
        "The database refused the user or password",
        [
          "Check both, and that this user may connect from outside: a MySQL user is tied to where it connects from, such as ",
          { code: "'iq_reader'@'%'" },
          `.${SAVED}`,
        ],
        ["user", "password"],
      );
    case "unreachable":
      return banner(
        "INCEPTIQ couldn't reach the database",
        [
          "Nothing answered at ",
          { code: `${f.host}:${f.port}` },
          " within 5 seconds. Check the host and port, that the database accepts connections from outside its network, and that its firewall lets INCEPTIQ in; your INCEPTIQ operator can tell you the address it connects from.",
          SAVED,
        ],
        ["host", "port"],
      );
    case "tls_failed":
      return banner("The encrypted connection failed", [
        "The certificate for ",
        { code: f.host },
        " couldn't be verified, or the server doesn't offer TLS. If it's signed by your own authority, add its CA certificate. Require encrypts without checking, but a server pretending to be yours wouldn't be noticed.",
        SAVED,
      ]);
    case "address_refused":
      return addressRefused(problem.code, f);
    case "bad_file":
      return badFile(problem.code);
    case "invalid_field":
      return invalidField(problem.fields);
    default:
      return banner("The database refused the connection", [
        `Check the details and try again.${SAVED}`,
      ]);
  }
}

/** A failed health check on the connection page, for admins (the API sends the code to them). */
export function healthCopy(
  code: string | null,
  {
    user,
    address,
    database,
    at,
    projectName,
  }: { user: string; address: string; database: string; at: string; projectName: string },
): { title: string; body: Words; privileges: boolean } {
  if (code === "role_can_write") {
    return {
      title: "The database user can now change data",
      body: [
        `At the ${at} check, `,
        { code: user },
        " could change data in ",
        { code: database },
        ", so INCEPTIQ stopped using it: a stored user that can write is refused. Remove these privileges, or enter a read-only user. Until then, simulations use generated records.",
      ],
      privileges: true,
    };
  }
  const why: Words =
    code === "auth_refused"
      ? [
          "The database refused ",
          { code: user },
          `'s password at the ${at} check. If it was changed, enter the new one.`,
        ]
      : code === "unreachable"
        ? ["Nothing answered at ", { code: address }, ` at the ${at} check.`]
        : code === "tls_failed"
          ? [`The encrypted connection failed at the ${at} check.`]
          : code === "address_refused"
            ? ["The host now points to an address INCEPTIQ won't connect to."]
            : [`The database stopped answering at the ${at} check.`];
  return {
    title: "INCEPTIQ can't read the database",
    body: [
      ...why,
      " Until then, simulations in ",
      projectName,
      " use generated records instead of its rows. Nothing is lost: what was already read stays, marked out of date.",
    ],
    privileges: false,
  };
}

/** A save that failed without a refusal, in fixed words by its status: never the server's text. */
export function failureCopy(error: unknown): string {
  if (error instanceof ZodError) {
    return "INCEPTIQ didn't understand the answer. Reload the page to see whether the details were saved.";
  }
  if (!(error instanceof ApiError)) {
    return "INCEPTIQ couldn't be reached. Check your connection and try again; nothing was saved.";
  }
  switch (error.status) {
    case 404:
      return "The database integration isn't enabled in this deployment, or the project has gone. Nothing was saved.";
    case 409:
      return "This integration doesn't connect by a form. Reload the page; nothing was saved.";
    case 411:
    case 422:
      return "The form didn't match this connection. Reload the page and try again; nothing was saved.";
    default:
      return `The details couldn't be saved (HTTP ${String(error.status)}). Try again in a moment; nothing was saved.`;
  }
}

/** A connection's failed health check, from what the admin typed; non-admins aren't sent it, and
 * read the general case. */
export function connectionHealth(c: Connection, projectName: string) {
  const form = c.credentials ? formFrom(c.credentials) : null;
  return healthCopy(c.credentials?.health_code ?? null, {
    user: form?.user || (c.account ?? "the database user"),
    address: form ? `${form.host}:${form.port}` : "the server",
    database: form?.database || "the database",
    at: c.checked_at ? formatClock(c.checked_at) : "last",
    projectName,
  });
}
