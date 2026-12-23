// The exploration card's footer: what the action does, then Explore again (or Retry, after LOGIQ
// failed) as the view's one primary, with Reconnect beside it when a repo lost access, named for the
// connection's plugin from its manifest (never a vendor name in our copy). Both run the whole stage
// again through retry_cr: sync, map, then LOGIQ's read.
import { connectionHref } from "@/features/integrations/helpers";
import { Button, ButtonLink } from "@/ui/button";
import { CardFooter } from "@/ui/card";
import { RefreshCw } from "@/ui/icons";

export function ExploreAgain({
  action,
  blocked,
  pending,
  onPress,
}: {
  action: "retry" | "explore";
  /** The connection that lost access to a repo, if one did, and its plugin's name. */
  blocked: { connectionId: string; name: string | null } | null;
  pending: boolean;
  onPress: () => void;
}) {
  return (
    <CardFooter>
      <span className="text-meta text-ink-muted">
        {blocked
          ? "Only an admin can grant the repo. Then explore again."
          : action === "retry"
            ? "Syncs the repos again, maps the impact, and LOGIQ reads it again"
            : "Syncs the repos again, maps the impact and re-scores the risk"}
      </span>
      <span className="ml-auto flex flex-wrap gap-2">
        {blocked && (
          <ButtonLink variant="secondary" href={connectionHref(blocked.connectionId)}>
            {blocked.name ? `Reconnect ${blocked.name}` : "Reconnect the connection"}
          </ButtonLink>
        )}
        <Button variant="primary" isPending={pending} onPress={onPress}>
          <RefreshCw aria-hidden="true" />
          {action === "retry" ? "Retry" : "Explore again"}
        </Button>
      </span>
    </CardFooter>
  );
}
