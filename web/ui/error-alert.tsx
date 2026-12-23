// The shared ErrorAlert (PRD 12 §5): something didn't load or broke, what still works, and a retry.
// A ui/banner with one secondary "Try again". The message comes from lib/api/client's messageOf().
import type { ReactNode } from "react";
import { Banner } from "./banner";
import { Button } from "./button";

export function ErrorAlert({
  title,
  message,
  onRetry,
  tone = "danger",
  children,
}: {
  title: string;
  message: string;
  onRetry: () => void;
  /** Warning when the page still works around it (the frame's org). */
  tone?: "danger" | "warning";
  /** What still works, after the message. */
  children?: ReactNode;
}) {
  return (
    <Banner
      tone={tone}
      title={title}
      actions={
        <Button variant="secondary" onPress={onRetry}>
          Try again
        </Button>
      }
    >
      <p>
        {message}
        {children && <> {children}</>}
      </p>
    </Banner>
  );
}
