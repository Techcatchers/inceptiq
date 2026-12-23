// A token row's failed check (ADR 0019 §11), in place of the sign-in's reconnect banner: there's no
// sign-in to redo. Admins read why, from the code: a refused token offers Paste a new token, a vendor
// that didn't answer offers Check again. Everyone else isn't sent the code, so their banner names
// both and asks for an admin.
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import type { Connection } from "../api";
import { tokenCopy, tokenProblem } from "../token-helpers";

interface Props {
  connection: Connection;
  isAdmin: boolean;
  onPaste: () => void;
  onCheckAgain: () => void;
  checking: boolean;
}

export function TokenHealthBanner({ connection, isAdmin, onPaste, onCheckAgain, checking }: Props) {
  const problem = tokenProblem(connection);
  const copy = tokenCopy(connection.plugin_id);
  if (!problem || !copy) return null;
  const { title, body } = copy.dead[problem];
  const action =
    !isAdmin || problem === "unknown" ? null : problem === "refused" ? (
      <Button variant="primary" onPress={onPaste}>
        Paste a new token
      </Button>
    ) : (
      <Button variant="primary" isPending={checking} onPress={onCheckAgain}>
        Check again
      </Button>
    );
  return (
    <Banner tone="danger" title={title} actions={action}>
      <p>{body}</p>
    </Banner>
  );
}
