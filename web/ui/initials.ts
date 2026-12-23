// Initials for the avatar from a handle or an email.
// "jane.doe@acme.com" -> "JD", "admin" -> "AD", "" -> "?".
export function initialsFor(username: string): string {
  const local = username.split("@")[0] ?? "";
  const [first, second] = local.split(/[._\-\s]+/).filter(Boolean);
  if (first && second) return `${first.charAt(0)}${second.charAt(0)}`.toUpperCase();
  if (first) return first.slice(0, 2).toUpperCase();
  return "?";
}
