"use client";

// Connect, or reconnect: asks the API for the vendor's sign-in URL and leaves for it in this tab (ADR
// 0003 §2). A reconnect remembers the page it started from, and comes back there. While it starts and
// leaves, the button itself says "Opening GitHub…" with a spinner (motion-safe only), and a hidden
// status announces it; why it couldn't is shown beside it, and the button works again.
import type { ReactNode } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { LoaderCircle } from "@/ui/icons";
import { signInName } from "../helpers";
import { useStartConnect } from "../hooks";

interface Props {
  projectId: string;
  plugin: string;
  children: ReactNode;
  variant?: "primary" | "secondary" | "ghost";
  /** Come back to this page afterwards, rather than to the scope step. */
  reconnect?: boolean;
}

export function ConnectButton({
  projectId,
  plugin,
  children,
  variant = "secondary",
  reconnect,
}: Props) {
  const start = useStartConnect(projectId);
  const leaving = start.isPending || start.isSuccess;
  const name = signInName(plugin);
  return (
    <>
      <Button
        variant={variant}
        isPending={leaving}
        onPress={() => {
          const here = `${window.location.pathname}${window.location.search}`;
          start.mutate({ plugin, returnTo: reconnect ? here : undefined });
        }}
      >
        {leaving ? (
          <>
            <LoaderCircle aria-hidden="true" className="motion-safe:animate-spin" />
            Opening {name}…
          </>
        ) : (
          children
        )}
      </Button>
      <span role="status" className={start.isError ? "text-meta" : "sr-only"}>
        {leaving && `Opening ${name}…`}
        {start.isError && (
          <span className="text-danger">
            {name} couldn&apos;t be opened. {messageOf(start.error)}
          </span>
        )}
      </span>
    </>
  );
}
