import { describe, expect, it } from "vitest";
import { ZodError } from "zod";
import { ApiError } from "@/lib/api/client";
import { DB_CREDENTIALS } from "@/test/database-fixtures";
import {
  EMPTY_FORM,
  caKept,
  changedMarks,
  engineWords,
  formFrom,
  isCredentials,
  markOf,
  missingField,
  passwordRequired,
  readReason,
  requestOf,
  rowsWords,
  scriptText,
  setMark,
  sizeWords,
  tooBig,
  withEngine,
  type DbForm,
  type Words,
} from "./database-helpers";
import { failureCopy, healthCopy, refusalCopy, type Problem } from "./database-refusals";

const text = (words: Words) => words.map((w) => (typeof w === "string" ? w : w.code)).join("");
const FORM: DbForm = {
  ...EMPTY_FORM,
  engine: "mysql",
  host: "erp-uat.kestrel.example",
  port: "3306",
  database: "erp_demo",
  user: "iq_reader",
  password: "s3cret",
};
const problem = (reason: string, over: Partial<Problem> = {}): Problem => ({
  reason,
  code: null,
  privileges: [],
  fields: [],
  ...over,
});

describe("the credentials form", () => {
  it("is the database's, and no OAuth plugin's", () => {
    expect(isCredentials("database")).toBe(true);
    expect(isCredentials("github")).toBe(false);
  });

  it("moves the port with the engine until someone types their own", () => {
    expect(withEngine(EMPTY_FORM, "mysql").port).toBe("3306");
    expect(withEngine({ ...EMPTY_FORM, port: "6543" }, "mysql").port).toBe("6543");
    expect(withEngine(withEngine(EMPTY_FORM, "mysql"), "sqlite").port).toBe("");
  });

  it("asks for each empty field, a port in range, the password, and a file", () => {
    expect(missingField({ ...FORM, host: " " }, null)).toEqual({
      field: "host",
      message: "Enter the host.",
    });
    expect(missingField({ ...FORM, port: "70000" }, null)?.message).toBe(
      "Enter a port from 1 to 65535.",
    );
    expect(missingField({ ...FORM, password: "" }, null)).toEqual({
      field: "password",
      message: "Enter the password.",
    });
    expect(missingField({ ...EMPTY_FORM, engine: "sqlite" }, null)?.message).toBe(
      "Choose a SQLite file first.",
    );
    expect(missingField(FORM, null)).toBeNull();
  });

  it("keeps the stored password on edit only while the host and port are the same", () => {
    const stored = formFrom(DB_CREDENTIALS);
    expect(stored.password).toBe("");
    expect(passwordRequired(stored, stored)).toBe(false);
    expect(missingField(stored, stored)).toBeNull();
    expect(passwordRequired({ ...stored, host: "other.example" }, stored)).toBe(true);
    expect(passwordRequired({ ...stored, port: "3307" }, stored)).toBe(true);
    expect(missingField({ ...stored, port: "3307" }, stored)?.message).toBe(
      "Type the password again: it isn't sent to a new host.",
    );
    expect(passwordRequired(FORM, null)).toBe(true);
  });

  it("sends a blank password as no secret, a CA only with Verify, and a file alone for SQLite", () => {
    expect(requestOf({ ...FORM, password: "" }).secrets).toEqual({});
    expect(requestOf(FORM)).toEqual({
      config: {
        engine: "mysql",
        host: "erp-uat.kestrel.example",
        port: 3306,
        database: "erp_demo",
        user: "iq_reader",
        tls: "verify",
      },
      secrets: { password: "s3cret" },
      file: null,
    });
    expect(requestOf({ ...FORM, ca: "PEM" }).config.ca_pem).toBe("PEM");
    expect(requestOf({ ...FORM, ca: "PEM", tls: "require" }).config.ca_pem).toBeUndefined();
    const file = new File(["x"], "a.db");
    expect(requestOf({ ...FORM, engine: "sqlite", file })).toEqual({
      config: { engine: "sqlite" },
      secrets: {},
      file,
    });
    const bigquery = {
      ...EMPTY_FORM,
      engine: "bigquery" as const,
      project: "billing-project",
      dataset: "iq_synthetic_erp",
      location: "asia-south1",
    };
    expect(missingField(bigquery, null)).toBeNull();
    expect(passwordRequired(bigquery, null)).toBe(false);
    expect(requestOf(bigquery)).toEqual({
      config: {
        engine: "bigquery",
        project: "billing-project",
        dataset: "iq_synthetic_erp",
        location: "asia-south1",
      },
      secrets: {},
      file: null,
    });
  });

  it("keeps a stored CA only while the host, port and encryption are the same", () => {
    const stored = formFrom(DB_CREDENTIALS);
    expect(caKept(stored, stored, false)).toBeNull();
    expect(caKept(stored, null, true)).toBeNull();
    expect(caKept(stored, stored, true)).toBe(true);
    expect(caKept({ ...stored, host: "other.example" }, stored, true)).toBe(false);
    expect(caKept({ ...stored, port: "3307" }, stored, true)).toBe(false);
    expect(caKept({ ...stored, tls: "require" }, stored, true)).toBe(false);
  });

  it("fills the script with the database's name, or a stand-in", () => {
    expect(scriptText("mysql", "erp_demo")).toContain("GRANT SELECT, SHOW VIEW ON `erp_demo`.*");
    expect(scriptText("postgres", "")).toContain("GRANT CONNECT ON DATABASE your_database");
  });
});

