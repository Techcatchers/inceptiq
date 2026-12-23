import { describe, expect, it } from "vitest";
import {
  formatCalendarDate,
  formatClock,
  formatDate,
  formatDay,
  formatAt,
  formatWhen,
  formatDayTime,
  formatDuration,
  formatDurationWords,
  formatExact,
  formatRelative,
  formatTime,
} from "./dates";

describe("dates", () => {
  it("formats a time of day, 24-hour with seconds", () => {
    expect(formatTime("2026-11-12T10:52:44")).toBe("10:52:44");
  });

  it("formats a business time and a date", () => {
    expect(formatClock("2026-11-12T10:52:44")).toBe("10:52");
    expect(formatDate("2026-11-12T10:52:44")).toBe("12 Nov 2026");
  });

  it("formats a calendar date without shifting it, and a day with its time", () => {
    expect(formatCalendarDate("2027-01-12")).toBe("12 Jan 2027");
    expect(formatDayTime("2026-11-13T09:02:00")).toBe("13 Nov, 09:02");
  });

  it("says Today for today, else the day and month", () => {
    const now = new Date("2026-11-12T18:00:00");
    expect(formatDay("2026-11-12T09:00:00", now)).toBe("Today");
    expect(formatDay("2026-11-11T09:00:00", now)).toBe("11 Nov");
  });

  it("formats durations in seconds, minutes and hours", () => {
    // A number never wraps away from its unit; the groups may wrap between them.
    expect(formatDuration(13)).toBe("13\u00a0s");
    expect(formatDuration(436)).toBe("7\u00a0min 16\u00a0s");
    expect(formatDuration(7500)).toBe("2\u00a0h 5\u00a0min");
  });

  it("keeps durations to whole seconds and two units, under a second in words", () => {
    const nb = (s: string) => s.replaceAll(" ", "\u00a0").replaceAll("|", " ");
    expect(formatDuration(0.4)).toBe(nb("under 1 s"));
    expect(formatDuration(70.4)).toBe(nb("1 min|10 s"));
    expect(formatDuration(59.6)).toBe(nb("1 min")); // rounds up, and a 0 second is dropped
    expect(formatDuration(1440)).toBe(nb("24 min"));
    expect(formatDuration(8 * 3600 + 9 * 60 + 59)).toBe(nb("8 h|9 min")); // two units at most
    expect(formatDuration(28 * 3600 + 120)).toBe(nb("1 d|4 h"));
    expect(formatDuration(2 * 86_400 + 30)).toBe(nb("2 d"));
    expect(formatDurationWords(70)).toBe("1 minute 10 seconds");
    expect(formatDurationWords(3600)).toBe("1 hour");
    expect(formatDurationWords(0)).toBe("under a second");
  });

  it("says when someone was asked: today's time, yesterday, or the day", () => {
    const now = new Date("2026-11-14T18:00:00");
    expect(formatWhen("2026-11-14T17:02:00", now)).toBe("17:02");
    expect(formatWhen("2026-11-13T16:10:00", now)).toBe("Yesterday 16:10");
    expect(formatWhen("2026-11-12T17:02:00", now)).toBe("12 Nov 17:02");
    expect(formatAt("2026-11-14T17:02:00", now)).toBe("at 17:02");
    expect(formatAt("2026-11-13T16:10:00", now)).toBe("yesterday at 16:10");
    expect(formatAt("2026-11-12T17:02:00", now)).toBe("on 12 Nov at 17:02");
  });

  describe("formatRelative", () => {
    const now = new Date("2026-11-17T12:00:00Z");
    const ago = (seconds: number) => new Date(now.getTime() - seconds * 1000).toISOString();

    it("says just now under a minute, either side", () => {
      expect(formatRelative(ago(59), now)).toBe("just now");
      expect(formatRelative(ago(-30), now)).toBe("just now");
    });

    it("counts minutes, then hours, then days", () => {
      expect(formatRelative(ago(60), now)).toBe("1 minute ago");
      expect(formatRelative(ago(59 * 60 + 59), now)).toBe("59 minutes ago");
      expect(formatRelative(ago(3600), now)).toBe("1 hour ago");
      expect(formatRelative(ago(86_399), now)).toBe("23 hours ago");
      expect(formatRelative(ago(86_400), now)).toBe("yesterday");
      expect(formatRelative(ago(3 * 86_400), now)).toBe("3 days ago");
      expect(formatRelative(ago(7 * 86_400 - 1), now)).toBe("6 days ago");
    });

    it("gives the date from a week on", () => {
      expect(formatRelative(ago(7 * 86_400), now)).toBe("10 Nov 2026");
    });

    it("reads the future the same way", () => {
      expect(formatRelative(ago(-5 * 60), now)).toBe("in 5 minutes");
      expect(formatRelative(ago(-2 * 86_400), now)).toBe("in 2 days");
    });

    it("reads Anaplan's +0000 offset", () => {
      expect(formatRelative("2026-11-14T12:00:00.000+0000", now)).toBe("3 days ago");
    });

    it("leaves what isn't a time as it is", () => {
      expect(formatRelative("15:20", now)).toBe("15:20");
      expect(formatRelative("", now)).toBe("");
    });
  });

  it("gives the exact moment for a hover", () => {
    expect(formatExact("2026-11-14T10:23:00")).toBe("14 Nov 2026, 10:23");
  });
});
