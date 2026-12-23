// Why a connect flow can't start: only admins connect (ADR 0003 §2), and a connection belongs to a
// project, so the org needs one first.
import { Banner } from "@/ui/banner";
import { ButtonLink } from "@/ui/button";
import { Page } from "@/ui/page";

export function ConnectBlocked({ isAdmin, name }: { isAdmin: boolean; name: string }) {
  return (
    <Page width="flow">
      <h1 className="text-headline font-semibold">Connect {name}</h1>
      <Banner
        tone="neutral"
        title={isAdmin ? "Create a project first" : "Only admins connect integrations"}
        actions={
          <ButtonLink variant="secondary" href={isAdmin ? "/settings/profile/" : "/integrations/"}>
            {isAdmin ? "Open the business profile" : "Back to Integrations"}
          </ButtonLink>
        }
      >
        <p>
          {isAdmin
            ? `${name} connects to a project, so the org needs one.`
            : "Everyone in a project uses what an admin has connected to it."}
        </p>
      </Banner>
    </Page>
  );
}
