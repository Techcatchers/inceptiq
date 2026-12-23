"use client";

// The one top bar (approved screen 2): the org's own mark and name (data from the business profile)
// linking Home, the destinations, the bell and the avatar menu. It holds no project switcher: the
// project is chosen on Home. Only when the
// API says there's no org yet is it the setup bar: the product name, "Setting up", and the account. If
// the org fails to load it's the normal bar without the org (AppFrame shows the error).
import { useIdentity } from "@/lib/auth/identity";
import { Badge } from "@/ui/badge";
import { useLogoUrl, useOrg, usePeople } from "@/features/profile/hooks";
import { AccountMenu } from "./AccountMenu";
import { Bell } from "./Bell";
import { MainNav } from "./MainNav";
import { NavMenu } from "./NavMenu";
import { OrgHome } from "./OrgHome";
import { TopBarSkeleton } from "./TopBar.skeleton";

export function TopBar() {
  const identity = useIdentity();
  const org = useOrg();
  const people = usePeople();
  const logo = useLogoUrl(Boolean(org.data?.has_logo));
  const displayName = people.data?.find((p) => p.login === identity?.user)?.display_name ?? null;
  if (org.isPending) return <TopBarSkeleton />;

  const account = <AccountMenu displayName={displayName} />;
  if (org.data === null) {
    return (
      <div className="flex min-h-13 items-center gap-3 pr-3 pl-4">
        <OrgHome name="INCEPTIQ" logo={null} />
        <Badge>Setting up</Badge>
        <div className="ml-auto">{account}</div>
      </div>
    );
  }
  return (
    <div className="flex min-h-13 items-center gap-3 pr-3 pl-4">
      <div className="flex min-w-0 items-center">
        <OrgHome name={org.data?.name ?? "INCEPTIQ"} logo={logo} />
      </div>
      <MainNav />
      <div className="ml-auto flex items-center gap-1">
        <Bell />
        {account}
        <span className="tablet:hidden">
          <NavMenu />
        </span>
      </div>
    </div>
  );
}