describe("every refusal, in our words", () => {
  const cases: [Problem, string, string[]][] = [
    [
      problem("role_can_write", { privileges: ["INSERT"] }),
      "This user can change data, so nothing was saved",
      ["user"],
    ],
    [problem("auth_refused"), "The database refused the user or password", ["user", "password"]],
    [problem("unreachable"), "INCEPTIQ couldn't reach the database", ["host", "port"]],
    [problem("tls_failed"), "The encrypted connection failed", []],
    [
      problem("address_refused", { code: "private" }),
      "This host is on a private network",
      ["host"],
    ],
    [
      problem("address_refused", { code: "own_service" }),
      "This is one of INCEPTIQ's own services",
      ["host", "port"],
    ],
    [problem("address_refused", { code: "unresolved" }), "This host wasn't found", ["host"]],
    [problem("address_refused", { code: "tls_off" }), "Off is only for allow-listed networks", []],
    ...["loopback", "metadata", "link_local", "unspecified", "multicast", "reserved"].map(
      (code): [Problem, string, string[]] => [
        problem("address_refused", { code }),
        "INCEPTIQ won't connect to this address",
        ["host"],
      ],
    ),
  ];
  it.each(cases)("%o says %s, naming %o", (p, title, fields) => {
    const refusal = refusalCopy(p, FORM);
    expect(refusal).toMatchObject({ at: "banner", title, fields });
    expect(text(refusal.body)).toMatch(/Nothing was saved|privileges on erp_demo/);
  });

  it("names what the admin typed, never the server's words", () => {
    expect(text(refusalCopy(problem("unreachable"), FORM).body)).toContain(
      "Nothing answered at erp-uat.kestrel.example:3306 within 5 seconds.",
    );
    const write = refusalCopy(problem("role_can_write", { privileges: ["INSERT", "DROP"] }), FORM);
    expect(write).toMatchObject({ privileges: ["INSERT", "DROP"], script: true });
  });

  it("says a refused CA certificate under its field", () => {
    expect(refusalCopy(problem("invalid_field", { fields: ["ca_pem"] }), FORM)).toMatchObject({
      at: "field",
      fields: ["ca"],
      body: ["Paste the CA certificate as PEM, from -----BEGIN CERTIFICATE-----."],
    });
  });

  it("words a save that failed without a refusal by its status, never the server's text", () => {
    const api = (status: number) => new ApiError(status, "server words");
    for (const status of [404, 409, 411, 422, 500]) {
      expect(failureCopy(api(status))).not.toContain("server words");
      expect(failureCopy(api(status))).toMatch(/nothing was saved\.$/i);
    }
    expect(failureCopy(new ZodError([]))).toContain("didn't understand the answer");
    expect(failureCopy(new TypeError("fetch failed"))).toContain("couldn't be reached");
  });

  it("shows a field's refusal under it, and an unknown field as a banner", () => {
    expect(refusalCopy(problem("invalid_field", { fields: ["port"] }), FORM)).toMatchObject({
      at: "field",
      fields: ["port"],
      body: ["Enter a port from 1 to 65535."],
    });
    expect(refusalCopy(problem("invalid_field", { fields: ["host"] }), FORM).body[0]).toBe(
      "Enter a host name or an IP address, with no mysql:// or path.",
    );
    expect(refusalCopy(problem("invalid_field", { fields: ["address"] }), FORM)).toMatchObject({
      at: "banner",
      title: "The form didn't match this connection",
    });
    expect(refusalCopy(problem("invalid_field"), FORM).at).toBe("banner");
  });

  it.each([
    ["not_sqlite", "This isn't a SQLite database file."],
    ["wal", "This file is in WAL mode"],
    ["damaged", "The file is damaged"],
    ["no_tables", "The file has no tables"],
    ["something_new", "This file couldn't be read as a SQLite database."],
  ])("says a file's %s under the drop", (code, words) => {
    const refusal = refusalCopy(problem("bad_file", { code }), FORM);
    expect(refusal.at).toBe("file");
    expect(text(refusal.body)).toContain(words);
    expect(text(refusal.body)).toContain("Nothing was saved.");
  });

  it("says a file over the limit and its size", () => {
    expect(text(tooBig(23 * 1024 * 1024))).toBe(
      "This file is 23.0 MB; the limit is 20 MB. A database this size belongs on a Postgres or MySQL server. Nothing was saved.",
    );
  });
});

