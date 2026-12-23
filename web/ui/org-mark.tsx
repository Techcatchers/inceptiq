// The org's mark, on HeroUI's Avatar: its uploaded logo, or a placeholder initial on accent-tint in
// accent-strong. If the logo fails to load, the initial shows instead. Branding
// is data (PRD 12 §2): the logo comes from the business profile, never code. Decorative: the org's
// name is always written next to it.
import { AvatarFallback, AvatarImage, AvatarRoot } from "@heroui/react";
import { cn } from "./cn";

const SIZES = { sm: "size-6 rounded-sm", lg: "size-12 rounded-md" };

export function OrgMark({
  name,
  src,
  size = "sm",
}: {
  name: string;
  /** The logo URL; null shows the placeholder. */
  src: string | null;
  size?: keyof typeof SIZES;
}) {
  return (
    <AvatarRoot aria-hidden="true" className={cn("shrink-0 bg-transparent", SIZES[size])}>
      {src && <AvatarImage src={src} alt="" className="object-contain" />}
      <AvatarFallback className="bg-accent-tint rounded-[inherit]">
        <span
          className={cn(
            "text-accent-strong leading-none font-semibold",
            size === "lg" ? "text-headline" : "text-meta",
          )}
        >
          {name.trim().charAt(0).toUpperCase() || "?"}
        </span>
      </AvatarFallback>
    </AvatarRoot>
  );
}
