import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { serveKb } from "@/test/msw";
import { at } from "@/test/navigation";
import { renderApp } from "@/test/render";
import { KnowledgePage } from "./KnowledgePage";

vi.mock("next/navigation", async () => (await import("@/test/navigation")).navigationMock);

describe("Knowledge base: a source's health", () => {
  it("shows its facts, what needs attention, its models problems first, and its checks", async () => {
    serveKb();
    at("/knowledge/?source=con_anaplan");
    renderApp(<KnowledgePage />);
    expect(await screen.findByRole("heading", { level: 1, name: /Anaplan/ })).toHaveFocus();
    expect(screen.getByText("1 of 2 models")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("1 of 2 models needs attention");
    expect(screen.getByRole("link", { name: "Change models" })).toHaveAttribute(
      "href",
      "/integrations/?connect=anaplan&step=scope",
    );
    const models = screen.getByRole("region", { name: "Models" });
    const [first, second] = within(models).getAllByRole("listitem");
    expect(first).toHaveTextContent("Q3 Forecast");
    expect(first).toHaveTextContent("Refused");
    expect(second).toHaveTextContent("Read");
    expect(screen.getByText(/3,192 resolved/)).toBeInTheDocument();
    expect(screen.getByText("plan@1+embed:87743e5e")).toBeInTheDocument();
  });

  it("Purge confirms in place, then says what went", async () => {
    const world = serveKb();
    at("/knowledge/?source=con_anaplan");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("button", { name: "Purge 412 entries" }));
    const confirm = screen.getByRole("group", { name: /Purge m_q3's 412 entries\?/ });
    await userEvent.click(within(confirm).getByRole("button", { name: "Keep them" }));
    await userEvent.click(screen.getByRole("button", { name: "Purge 412 entries" }));
    await userEvent.click(
      within(screen.getByRole("group", { name: /Purge m_q3/ })).getByRole("button", {
        name: "Purge 412 entries",
      }),
    );
    expect(await screen.findByText("Purged 412 entries from m_q3 just now")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "Stale entries" })).not.toBeInTheDocument();
    });
    expect(world.sent?.find((s) => s.path.endsWith("/purge"))).toEqual({
      path: "/api/projects/prj_comp/connections/con_anaplan/purge",
      body: { objects: ["m_q3"] },
    });
  });

  it("Sync now queues every resource; Re-index confirms in place first", async () => {
    const world = serveKb();
    at("/knowledge/?source=con_github");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("button", { name: "Sync now" }));
    expect(await screen.findByText(/Queued: 2 repos sync in turn/)).toBeInTheDocument();
    expect(world.sent?.at(-1)?.body).toEqual({
      refs: ["kestrel-co/erpnext", "kestrel-co/comp-sync"],
    });
    await userEvent.click(screen.getByRole("button", { name: "Re-index" }));
    const confirm = screen.getByRole("group", { name: /Re-index GitHub\?/ });
    await userEvent.click(within(confirm).getByRole("button", { name: "Re-index" }));
    await waitFor(() => {
      expect(world.sent?.at(-1)?.body).toEqual({ reindex: true });
    });
    expect(screen.getByText(/Calls matched by name only/)).toBeInTheDocument();
    expect(screen.getByText("codegraph@1.2.0")).toBeInTheDocument();
  });

  it("says only the last action's state: Re-index's result replaces Sync now's refusal", async () => {
    serveKb({ syncRefused: true });
    at("/knowledge/?source=con_github");
    renderApp(<KnowledgePage />);
    await userEvent.click(await screen.findByRole("button", { name: "Sync now" }));
    expect(await screen.findByText("The connection is off.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Re-index" }));
    await userEvent.click(
      within(screen.getByRole("group", { name: /Re-index GitHub\?/ })).getByRole("button", {
        name: "Re-index",
      }),
    );
    expect(await screen.findByText(/Queued: 2 repos sync in turn/)).toBeInTheDocument();
    expect(screen.queryByText("The connection is off.")).not.toBeInTheDocument();
  });

  it("says a source that isn't connected", async () => {
    serveKb();
    at("/knowledge/?source=con_gone");
    renderApp(<KnowledgePage />);
    expect(await screen.findByText("This source isn't connected")).toBeInTheDocument();
  });
});
