// The design system's contract (DESIGN.md §Colors, PRD 12 §2): the approved "Design 3 · warm paper"
// values, and the contrast every pairing promises. Colour lives in one file, so this
// measures that file rather than any component. WCAG 2.2: 4.5:1 for text, 3:1 for a control boundary.
import { globSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const CSS = readFileSync(join(import.meta.dirname, "../design-system/tokens.css"), "utf8");

/** Every `--name: #hex;` in tokens.css, by name without the `--color-` prefix. */
const tokens = new Map<string, string>(
  [...CSS.matchAll(/--(?:color-)?([a-z0-9-]+):\s*(#[0-9a-f]{6})\s*;/g)].map((m) => [
    m[1] as string,
    (m[2] as string).toUpperCase(),
  ]),
);

/** DESIGN.md's name for a value HeroUI already has under its own name (tokens.css §2). */
const ALIAS: Record<string, string> = {
  canvas: "background",
  ink: "foreground",
  "ink-muted": "muted",
  hairline: "border",
  "surface-muted": "surface-secondary",
};

const hex = (name: string): string => {
  const value = tokens.get(ALIAS[name] ?? name);
  if (!value) throw new Error(`tokens.css has no ${name}`);
  return value;
};

const channel = (c: number): number => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);

const luminance = (value: string): number => {
  const [r, g, b] = [1, 3, 5].map((i) => channel(parseInt(value.slice(i, i + 2), 16) / 255)) as [
    number,
    number,
    number,
  ];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

/** The WCAG contrast ratio between two token names, rounded to two places. */
const ratio = (a: string, b: string): number => {
  const [hi, lo] = [luminance(hex(a)), luminance(hex(b))].sort((x, y) => y - x) as [number, number];
  return Math.round(((hi + 0.05) / (lo + 0.05)) * 100) / 100;
};

/** The approved values. A change here is a design-gate change, not a refactor. */
const APPROVED = {
  canvas: "#F5F3EF",
  card: "#FFFDFB",
  surface: "#FAF7F3",
  "surface-secondary": "#F0EBE3",
  border: "#E8E2D8",
  foreground: "#1C1A17",
  muted: "#57514A",
  "ink-subtle": "#6E675E",
  accent: "#1F6F5C",
  "accent-strong": "#17584A",
  "accent-tint": "#E9F4F0",
};

/** Text that must clear 4.5:1 on each of the four grounds it can sit on. */
const TEXT = [
  "foreground",
  "muted",
  "ink-subtle",
  "accent",
  "accent-strong",
  "success",
  "warning",
  "danger",
  "risk-very-low",
  "risk-low",
  "risk-medium",
  "risk-high",
  "risk-very-high",
  "agent-logiq",
  "agent-protolab",
  "agent-pactiq",
];

const GROUNDS = ["canvas", "card", "surface", "surface-secondary"];

/** A tinted mark: its text on its own tint. DESIGN.md promises at least 4.76:1. */
const TINTED = [
  ["accent", "accent-tint"],
  ["accent-strong", "accent-tint"],
  ["success", "success-tint"],
  ["warning", "warning-tint"],
  ["danger", "danger-tint"],
  ["risk-very-low", "risk-very-low-tint"],
  ["risk-low", "risk-low-tint"],
  ["risk-medium", "risk-medium-tint"],
  ["risk-high", "risk-high-tint"],
  ["risk-very-high", "risk-very-high-tint"],
  ["agent-logiq", "agent-logiq-tint"],
  ["agent-protolab", "agent-protolab-tint"],
  ["agent-pactiq", "agent-pactiq-tint"],
];

describe("the approved palette", () => {
  it.each(Object.entries(APPROVED))("%s is %s", (name, value) => {
    expect(hex(name)).toBe(value);
  });

  it("keeps the page, the card and the two surfaces apart, lightest card first", () => {
    const order = ["card", "surface", "canvas", "surface-secondary"].map((n) => luminance(hex(n)));
    expect(order).toEqual([...order].sort((a, b) => b - a));
    expect(new Set(order).size).toBe(order.length);
  });

  it("gives the card radius the approved 0.875rem", () => {
    expect(CSS).toMatch(/--radius-lg:\s*0\.875rem/);
  });

  it("draws every elevation level in warm ink, never in black", () => {
    const shadows = [...CSS.matchAll(/--shadow-[a-z-]+:([^;]+);/g)].map((m) => m[1] as string);
    expect(shadows).toHaveLength(4);
    for (const shadow of shadows) {
      expect(shadow).not.toMatch(/rgb\(0 0 0/);
      expect(shadow).toMatch(/rgb\(28 26 23/);
      // The Ring Rule: the layer's edge is the 1px ring inside its shadow.
      expect(shadow).toMatch(/0 0 0 1px/);
    }
  });
});

describe("contrast", () => {
  it.each(TEXT.flatMap((text) => GROUNDS.map((ground) => [text, ground])))(
    "%s on %s clears 4.5:1",
    (text, ground) => {
      expect(ratio(text, ground)).toBeGreaterThanOrEqual(4.5);
    },
  );

  it.each(TINTED)("%s on %s clears 4.76:1", (text, tint) => {
    expect(ratio(text, tint)).toBeGreaterThanOrEqual(4.76);
  });

  it.each(GROUNDS)("border-strong clears 3:1 on %s, so a field has a boundary", (ground) => {
    expect(ratio("border-strong", ground)).toBeGreaterThanOrEqual(3);
  });

  it.each(["accent", "success", "warning", "danger"])(
    "a solid %s carries its own foreground at 4.5:1",
    (fill) => {
      expect(ratio(fill, "card")).toBeGreaterThanOrEqual(4.5);
    },
  );

  it("keeps the risk bar visible as a non-text mark (3:1)", () => {
    expect(ratio("risk-medium-bar", "canvas")).toBeGreaterThanOrEqual(3);
  });
});

// Action and state can't be told apart by hue once both are green, so they are told
// apart by treatment: the accent is the one colour that is ever a solid fill, and a state is always
// its own colour on its own tint, with an icon and a word beside it.
describe("The Action Green Rule", () => {
  it("keeps the state green on the warm side of the accent", () => {
    const part = (name: string, i: number): number => parseInt(hex(name).slice(i, i + 2), 16);
    expect(part("success", 1)).toBeGreaterThan(part("accent", 1)); // more red
    expect(part("success", 5)).toBeLessThan(part("accent", 5)); // less blue
  });

  it("has no component filling a status colour", () => {
    const sources = globSync("{features,ui}/**/*.tsx", { cwd: import.meta.dirname + "/.." });
    const filled = sources.filter((file) =>
      /\bbg-(success|warning|danger)(?!-tint)\b/.test(
        readFileSync(join(import.meta.dirname, "..", file), "utf8"),
      ),
    );
    expect(filled).toEqual([]);
  });

  it("keeps the browser chrome on the page's own colour", () => {
    // The one place a token value is written twice: a `theme-color` meta tag can't read a variable.
    const layout = readFileSync(join(import.meta.dirname, "../app/layout.tsx"), "utf8");
    expect(layout).toContain(`themeColor: "${hex("canvas")}"`);
  });

  it("has no raw colour outside the token file", () => {
    const sources = globSync("{app,features,lib,ui}/**/*.{ts,tsx,css}", {
      cwd: import.meta.dirname + "/..",
    });
    const raw = sources
      .filter((file) => !file.includes(".test.") && file !== "app/layout.tsx")
      .filter((file) =>
        /#[0-9a-fA-F]{6}\b/.test(readFileSync(join(import.meta.dirname, "..", file), "utf8")),
      );
    expect(raw).toEqual([]);
  });
});
