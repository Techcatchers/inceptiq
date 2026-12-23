"use client";

// An admin's re-check on the vendor failed just now (approved OAuth delta, screen 4): the page shows the
// last stored check, says so, and offers "Check again". The re-check isn't repeated on window focus
// (hooks.ts), so this button is the only way to run it again without reloading.
import { formatClock } from "@/lib/dates";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import type { Connection } from "../api";
import { pluginName } from "../helpers";

interface Props {
  connection: Connection;
  onCheckAgain: () => void;
  checking: boolean;
}

export function StaleBanner({ connection: c, onCheckAgain, checking }: Props) {
  return (
    <Banner
      tone="neutral"
      title={`Couldn't re-check on ${pluginName(c.plugin_id)} just now`}
      actions={
        <>
          <Button
            variant="secondary"
            // Not isDisabled: that would drop keyboard focus while it runs.
            onPress={() => {
              if (!checking) onCheckAgain();
            }}
          >
            Check again
          </Button>
          <span role="status" className="text-meta text-ink-muted">
            {checking && "Checking…"}
          </span>
        </>
      }
    >
      <p>Showing the last check{c.checked_at && `, from ${formatClock(c.checked_at)}`}.</p>
    </Banner>
  );
}
