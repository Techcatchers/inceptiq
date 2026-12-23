// The background reads after a connect (ADR 0002 §7): the Connected step and the connection page
// follow them while they run, say what failed and why, and stop polling once everything has settled.
// Only the interval timers are faked: the poll is driven with advanceTimersByTimeAsync, never a sleep.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Schemas } from "@/lib/api/client";
import { ANAPLAN, CONNECTION } from "@/test/fixtures";
import { serve, server } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

type Status = "queued" | "running" | "ok" | "failed";
const PLAN = "KestrelSandbox/CompPlansandbox";
const FORECAST = "KestrelSandbox/Forecastsandbox";
const NOT_OPEN =
  "your Anaplan login can see this model but can't open it: ask its owner to add you, or pick another model";
const SAID = `${NOT_OPEN.charAt(0).toUpperCase()}${NOT_OPEN.slice(1)}.`;
const DONE_AT = "2026-11-14T15:05:00Z";

const read = (status: Status) =>
  status === "failed"
    ? { status, error: NOT_OPEN, reason: "model_not_open", finished_at: DONE_AT }
    : { status, finished_at: status === "ok" ? DONE_AT : null };

/** Commission FY27's Anaplan connection, on and healthy, with each model's read in this state. */
const anaplan = (plan: Status, forecast: Status): Schemas["ConnectionOut"] => ({
  ...ANAPLAN,
  enabled: true,
  health: "ok",
  checked_at: DONE_AT,
  scope: { all: false, resources: [PLAN, FORECAST] },
  sync: { resources: { [PLAN]: read(plan), [FORECAST]: read(forecast) } },
});

/** GET /connections answers each state in turn, then the last one for good; returns the GET count. */
function answers(states: Schemas["ConnectionOut"][]) {
  let gets = 0;
  server.use(
    http.get("/api/projects/:pid/connections", () => {
      const state = states[Math.min(gets, states.length - 1)];
      gets += 1;
      return HttpResponse.json([CONNECTION, state]);
    }),
  );
  return () => gets;
}

const DONE = "/integrations/?connect=anaplan&step=done";
/** The Connected card's header: its title and the status beside it. */
const header = () =>
  screen.getByRole("heading", { name: "Anaplan is connected to Commission FY27" }).parentElement;
/** A status label reading "Read 15:05" (the time is its own element). */
const readAt = (_: string, el: Element | null) =>
  el?.tagName === "SPAN" && /^Read \d\d:\d\d$/.test(el.textContent);
const poll = () => vi.advanceTimersByTimeAsync(3_000);

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
});
afterEach(() => {
  vi.useRealTimers();
});

