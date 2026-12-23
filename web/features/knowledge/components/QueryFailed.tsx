// A Knowledge base query that failed: a 403 is the "For admins only" card (the API is the gate), a
// 404 the view's own words, anything else ErrorAlert with Try again.
import type { ReactNode } from "react";
import { messageOf } from "@/lib/api/client";
import { ErrorAlert } from "@/ui/error-alert";
import { isStatus } from "../helpers";
import { AdminOnly } from "./AdminOnly";

export function QueryFailed({
  error,
  retry,
  title = "The knowledge base didn't load",
  notFound,
}: {
  error: unknown;
  retry: () => void;
  title?: string;
  /** Shown in place of the alert on a 404. */
  notFound?: ReactNode;
}) {
  if (isStatus(error, 403)) return <AdminOnly />;
  if (notFound && isStatus(error, 404)) return notFound;
  return <ErrorAlert title={title} message={messageOf(error)} onRetry={retry} />;
}
