"use client";

// The avatar menu (approved app frame): who's signed in, the business profile and the knowledge base
// (ADR 0017 §1) for admins, sign out.
// With auth off (development) there's nobody to sign out.
import { useCanEdit } from "@/lib/auth/can";
import { useIdentity } from "@/lib/auth/identity";
import { logout } from "@/lib/auth/logout";
import { Avatar } from "@/ui/avatar";
import { Building2, LogOut, Network } from "@/ui/icons";
import { Menu, type MenuEntry } from "@/ui/menu";
import { ROLE_LABEL } from "@/lib/auth/status";

export function AccountMenu({ displayName }: { displayName: string | null }) {
  const identity = useIdentity();
  const isAdmin = useCanEdit("Settings");
  const name = displayName ?? identity?.user ?? "Development";
  const sections: { label: string; items: MenuEntry[] }[] = [];
  if (isAdmin) {
    sections.push({
      label: "Settings",
      items: [
        {
          id: "profile",
          label: "Business profile",
          textValue: "Business profile",
          href: "/settings/profile/",
          icon: Building2,
        },
        {
          id: "knowledge",
          label: "Knowledge base",
          textValue: "Knowledge base",
          href: "/knowledge/",
          icon: Network,
        },
      ],
    });
  }
  if (identity) {
    sections.push({
      label: "Session",
      items: [
        {
          id: "sign-out",
          label: "Sign out",
          textValue: "Sign out",
          icon: LogOut,
          onAction: () => void logout(),
        },
      ],
    });
  }
  return (
    <Menu
      label={`Account: ${name}`}
      align="end"
      trigger={<Avatar name={name} />}
      triggerClassName="size-9 justify-center rounded-full px-0"
      header={
        <div className="border-hairline mb-1 flex items-center gap-3 border-b p-3">
          <Avatar name={name} size="lg" />
          <span className="grid min-w-0">
            <strong className="font-semibold">{name}</strong>
            <span className="text-meta text-ink-muted truncate">
              {identity ? identity.user : "Auth is off in this environment"}
            </span>
            {identity && (
              <span className="text-meta text-ink-muted">{ROLE_LABEL[identity.role]}</span>
            )}
          </span>
        </div>
      }
      sections={sections}
    />
  );
}
