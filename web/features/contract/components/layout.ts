// The Contract page's two bands, as the CR page's, centred on one axis: the header and tab bar on the card tone
// at the 52rem measure on every tab, and the tab's cards below, widened to 72rem on the data
// tabs (`wide`) only.
import { cn } from "@/ui/cn";
import { pageWidth } from "@/ui/page";

const frame = (wide: boolean) => pageWidth(wide ? "data" : "cr");
export const BAND = cn(
  "mx-auto grid grid-cols-[minmax(0,1fr)] gap-4 px-4 pt-6 sm:px-6 sm:pt-8",
  pageWidth("cr"),
);
export const main = (wide: boolean) =>
  cn(
    "gap-card-gap mx-auto grid grid-cols-[minmax(0,1fr)] px-4 pt-6 pb-12 sm:px-6 sm:pt-8",
    frame(wide),
  );

/** The Overview's focus card heading: focused after a signature; the title when there's none. */
export const FOCUS_CARD = "focus-card";
export const CONTRACT_TITLE = "contract-title";