describe("the connection page's words", () => {
  const who = {
    user: "iq_reader",
    address: "erp:3306",
    database: "erp_demo",
    at: "11:02",
    projectName: "Commission FY27",
  };
  it("words each failed health check", () => {
    expect(text(healthCopy("auth_refused", who).body)).toContain(
      "The database refused iq_reader's password at the 11:02 check.",
    );
    expect(text(healthCopy("unreachable", who).body)).toContain("Nothing answered at erp:3306");
    expect(text(healthCopy("tls_failed", who).body)).toContain("encrypted connection failed");
    expect(text(healthCopy("address_refused", who).body)).toContain("won't connect to");
    expect(text(healthCopy(null, who).body)).toContain("stopped answering at the 11:02 check");
    expect(healthCopy("role_can_write", who)).toMatchObject({
      title: "The database user can now change data",
      privileges: true,
    });
    expect(text(healthCopy("role_can_write", who).body)).toContain("could change data in erp_demo");
  });

  it("words each read's code, and none for no code", () => {
    expect(readReason(null)).toBeNull();
    for (const code of [
      "schema_changed",
      "timeout",
      "not_found",
      "auth_refused",
      "unreachable",
      "out_of_scope",
      "x",
    ]) {
      expect(readReason(code)).toMatch(/\.$/);
    }
  });

  it("says rows, sizes and engines plainly", () => {
    expect(rowsWords(3240)).toBe("about 3,240 rows");
    expect(rowsWords(1)).toBe("about 1 row");
    expect(rowsWords(5, true)).toBe("5 rows");
    expect(rowsWords(null)).toBe("rows not estimated");
    expect(sizeWords(4_404_019)).toBe("4.2 MB");
    expect(sizeWords(2048)).toBe("2 KB");
    expect(engineWords(DB_CREDENTIALS)).toEqual({
      name: "MariaDB 11.4",
      note: "connects as MySQL",
    });
    expect(engineWords({ ...DB_CREDENTIALS, server_version: null })).toEqual({
      name: "MySQL",
      note: null,
    });
  });
});

describe("personal-data marks", () => {
  const email = { name: "email", suggested: true, sensitive: true };
  const rate = { name: "rate", suggested: false, sensitive: false };
  it("keeps only the admin's overrides of the suggestion", () => {
    let marks = setMark([], { table: "t", column: "rate", sensitive: true, suggested: false });
    expect(marks).toEqual([{ table: "t", column: "rate", sensitive: true }]);
    expect(markOf(marks, "t", rate)).toBe(true);
    marks = setMark(marks, { table: "t", column: "rate", sensitive: false, suggested: false });
    expect(marks).toEqual([]);
    expect(markOf(marks, "t", email)).toBe(true);
  });

  it("counts what changed since the read, by table", () => {
    const tables = [{ ref: "erp.tabX", columns: [email, rate] }];
    expect(changedMarks([], tables)).toEqual({ count: 0, tables: [] });
    const marks = [{ table: "erp.tabX", column: "email", sensitive: false }];
    expect(changedMarks(marks, tables)).toEqual({ count: 1, tables: ["tabX"] });
  });
});
