import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DB_CREDENTIALS, DB_FRESH, DB_INTEGRATION, DB_ON, TABLES } from "@/test/database-fixtures";
import { AS_EDITOR, INTEGRATIONS } from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { at, nav } from "@/test/navigation";
import { useQueryClient } from "@/lib/query";
import { renderApp } from "@/test/render";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

afterEach(() => {
  nav.push.mockClear();
});

const integrations = [...INTEGRATIONS, DB_INTEGRATION];
const CREDENTIALS = "/api/projects/:pid/connections/database/credentials";
const refuse = (body: object, status = 422) =>
  http.post(CREDENTIALS, () =>
    HttpResponse.json(
      { type: "credentials_refused", privileges: [], errors: [], detail: "x", ...body },
      { status },
    ),
  );

async function fillServer(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("radio", { name: "MySQL" }));
  await user.type(screen.getByLabelText("Host"), "erp-uat.kestrel.example");
  await user.type(screen.getByLabelText("Database"), "erp_demo");
  await user.type(screen.getByLabelText("User"), "erp_app");
  await user.type(screen.getByLabelText("Password"), "s3cret");
}

/** Reads the app's query client, to look inside its caches. */
type Client = ReturnType<typeof useQueryClient>;
const seen: { client: Client | null } = { client: null };
function Probe({ onClient }: { onClient: (client: Client) => void }) {
  const client = useQueryClient();
  useEffect(() => {
    onClient(client);
  }, [client, onClient]);
  return null;
}