describe("The Connected step follows the first reads", () => {
  it("queued, then running, then failed: says Reading…, then raises one alert with the reason", async () => {
    answers([anaplan("queued", "queued"), anaplan("running", "queued"), anaplan("failed", "ok")]);
    at(DONE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("Reading models…")).toBeInTheDocument();
    expect(header()).toHaveTextContent("Reading models…");
    const models = screen.getByText("Models").nextElementSibling as HTMLElement;
    expect(within(models).getAllByText("Reading…")).toHaveLength(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(header()).not.toHaveTextContent(/Connected ·/);

    await poll();
    expect(await within(models).findAllByText("Reading…")).toHaveLength(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    await poll();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("1 of 2 models couldn't be read");
    expect(alert).toHaveTextContent(SAID);
    expect(within(alert).getByRole("link", { name: "Change models" })).toHaveAttribute(
      "href",
      "/integrations/?connect=anaplan&step=scope",
    );
    expect(within(alert).getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(header()).toHaveTextContent("Needs attention");
    expect(within(models).getByText("Failed")).toBeInTheDocument();
    expect(within(models).getByText(SAID)).toBeInTheDocument();
    expect(within(models).getByText(readAt)).toBeInTheDocument();
  });

  it("queued, then ok: says Read for each, Connected, and no alert", async () => {
    answers([anaplan("queued", "queued"), anaplan("ok", "ok")]);
    at(DONE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("Reading models…")).toBeInTheDocument();
    await poll();
    const models = screen.getByText("Models").nextElementSibling as HTMLElement;
    expect(await within(models).findAllByText(readAt)).toHaveLength(2);
    expect(header()).toHaveTextContent(/Connected · \d\d:\d\d/);
    expect(screen.getByText("First read").nextElementSibling).toHaveTextContent("Done.");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("stops polling once every read has settled", async () => {
    const gets = answers([anaplan("queued", "running"), anaplan("ok", "failed")]);
    at(DONE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("Reading models…")).toBeInTheDocument();
    await poll();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    const settled = gets();
    await poll();
    await poll();
    await poll();
    expect(gets()).toBe(settled);
  });
});

describe("The connection page with a failed read", () => {
  const PAGE = "/integrations/?connection=con_anaplan";

  it("keeps the header's health, sums the failures up above the list, and says each row's reason", async () => {
    serve({ connections: [CONNECTION, anaplan("ok", "failed")] });
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByRole("heading", { name: "Anaplan Healthy", level: 1 })).toBeVisible();
    const banner = screen.getByRole("alert");
    expect(banner).toHaveTextContent("1 of 2 models couldn't be read");
    expect(banner).toHaveTextContent(SAID);
    expect(banner).toHaveTextContent(/Tried at \d\d:\d\d\./);
    expect(within(banner).getByRole("link", { name: "Change models" })).toBeInTheDocument();
    const rows = screen.getByRole("list", { name: "models Commission FY27 uses" });
    const forecast = within(rows).getByText("Forecast (sandbox)").closest("li") as HTMLElement;
    expect(forecast).toHaveTextContent("Failed");
    expect(forecast).toHaveTextContent(SAID);
    expect(forecast).toHaveTextContent(/tried \d\d:\d\d/);
    const plan = within(rows).getByText("Comp Plan (sandbox)").closest("li") as HTMLElement;
    expect(plan).toHaveTextContent("Up to date");
    expect(plan).toHaveTextContent(/read \d\d:\d\d/);
  });

  it("names every model when both fail, and Try again reads them again", async () => {
    serve({ connections: [CONNECTION, anaplan("failed", "failed")] });
    const sent: unknown[] = [];
    server.events.on("request:start", ({ request }) => {
      if (request.url.endsWith("/sync"))
        void request
          .clone()
          .json()
          .then((b) => sent.push(b));
    });
    at(PAGE);
    const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
    renderApp(<IntegrationsPage />);
    const banner = await screen.findByRole("alert");
    expect(banner).toHaveTextContent("2 of 2 models couldn't be read");
    const rows = screen.getByRole("list", { name: "models Commission FY27 uses" });
    expect(within(rows).getAllByText(SAID)).toHaveLength(2);
    await user.click(within(banner).getByRole("button", { name: "Try again" }));
    expect(await within(rows).findAllByText("Reading…")).toHaveLength(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(sent).toEqual([{ refs: [PLAN, FORECAST] }]);
    server.events.removeAllListeners();
  });

  it("offers no Try again while the connection itself can't read", async () => {
    serve({
      connections: [CONNECTION, { ...anaplan("failed", "ok"), health: "needs_reconnect" }],
    });
    server.use(
      http.post("/api/projects/:pid/connections/:id/refresh", () =>
        HttpResponse.json({ type: "reconnect_needed", detail: "Reconnect it." }, { status: 409 }),
      ),
    );
    at(PAGE);
    renderApp(<IntegrationsPage />);
    expect(await screen.findByText("1 of 2 models couldn't be read")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reconnect Anaplan" })).toBeInTheDocument();
  });

  it("lets an editor try again, without Change models", async () => {
    serve({
      status: { user: "aisha.karim", role: "editor" },
      connections: [CONNECTION, { ...anaplan("failed", "ok"), account: null, resources: null }],
    });
    at(PAGE);
    renderApp(<IntegrationsPage />, { role: "editor", user: "aisha.karim" });
    const banner = await screen.findByRole("alert");
    expect(within(banner).getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(within(banner).queryByRole("link", { name: "Change models" })).not.toBeInTheDocument();
  });

  it("says when Try again wasn't queued", async () => {
    serve({ connections: [CONNECTION, anaplan("failed", "ok")] });
    server.use(
      http.post("/api/projects/:pid/connections/:id/sync", () =>
        HttpResponse.json({ detail: "The connection is switched off." }, { status: 409 }),
      ),
    );
    at(PAGE);
    const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
    renderApp(<IntegrationsPage />);
    await user.click(await screen.findByRole("button", { name: "Try again" }));
    expect(
      await screen.findByText("Not queued: The connection is switched off."),
    ).toBeInTheDocument();
  });
});
