// The app frame's destinations. Note: Approvals and Knowledge join this list with their screens;
// listing them now would link to pages that don't exist.
export const NAV = [
  { href: "/", label: "Home" },
  { href: "/requests/", label: "Requests" },
  { href: "/integrations/", label: "Integrations" },
] as const;

/** Whether a nav item is the current page: its href, with or without the trailing slash. Views of a
 * page live in its query string, so there are no deeper paths to match. */
export function isCurrent(href: string, pathname: string): boolean {
  return pathname === href || `${pathname}/` === href;
}
