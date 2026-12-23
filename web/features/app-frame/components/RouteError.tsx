"use client";

// What a route shows when it throws (PRD 12 §5: error.tsx uses the shared ErrorAlert). The error is
// reported through lib/log, never the console; the page offers a retry.
import { useEffect } from "react";
import { logClientError } from "@/lib/log";
import { ErrorAlert } from "@/ui/error-alert";
import { Page } from "@/ui/page";

interface Props {
  error: unknown;
  retry: () => void;
  where: string;
}

export function RouteError({ error, retry, where }: Props) {
  useEffect(() => {
    logClientError(error, where);
  }, [error, where]);
  return (
    <Page width="form">
      <ErrorAlert
        title="This page stopped working"
        message="The error was reported. Nothing you saved is lost; reload or try again."
        onRetry={retry}
      />
    </Page>
  );
}
