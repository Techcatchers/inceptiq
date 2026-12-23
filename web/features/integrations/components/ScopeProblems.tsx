// What went wrong behind "Use 2 repos": the health check didn't pass (the choice is saved), the save
// failed (the choice is still on screen), or the sign-in had already ended (sign in again).
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import type { Connection } from "../api";
import { isReconnectNeeded, nounsOf, pluginName, readsOf } from "../helpers";
import { ConnectButton } from "./ConnectButton";

interface Props {
  plugin: string;
  projectId: string;
  /** The checked connection, when the check didn't pass. */
  checked: Connection | null;
  error: unknown;
}

export function ScopeProblems({ plugin, projectId, checked, error }: Props) {
  const name = pluginName(plugin);
  if (checked) {
    return (
      <Banner tone="danger" title={`${name} didn't pass its check`}>
        <p>
          {checked.health_detail || "It answered, but not as expected."} The choice is saved; try
          again in a moment.
        </p>
      </Banner>
    );
  }
  if (!error) return null;
  const ended = isReconnectNeeded(error);
  return (
    <Banner
      tone={ended ? "warning" : "danger"}
      title={
        ended
          ? `The ${name} sign-in has already ended`
          : `The ${nounsOf(plugin).many} weren't saved`
      }
      actions={
        ended && (
          <ConnectButton projectId={projectId} plugin={plugin}>
            {readsOf(plugin)?.reconnect ?? "Sign in again"}
          </ConnectButton>
        )
      }
    >
      <p>{messageOf(error)} Your choice is still here.</p>
    </Banner>
  );
}