describe("Connect a database", () => {
  it("connects BigQuery with the deployment identity and sends no key", async () => {
    serve({ connections: [], integrations });
    let sent: FormData | null = null;
    server.use(
      http.post(CREDENTIALS, async ({ request }) => {
        sent = await request.formData();
        return HttpResponse.json(DB_FRESH);
      }),
    );
    at("/integrations/?connect=database&step=signin");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { name: /Which database/ });
    await user.click(screen.getByRole("radio", { name: "BigQuery" }));
    expect(screen.queryByLabelText("Host")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("GCP project"), "billing-project");
    await user.type(screen.getByLabelText("Dataset"), "iq_synthetic_erp");
    expect(screen.getByLabelText("Location")).toHaveValue("US");
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    await waitFor(() => {
      expect(nav.push).toHaveBeenCalled();
    });
    const form = sent as FormData | null;
    expect(JSON.parse(form?.get("config") as string)).toEqual({
      engine: "bigquery",
      project: "billing-project",
      dataset: "iq_synthetic_erp",
      location: "US",
    });
    expect(form?.has("secrets")).toBe(false);
    expect(form?.has("file")).toBe(false);
  });

  it("never keeps the password in the query caches", async () => {
    serve({ connections: [], integrations });
    server.use(http.post(CREDENTIALS, () => HttpResponse.json(DB_FRESH)));
    at("/integrations/?connect=database&step=signin");
    const user = userEvent.setup();
    renderApp(
      <>
        <IntegrationsPage />
        <Probe
          onClient={(c) => {
            seen.client = c;
          }}
        />
      </>,
    );
    await screen.findByRole("heading", { name: /Which database/ });
    await fillServer(user);
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    await waitFor(() => {
      expect(nav.push).toHaveBeenCalled();
    });
    const { client } = seen;
    const mutations = client?.getMutationCache().getAll() ?? [];
    expect(JSON.stringify(mutations.map((m) => m.state))).not.toContain("s3cret");
    expect(mutations.every((m) => m.state.variables === undefined)).toBe(true);
    expect(
      JSON.stringify(
        client
          ?.getQueryCache()
          .getAll()
          .map((q) => q.state.data),
      ),
    ).not.toContain("s3cret");
  });

  it("opens a refused CA certificate's field, marks it, and puts focus there", async () => {
    serve({ connections: [], integrations });
    server.use(refuse({ reason: "invalid_field", errors: [{ field: "ca_pem", message: "x" }] }));
    at("/integrations/?connect=database&step=signin");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { name: /Which database/ });
    await fillServer(user);
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    const ca = await screen.findByLabelText("CA certificate (PEM)");
    expect(ca).toBeVisible();
    expect(
      screen.getByText("Paste the CA certificate as PEM, from -----BEGIN CERTIFICATE-----."),
    ).toHaveAttribute("id", "db-ca-error");
    expect(ca).toHaveAttribute("aria-invalid", "true");
    expect(ca).toHaveAttribute("aria-errormessage", "db-ca-error");
    await waitFor(() => {
      expect(ca).toHaveFocus();
    });
  });

  it("asks for the details, saving tests them, and goes on to the tables", async () => {
    serve({ connections: [], integrations });
    let sent: FormData | null = null;
    server.use(
      http.post(CREDENTIALS, async ({ request }) => {
        sent = await request.formData();
        return HttpResponse.json(DB_FRESH);
      }),
    );
    at("/integrations/?connect=database&step=signin");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    expect(
      await screen.findByRole("heading", { name: "Which database does Commission FY27 read?" }),
    ).toHaveFocus();
    const steps = screen.getByRole("list", { name: "Connect Database, 3 steps" });
    expect(steps).toHaveTextContent("Connection details");
    expect(steps).toHaveTextContent("Tables for Commission FY27");
    expect(screen.getByText(/Use a read-only user/)).toBeVisible();
    // The empty form says what's missing, on the field, before anything is sent.
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    expect(await screen.findByText("Enter the host.")).toBeVisible();
    expect(screen.getByLabelText("Host")).toHaveFocus();
    await fillServer(user);
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    await waitFor(() => {
      expect(nav.push).toHaveBeenCalledWith("/integrations/?connect=database&step=scope");
    });
    const form = sent as FormData | null;
    expect(JSON.parse(form?.get("config") as string)).toMatchObject({
      engine: "mysql",
      port: 3306,
      tls: "verify",
    });
    expect(JSON.parse(form?.get("secrets") as string)).toEqual({ password: "s3cret" });
  });

  it("refuses a user that can write: everything stays, focus is on why, with the script", async () => {
    serve({ connections: [], integrations });
    server.use(refuse({ reason: "role_can_write", privileges: ["INSERT", "DROP"] }));
    at("/integrations/?connect=database&step=signin");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { name: /Which database/ });
    await fillServer(user);
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    const banner = await screen.findByRole("alert");
    expect(banner).toHaveTextContent("This user can change data, so nothing was saved");
    expect(banner).toHaveTextContent("erp_app holds these privileges on erp_demo");
    await waitFor(() => {
      expect(banner).toHaveFocus();
    });
    expect(within(banner).getByRole("list", { name: "Privileges found" })).toHaveTextContent(
      "INSERTDROP",
    );
    expect(within(banner).getByLabelText(/The script for a read-only user/)).toHaveTextContent(
      "ON `erp_demo`.*",
    );
    expect(screen.getByLabelText("User")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Password")).toHaveValue("s3cret");
    expect(nav.push).not.toHaveBeenCalled();
  });

  it("shows a refused port under its field, and a file's refusal under the drop", async () => {
    serve({ connections: [], integrations });
    server.use(refuse({ reason: "invalid_field", errors: [{ field: "port", message: "x" }] }));
    at("/integrations/?connect=database&step=signin");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await screen.findByRole("heading", { name: /Which database/ });
    await fillServer(user);
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    expect(await screen.findByText("Enter a port from 1 to 65535.")).toBeVisible();
    await waitFor(() => {
      expect(screen.getByLabelText("Port")).toHaveFocus();
    });
    server.use(refuse({ reason: "bad_file", code: "no_tables" }));
    await user.click(screen.getByRole("radio", { name: "SQLite" }));
    expect(screen.queryByLabelText("Host")).not.toBeInTheDocument();
    await user.upload(screen.getByLabelText("Database file"), new File(["x"], "kestrel.db"));
    expect(screen.getByText("kestrel.db")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    expect(await screen.findByText(/The file has no tables/)).toBeVisible();
    expect(screen.getByLabelText("Database file")).toHaveAttribute("aria-invalid", "true");
  });
});

