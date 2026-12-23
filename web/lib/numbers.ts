// Counts, money and rates on screen: grouped and tabular-ready, through Intl. Note: en-GB, as
// lib/dates.ts. Money arrives as integer cents and rates as basis points (ADR 0004 §6); these only
// format what the API computed, they never compute a figure.
const COUNT = new Intl.NumberFormat("en-GB");
const DOLLARS = new Intl.NumberFormat("en-GB", {
  style: "currency",
  currency: "USD",
  currencyDisplay: "narrowSymbol", // "$", not en-GB's "US$"
  maximumFractionDigits: 0,
});
const CENTS = new Intl.NumberFormat("en-GB", {
  style: "currency",
  currency: "USD",
  currencyDisplay: "narrowSymbol",
});
const PERCENT = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 });
const TIMES = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 });

/** 1043210 -> "1,043,210"; null or undefined -> "–". */
export function formatCount(value: number | null | undefined): string {
  return value == null ? "–" : COUNT.format(value);
}

/** The retired seeded commission engine's money (CR-1042's fixture, in USD): 2400000 -> "$24,000";
 * 2400050 -> "$24,000.50". Only its screens use it; every other figure takes its currency from its
 * unit (`formatValue`, `formatOutput`), and none is ever assumed. */
export function formatEngineUsd(cents: number): string {
  return cents % 100 === 0 ? DOLLARS.format(cents / 100) : CENTS.format(cents / 100);
}

