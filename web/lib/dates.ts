// Times on screen (PRD 12 §3: lib/dates.ts). Intl only; date-fns arrives when something needs it.
// Note: en-GB, 24-hour, as the approved mocks; switch to the user's locale when there's a setting.
const TIME = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});
const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });
const CLOCK = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });
const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
// A calendar date ("2027-01-12") has no time zone: read and shown in UTC, so it never shifts a day.
const CALENDAR = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const DAY_TIME = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

/** "10:52:44" */
export function formatTime(iso: string): string {
  return TIME.format(new Date(iso));
}

/** "10:52": business times on screen, where the second doesn't matter. */
export function formatClock(iso: string): string {
  return CLOCK.format(new Date(iso));
}

/** "12 Nov 2026" */
export function formatDate(iso: string): string {
  return DATE.format(new Date(iso));
}

/** A calendar date, "2027-01-12" -> "12 Jan 2027". */
export function formatCalendarDate(ymd: string): string {
  return CALENDAR.format(new Date(`${ymd}T00:00:00Z`));
}

/** "13 Nov, 09:02": when something was raised. */
export function formatDayTime(iso: string): string {
  return DAY_TIME.format(new Date(iso));
}

/** "15 Nov", whatever the day: in a sentence that names the date ("saved on 15 Nov at 10:41"). */
export function formatDayMonth(iso: string): string {
  return DAY.format(new Date(iso));
}

/** "Today", or "11 Nov". */
export function formatDay(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  return date.toDateString() === now.toDateString() ? "Today" : DAY.format(date);
}

const NB = "\u00a0"; // number and unit never wrap apart

type Unit = [number, string, string]; // the count, its short unit, its word

/** The two largest units of a whole-second duration, the smaller dropped when it's 0; null under
 * a second. */
function units(seconds: number): Unit[] | null {
  if (seconds < 1) return null;
  const s = Math.round(seconds);
  const [d, h, m] = [
    Math.floor(s / 86_400),
    Math.floor((s % 86_400) / 3600),
    Math.floor((s % 3600) / 60),
  ];
  const pair: Unit[] = d
    ? [
        [d, "d", "day"],
        [h, "h", "hour"],
      ]
    : h
      ? [
          [h, "h", "hour"],
          [m, "min", "minute"],
        ]
      : m
        ? [
            [m, "min", "minute"],
            [s % 60, "s", "second"],
          ]
        : [[s, "s", "second"]];
  return pair.filter(([n], i) => n > 0 || i === 0);
}

/** "under 1 s", "13 s", "7 min 16 s", "24 min", "2 h 5 min", "1 d 4 h": whole seconds, two units at
 * most. The run timer keeps its own m:ss. */
export function formatDuration(seconds: number): string {
  return (
    units(seconds)
      ?.map(([n, u]) => `${String(n)}${NB}${u}`)
      .join(" ") ?? `under${NB}1${NB}s`
  );
}

/** The same in words, for screen readers: "7 minutes 16 seconds", "under a second". */
export function formatDurationWords(seconds: number): string {
  return (
    units(seconds)
      ?.map(([n, , w]) => `${String(n)} ${w}${n === 1 ? "" : "s"}`)
      .join(" ") ?? "under a second"
  );
}

/** "17:02" today, "Yesterday 16:10", "12 Nov 17:02": when someone was asked. */
export function formatWhen(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const clock = CLOCK.format(date);
  if (date.toDateString() === now.toDateString()) return clock;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return `Yesterday ${clock}`;
  return `${DAY.format(date)} ${clock}`;
}

/** The same, inside a sentence: "at 17:02", "yesterday at 16:10", "on 12 Nov at 17:02". */
export function formatAt(iso: string, now: Date = new Date()): string {
  const when = formatWhen(iso, now);
  const clock = CLOCK.format(new Date(iso));
  if (when === clock) return `at ${clock}`;
  if (when.startsWith("Yesterday")) return `yesterday at ${clock}`;
  return `on ${DAY.format(new Date(iso))} at ${clock}`;
}

const EXACT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const RELATIVE = new Intl.RelativeTimeFormat("en-GB", { numeric: "auto" });

// Anaplan's revisions end "+0000"; only V8 reads that, so make it "+00:00".
const parse = (iso: string) => new Date(iso.replace(/([+-]\d{2})(\d{2})$/, "$1:$2"));

/** Whether a string is a time this module can word (a planning model's version is its last change). */
export const isTime = (iso: string) => !Number.isNaN(parse(iso).getTime());

/** "14 Nov 2026, 10:23": a relative time's exact moment, for its hover. */
export function formatExact(iso: string): string {
  return EXACT.format(parse(iso));
}

/** "just now", "5 minutes ago", "3 hours ago", "yesterday", "3 days ago", then the date ("12 Oct
 * 2026") from a week on; the future reads the same way ("in 5 minutes"). Not a time: as it is. */
export function formatRelative(iso: string, now: Date = new Date()): string {
  const t = parse(iso).getTime();
  if (Number.isNaN(t)) return iso;
  const s = (t - now.getTime()) / 1000;
  const abs = Math.abs(s);
  if (abs < 60) return "just now";
  if (abs < 3600) return RELATIVE.format(Math.trunc(s / 60), "minute");
  if (abs < 86_400) return RELATIVE.format(Math.trunc(s / 3600), "hour");
  if (abs < 7 * 86_400) return RELATIVE.format(Math.trunc(s / 86_400), "day");
  return DATE.format(t);
}