describe("The database's connection page", () => {
  it("lets an admin change the details, keeping a blank password", async () => {
    serve({ connections: [DB_ON], integrations, tables: TABLES });
    let sent: FormData | null = null;
    server.use(
      http.post(CREDENTIALS, async ({ request }) => {
        sent = await request.formData();
        return HttpResponse.json(DB_ON);
      }),
    );
    at("/integrations/?connection=con_db");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const card = (await screen.findByRole("heading", { name: "Connection details" })).closest(
      "[data-variant]",
    ) as HTMLElement;
    expect(within(card).getByText("MariaDB 11.4")).toBeVisible();
    expect(
      await within(card).findByText(/never shown again · set by Sofia Lindqvist/),
    ).toBeVisible();
    await user.click(within(card).getByRole("button", { name: "Change details" }));
    expect(screen.getByText(/MariaDB 11.4.*For another engine, disconnect/)).toBeVisible();
    expect(screen.getByLabelText("Password")).toHaveAttribute(
      "placeholder",
      "Leave blank to keep the stored password",
    );
    await user.click(screen.getByRole("button", { name: "Test and save" }));
    expect(
      await screen.findByText("Saved. The connection was tested and still reads only."),
    ).toBeVisible();
    const form = sent as FormData | null;
    expect(form?.has("secrets")).toBe(false);
  });

  it("keeps a stored CA on edit, until the host changes", async () => {
    serve({
      connections: [{ ...DB_ON, credentials: { ...DB_CREDENTIALS, ca_set: true } }],
      integrations,
      tables: TABLES,
    });
    at("/integrations/?connection=con_db");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Change details" }));
    expect(screen.getByRole("heading", { name: "Connection details" })).toHaveFocus();
    expect(screen.getByLabelText("CA certificate (PEM)")).toBeVisible();
    expect(
      screen.getByText("A CA certificate is stored and kept; paste another to replace it."),
    ).toBeVisible();
    await user.clear(screen.getByLabelText("Host"));
    await user.type(screen.getByLabelText("Host"), "other.kestrel.example");
    expect(screen.getByText(/Paste the CA certificate again/)).toBeVisible();
  });

  it("tells non-admins who can fix a database it can't read, with no actions", async () => {
    serve({
      status: { user: "aisha.karim", role: "editor" },
      connections: [AS_EDITOR({ ...DB_ON, health: "failed" })],
      integrations,
    });
    at("/integrations/?connection=con_db");
    renderApp(<IntegrationsPage />, { role: "editor", user: "aisha.karim" });
    const banner = (await screen.findByText("INCEPTIQ can't read the database")).closest(
      "[role=alert]",
    );
    await waitFor(() => {
      expect(banner).toHaveTextContent("Only an admin can change it: Sofia Lindqvist.");
    });
    expect(
      screen.queryByRole("button", { name: "Change connection details" }),
    ).not.toBeInTheDocument();
  });

  it("shows editors each table's status only, with the lock note", async () => {
    serve({
      status: { user: "aisha.karim", role: "editor" },
      connections: [AS_EDITOR(DB_ON)],
      integrations,
    });
    at("/integrations/?connection=con_db");
    renderApp(<IntegrationsPage />, { role: "editor", user: "aisha.karim" });
    expect(await screen.findByText("tabSales Invoice")).toBeVisible();
    expect(screen.getByText(/erp_demo · 14 columns · about 3,240 rows · read/)).toBeVisible();
    expect(
      await screen.findByText(/only admins change it\. Admin: Sofia Lindqvist\./),
    ).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Connection details" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Change tables" })).not.toBeInTheDocument();
  });

  it("says why the database can't be read, and offers admins new details", async () => {
    serve({
      connections: [
        {
          ...DB_ON,
          health: "failed",
          credentials: { ...DB_CREDENTIALS, health_code: "auth_refused" },
        },
      ],
      integrations,
    });
    at("/integrations/?connection=con_db");
    const user = userEvent.setup();
    renderApp(<IntegrationsPage />);
    const banner = (await screen.findByText("INCEPTIQ can't read the database")).closest(
      "[role=alert]",
    );
    expect(banner).toHaveTextContent("The database refused iq_reader's password at the");
    expect(banner).toHaveTextContent("simulations in Commission FY27 use generated records");
    await user.click(screen.getByRole("button", { name: "Change connection details" }));
    expect(screen.getByRole("button", { name: "Test and save" })).toBeVisible();
  });
});