const USD_2DP = new Intl.NumberFormat("en-GB", {
  style: "currency",
  currency: "USD",
  currencyDisplay: "narrowSymbol",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** A model cost in micro-dollars: 730000 -> "$0.73", 0 -> "$0.00", 4200 -> "<$0.01". From the exact
 * decimal string ("730000E-6"), never a float division. */
export function formatMicroUsd(micro: number): string {
  if (micro > 0 && micro < 10_000) return "<$0.01";
  return USD_2DP.format(`${String(micro)}E-6` as Intl.StringNumericLiteral);
}

/** 800 -> "8%"; 10000 -> "100%"; 825 -> "8.25%". */
export function formatPercent(bp: number): string {
  return `${PERCENT.format(bp / 100)}%`;
}

/** A multiplier in basis points: 15000 -> "1.5×". */
export function formatTimes(bp: number): string {
  return `${TIMES.format(bp / 10_000)}×`;
}

const MONEY_UNIT = /^([A-Z]{3}) cents$/;
const CURRENCY = /^[A-Z]{3}$/;
/** ISO 4217's "no currency": the frame's code when no source states one. */
export const NO_CURRENCY = "XXX";
/** A decimal as Python's Decimal or JSON writes one: "791.49…", "-12", "0E-26", "1e+21". No leading
 * zero before a digit ("02134" is a code), no bare "." and no sign but "-". */
const DECIMAL = /^(-?)(0|[1-9]\d*)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/;
// Two decimals or three significant digits, whichever keeps more: 791.4933… -> 791.49, 0.018257… ->
// 0.0183, 492950.30… -> 492,950.3, 0E-26 -> 0. "negative": a negative zero after rounding reads "0".
// "min2": grouped from five digits, so a year reads 2026 and 12345 reads 12,345.
const FIGURE = new Intl.NumberFormat("en-GB", {
  maximumFractionDigits: 2,
  maximumSignificantDigits: 3,
  roundingPriority: "morePrecision",
  signDisplay: "negative",
  useGrouping: "min2",
});
const EXACT = new Intl.NumberFormat("en-GB", {
  maximumFractionDigits: 100, // Intl's cap: `inRange` keeps finer values away from it
  signDisplay: "negative",
  useGrouping: "min2",
});

/** A figure as shown: `exact` only when `text` is rounded. */
export interface Figure {
  text: string;
  exact?: string;
  /** Set by `apart` when it shows the exact value: what `text` would have read rounded. */
  rounded?: string;
}

/** A decimal string's sign, significant digits and the exponent of its first digit: "-0.0183" ->
 * {"-", "183", -2}; zero has no digits. */
function parts(raw: string): { sign: string; digits: string; exp: number } | null {
  const m = DECIMAL.exec(raw);
  if (!m) return null;
  const [, sign = "", int = "", frac = "", e = "0"] = m;
  const all = int + frac;
  const lead = all.length - all.replace(/^0+/, "").length;
  const digits = all.slice(lead).replace(/0+$/, "");
  return { sign, digits, exp: int.length + Number(e) - lead - 1 };
}

/** Whether Intl can draw the value: its first digit between 1E-100 and 1E+300. */
const inRange = ({ digits, exp }: { digits: string; exp: number }) =>
  !digits || (exp <= 300 && exp >= -100);

/** Whether Intl holds every digit: none finer than 1E-100, its cap. */
const lossless = ({ digits, exp }: { digits: string; exp: number }) =>
  !digits || exp - (digits.length - 1) >= -100;

/** Compact scientific form, exactly as written: "1.5E-101", "1E+400". */
function scientific({ sign, digits, exp }: { sign: string; digits: string; exp: number }): string {
  const rest = digits.slice(1);
  return `${sign}${digits[0] ?? "0"}${rest ? `.${rest}` : ""}E${exp >= 0 ? "+" : ""}${String(exp)}`;
}

/** Whether a figure in this unit is rounded: any unit that isn't money ("<ISO 4217> cents" or a bare
 * currency code), and no unit only on a simulation output. */
const rounds = (unit: string | null | undefined, output: boolean): boolean =>
  unit ? !MONEY_UNIT.test(unit) && !CURRENCY.test(unit) : output;

const withUnit = (n: string, unit: string | null | undefined) => (unit ? `${n} ${unit}` : n);

/** A decimal rounded for display, its exact value kept; past Intl's range the exact string itself,
 * in compact scientific form, never a false exact or "∞"; with digits past Intl's cap, the exact value
 * as written. */
function rounded(raw: string, unit: string | null | undefined): Figure {
  const p = parts(raw);
  if (p && !inRange(p)) return { text: withUnit(scientific(p), unit) };
  const n = raw as Intl.StringNumericLiteral;
  const text = withUnit(FIGURE.format(n), unit);
  const exact = withUnit(p && !lossless(p) ? raw : EXACT.format(n), unit);
  return exact === text ? { text } : { text, exact };
}

/** Cents as money in the currency the unit names, from the exact string shifted two places ("406600"
 * -> 4066.00), rounded to the cent, the exact value kept when there's more: "98765.4933…" ->
 * "$987.65", exactly "$987.654933…". "XXX" (no currency stated) is a plain amount, never a guessed
 * symbol: "4,066.00". */
function money(raw: string, currency: string): Figure {
  const p = parts(raw);
  if (!p || !inRange(p) || !lossless(p)) return { text: withUnit(raw, `${currency} cents`) };
  const cents = `${p.sign}${p.digits || "0"}E${String(p.exp - (p.digits.length || 1) + 1 - 2)}`;
  const style =
    currency === NO_CURRENCY
      ? { minimumFractionDigits: 2, maximumFractionDigits: 2 }
      : { style: "currency" as const, currency, currencyDisplay: "narrowSymbol" as const };
  const fmt = (max?: number) =>
    new Intl.NumberFormat("en-GB", {
      ...style,
      ...(max ? { maximumFractionDigits: max } : {}),
    }).format(cents as Intl.StringNumericLiteral);
  const text = fmt();
  const exact = fmt(100);
  return exact === text ? { text } : { text, exact };
}

interface Shape {
  /** A simulation output: rounded even with no unit. */
  output?: boolean;
  /** Code already rounded it by a declared rule: as written. */
  written?: boolean;
}

/** Anything but money: a decimal rounded for display where its unit (or `output`) says so, else as
 * written. */
function plain(raw: string, unit: string | null | undefined, { output, written }: Shape): Figure {
  if (!written && rounds(unit, Boolean(output)) && DECIMAL.test(raw)) return rounded(raw, unit);
  return { text: withUnit(raw, unit) };
}

/** A sandbox output or record value as shown, with its exact value when the shown one is rounded.
 * - Money arrives as cents with the unit "<ISO 4217> cents" (406600, "USD cents" -> "$4,066.00";
 *   "XXX cents", no currency stated, -> "4,066.00"), from the exact decimal string shifted two
 *   places, never a float division; a non-integer is rounded to the cent, its exact value kept.
 * - A number, or a decimal string (scientific too), with any other unit that isn't a currency code
 *   (or with no unit, for a simulation output: `output`) is rounded for display from its exact string,
 *   never a float parse: two decimals or three significant digits, whichever keeps more, en-GB,
 *   grouped from five digits, then the unit ("791.4933282548…", "units" -> "791.49 units"; "0E-26"
 *   -> "0 units"). `exact` is the same value unrounded, only when it differs from `text`. Past Intl's
 *   range (finer than 1E-100, past 1E+300) the text is the exact string in compact scientific form.
 * - `written`: an output code already rounded by a declared rule, its value as written.
 * - Yes or No; "–" for null; a value with no unit (a rule param, "0.0825", stays as written), a
 *   currency code's, or anything else (IDs like "C-0418", codes like "02134") as text, then its unit.
 * It formats, it never computes. */
export function formatFigure(
  value: boolean | number | string | null,
  unit?: string | null,
  opts: Shape = {},
): Figure {
  if (value === null) return { text: "–" };
  if (typeof value === "boolean") return { text: value ? "Yes" : "No" };
  const raw = String(value);
  const currency = unit ? MONEY_UNIT.exec(unit)?.[1] : undefined;
  if (currency && DECIMAL.test(raw)) return money(raw, currency);
  return plain(raw, unit, opts);
}

/** An output as the simulation declares it: its unit; `currency`, the output returning the record's
 * own ISO 4217 code (PROTOLAB 0.6.5, CR-1055); `rounding`, code's declared rule (0.7.0). */
type OutputSpec = { unit?: string | null; currency?: string | null; rounding?: unknown } | null;

/** One output's figure from a call's (or a scenario's) outputs. Money in each record's own currency
 * reads the ISO 4217 code that same call returned for it ("EUR cents" for an entity in euros), else
 * the output's unit; no currency is ever assumed. Rounded for display even with no unit (formatFigure's
 * `output`), unless code already rounded it by a declared rule: then its stored value as written, at
 * the decided precision (a 4-place 0.08254 stays). It formats, it never computes. */
export function formatOutput(
  name: string,
  outputs: Readonly<Record<string, boolean | number | string | null>> | null | undefined,
  spec?: OutputSpec,
): Figure {
  const code = spec?.currency ? outputs?.[spec.currency] : undefined;
  const unit = typeof code === "string" && CURRENCY.test(code) ? `${code} cents` : spec?.unit;
  return formatFigure(outputs?.[name] ?? null, unit, {
    output: true,
    written: Boolean(spec?.rounding),
  });
}

/** Figures shown side by side to be compared: any two that would read alike while their exact values
 * differ show their exact values outright, so different figures never read the same. A figure shown
 * exact keeps its rounded text (`rounded`), so a later pass still sees what it would have read. */
export function apart<T extends Figure>(figures: T[]): T[] {
  const key = (f: Figure) => f.exact ?? f.text;
  const shown = (f: Figure) => f.rounded ?? f.text;
  return figures.map((f) =>
    f.exact && figures.some((g) => shown(g) === shown(f) && key(g) !== key(f))
      ? { ...f, text: f.exact, exact: undefined, rounded: f.text }
      : f,
  );
}

/** formatFigure's text alone, where a figure sits inside a sentence. */
export const formatValue = (value: boolean | number | string | null, unit?: string | null) =>
  formatFigure(value, unit).text;
