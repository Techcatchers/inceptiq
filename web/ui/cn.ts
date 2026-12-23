// Class merging that knows INCEPTIQ's theme names. HeroUI's `cn` and `tv` merge with Tailwind's default
// theme, so they treat `text-title` (a size) and `text-ink` (a colour) as one group and drop the first.
// Every ui/ component merges with these instead. HeroUI's slot components merge their className a
// second time with the default theme, so never pass a size and a colour together through one: drop
// what the tokens already give HeroUI, or put it on an inner element (ui/heroui-classes.test.tsx).
import { cnMerge, createTV, type ClassValue } from "tailwind-variants/config";

const twMergeConfig = {
  extend: {
    theme: {
      text: ["display", "headline", "title", "body", "meta", "tag", "mono"],
      shadow: ["raised", "floating"],
      spacing: ["card-x", "card-y", "card-gap", "touch"],
      container: ["thread", "form", "flow", "cr", "shell"],
    },
  },
};

export function cn(...classes: ClassValue[]): string {
  return cnMerge(...classes)({ twMergeConfig });
}

export const tv = createTV({ twMergeConfig });
