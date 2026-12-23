// Try your own's record fields and their parsing (split from helpers.ts): each field's label, what a
// person types and the record it makes, amounts as whole cents by their digits, never a float; and
// whether Keep and Remove confirm in place (a contract in sign-off). Text in, values out; nothing here
// computes a figure.
import { outputLabel } from "@/features/contract/helpers";
import { NO_CURRENCY } from "@/lib/numbers";
import type { RecordField, SimRecord } from "./schemas";

type Scalar = boolean | number | string | null;

// -- Try your own ---------------------------------------------------------------------------------

const MONEY_UNIT = /^([A-Z]{3}) cents$/;
const MONEY = /^(-?)(\d+)(?:\.(\d{1,2}))?$/;
const INT = /^-?\d+$/;
const DECIMAL = /^-?\d+(?:\.\d+)?$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** The currency of a whole-cents field ("USD cents"), else null. */
export const currencyOf = (f: Pick<RecordField, "type" | "unit">) =>
  f.type === "int" ? (MONEY_UNIT.exec(f.unit ?? "")?.[1] ?? null) : null;

/** The fields a person types: every field but the proposed structure's. */
export const formFields = (fields: RecordField[]) => fields.filter((f) => !f.proposed);

/** "Order total (USD)", "Weight (kg)"; for "XXX cents", "(in the record's currency)" when the
 * frame keeps money in each record's own currency (PROTOLAB 0.6.5), else "(currency not stated)". */
export function fieldLabel(f: RecordField, perRecord = false): string {
  const currency = currencyOf(f);
  const none = perRecord ? "in the record's currency" : "currency not stated";
  const unit =
    currency === NO_CURRENCY
      ? none
      : (currency ?? (f.unit && !MONEY_UNIT.test(f.unit) ? f.unit : null));
  return unit ? `${outputLabel(f.name)} (${unit})` : outputLabel(f.name);
}

/** A record's value as typed: cents as "12000.50", Yes/No as "true"/"false". Text only. */
export function inputOf(f: RecordField, value: Scalar | undefined): string {
  if (value === null || value === undefined) return "";
  if (currencyOf(f) && typeof value === "number") {
    const digits = String(Math.abs(value)).padStart(3, "0");
    return `${value < 0 ? "-" : ""}${digits.slice(0, -2)}.${digits.slice(-2)}`;
  }
  return String(value);
}

export type Parsed = { ok: true; value: Scalar } | { ok: false; error: string };

const fail = (error: string): Parsed => ({ ok: false, error });

/** Whole cents from an amount's digits ("1200.5" → 120050), never through a float. */
function cents(text: string, label: string): Parsed {
  const m = MONEY.exec(text);
  if (!m) return fail(`${label} must be an amount, such as 1200.50.`);
  const value = Number(m[2]) * 100 + Number((m[3] ?? "").padEnd(2, "0"));
  if (!Number.isSafeInteger(value)) return fail(`${label} is too large.`);
  return { ok: true, value: m[1] ? -value : value };
}

const PARSERS: Record<
  RecordField["type"],
  (text: string, label: string, f: RecordField) => Parsed
> = {
  int: (t, label) => {
    if (!INT.test(t)) return fail(`${label} must be a whole number.`);
    const value = Number(t);
    return Number.isSafeInteger(value) ? { ok: true, value } : fail(`${label} is too large.`);
  },
  decimal: (t, label) =>
    DECIMAL.test(t) ? { ok: true, value: t } : fail(`${label} must be a number, such as 12.5.`),
  date: (t, label) => (DATE.test(t) ? { ok: true, value: t } : fail(`${label} must be a date.`)),
  bool: (t) => ({ ok: true, value: t === "true" }),
  enum: (t, label, f) =>
    f.values?.includes(t)
      ? { ok: true, value: t }
      : fail(`Pick one of the values for ${label.toLowerCase()}.`),
  str: (t) => ({ ok: true, value: t }),
};

/** What a person typed, as the record's value: an amount becomes whole cents by its digits (never
 * a float), a decimal stays exact text, Yes/No a boolean. An error names the problem. */
export function parseInput(f: RecordField, raw: string): Parsed {
  const label = outputLabel(f.name);
  const text = f.type === "str" ? raw.trim() : raw.trim().replaceAll(",", "");
  if (!text) return fail(`Enter ${label.toLowerCase()}.`);
  return currencyOf(f) ? cents(text, label) : PARSERS[f.type](text, label, f);
}

/** The record from the form's text, or each field's error. */
export function recordOf(
  fields: RecordField[],
  values: Record<string, string>,
): { record: SimRecord; errors: Record<string, string> } {
  const record: SimRecord = {};
  const errors: Record<string, string> = {};
  for (const f of fields) {
    const parsed = parseInput(f, values[f.name] ?? "");
    if (parsed.ok) record[f.name] = parsed.value;
    else errors[f.name] = parsed.error;
  }
  return { record, errors };
}

// -- Keep and Remove ------------------------------------------------------------------------------

/** A contract is in sign-off: Keep and Remove confirm in place, since they reset signatures. */
export const inSignOff = (status: string) => status === "awaiting_approvals";
