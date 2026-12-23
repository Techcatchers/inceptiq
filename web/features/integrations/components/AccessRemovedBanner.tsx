// The sign-in can no longer read something this project uses (ADR 0002 §6). Nothing narrows silently
// and nothing is deleted: the scope keeps it, reads skip it, and an admin restores access or re-picks.
import { Banner } from "@/ui/banner";
import { ButtonLink } from "@/ui/button";
import { ExternalLink } from "@/ui/icons";

interface Props {
  projectName: string;
  missing: string[];
  /** Where to restore access on the vendor; null for non-admins. */
  manageUrl: string | null;
  /** Where to re-pick; null for non-admins, who get no actions. */
  changeHref: string | null;
}

export function AccessRemovedBanner({ projectName, missing, manageUrl, changeHref }: Props) {
  const them = missing.length === 1 ? "it" : "them";
  return (
    <Banner
      tone="warning"
      title={`The sign-in can no longer read ${missing.join(", ")}`}
      actions={
        changeHref && (
          <>
            {manageUrl && (
              <ButtonLink variant="primary" href={manageUrl} target="_blank" rel="noreferrer">
                Restore access
                <ExternalLink aria-hidden="true" />
                <span className="sr-only">(opens in a new tab)</span>
              </ButtonLink>
            )}
            <ButtonLink variant="secondary" href={changeHref}>
              Choose others
            </ButtonLink>
          </>
        )
      }
    >
      <p>
        Access was removed at the source. {projectName} still lists {them}, and nothing was deleted:
        reads skip {them} until access is restored or {them} leave the choice.
      </p>
    </Banner>
  );
}
