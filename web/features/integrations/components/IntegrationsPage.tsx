"use client";

// /integrations/ (approved OAuth delta, screens 1–4). A static export has no runtime segments, so the
// URL's query holds the view (PRD 12 §5): the overview and store filter, a connect flow and its step
// (and the callback's return, with `error=` when it failed), a return from changing repo access on
// GitHub, or one connection.
import { useSearchParams } from "next/navigation";
import { viewFrom } from "../helpers";
import { AccessUpdated } from "./AccessUpdated";
import { ConnectFlow } from "./ConnectFlow";
import { ConnectionDetail } from "./ConnectionDetail";
import { Overview } from "./Overview";

export function IntegrationsPage() {
  const view = viewFrom(useSearchParams());
  if (view.kind === "connect") return <ConnectFlow view={view} />;
  if (view.kind === "updated") return <AccessUpdated />;
  if (view.kind === "connection") return <ConnectionDetail id={view.id} updated={view.updated} />;
  return <Overview filter={view.filter} />;
}
