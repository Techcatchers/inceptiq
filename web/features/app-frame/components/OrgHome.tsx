// The org's mark and name, linking Home. Branding is data: both come from the business profile.
import Link from "next/link";
import { OrgMark } from "@/ui/org-mark";

export function OrgHome({ name, logo }: { name: string; logo: string | null }) {
  return (
    <Link
      href="/"
      className="text-ink inline-flex h-8 min-w-0 items-center gap-2 rounded-sm pr-1 font-semibold whitespace-nowrap"
    >
      <OrgMark name={name} src={logo} />
      <span className="max-w-60 min-w-0 truncate">{name}</span>
      <span className="sr-only">: Home</span>
    </Link>
  );
}
