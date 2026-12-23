import { describe, expect, it } from "vitest";
import {
  formatCount,
  formatMicroUsd,
  formatEngineUsd,
  formatPercent,
  formatTimes,
  apart,
  formatFigure,
  formatOutput,
  formatValue,
} from "./numbers";

describe("formatCount", () => {
  it("groups thousands, and shows a dash for no value", () => {
    expect(formatCount(1043210)).toBe("1,043,210");
    expect(formatCount(0)).toBe("0");
    expect(formatCount(null)).toBe("–");
    expect(formatCount(undefined)).toBe("–");
  });
});

describe("money and rates", () => {
  it("shows whole dollars, and cents only when there are some", () => {
    expect(formatEngineUsd(2_400_000)).toBe("$24,000");
    expect(formatEngineUsd(0)).toBe("$0");
    expect(formatEngineUsd(2_400_050)).toBe("$24,000.50");
  });

  it("formats basis points as a percentage or a multiplier", () => {
    expect(formatPercent(800)).toBe("8%");
    expect(formatPercent(10_000)).toBe("100%");
    expect(formatPercent(825)).toBe("8.25%");
    expect(formatTimes(15_000)).toBe("1.5×");
    expect(formatTimes(20_000)).toBe("2×");
  });
});

describe("formatValue", () => {
  it("formats integer cents in the unit's currency from the exact decimal string", () => {
    expect(formatValue(406600, "USD cents")).toBe("$4,066.00");
    expect(formatValue(-21400, "USD cents")).toBe("-$214.00");
    expect(formatValue(0, "USD cents")).toBe("$0.00");
    expect(formatValue(1, "USD cents")).toBe("$0.01");
    expect(formatValue(46296, "EUR cents")).toBe("€462.96");
    expect(formatValue("12345678901234567", "USD cents")).toBe("$123,456,789,012,345.67");
    expect(formatValue(406600, "GBP cents")).toBe("£4,066.00");
    expect(formatValue(406600, "INR cents")).toBe("₹4,066.00");
  });

  it("shows money with no currency stated (XXX) as a plain amount, never a guessed symbol", () => {
    expect(formatValue(406600, "XXX cents")).toBe("4,066.00");
    expect(formatValue(-21400, "XXX cents")).toBe("-214.00");
  });

  it("shows booleans, nulls, non-integers, other units and plain text as they are", () => {
    expect(formatValue(true)).toBe("Yes");
    expect(formatValue(false, "USD cents")).toBe("No");
    expect(formatValue(null, "USD cents")).toBe("–");
    expect(formatFigure(12.5, "USD cents")).toEqual({ text: "$0.13", exact: "$0.125" });
    expect(formatValue(12, "days")).toBe("12 days");
    expect(formatValue("4066.00", "USD")).toBe("4066.00 USD");
    expect(formatValue("C-0418")).toBe("C-0418");
    expect(formatValue("02134", "units")).toBe("02134 units");
    expect(formatValue("C-0418", "units")).toBe("C-0418 units");
    expect(formatValue("0.0825")).toBe("0.0825");
    expect(formatValue("1.", "units")).toBe("1. units");
  });
});

describe("formatFigure", () => {
  it("rounds a decimal in a non-money unit from its exact string, keeping the exact value", () => {
    expect(formatFigure("791.4933282548091068274123968", "units")).toEqual({
      text: "791.49 units",
      exact: "791.4933282548091068274123968 units",
    });
    expect(formatFigure("0.01825741858350553711523232609", "units")).toEqual({
      text: "0.0183 units",
      exact: "0.01825741858350553711523232609 units",
    });
    expect(formatFigure("492950.3048152948304829184756", "units")).toEqual({
      text: "492,950.3 units",
      exact: "492,950.3048152948304829184756 units",
    });
    expect(formatFigure("-0.004", "units")).toEqual({ text: "-0.004 units" });
    expect(formatFigure("-0.0000001", "units").text).toBe("-0.0000001 units");
    expect(formatFigure(1e21, "units").text).toBe("1,000,000,000,000,000,000,000 units");
  });

  it("reads Python's scientific zero as 0, with nothing to show on hover", () => {
    expect(formatFigure("0E-26", "units")).toEqual({ text: "0 units" });
    expect(formatFigure("-0E-3", "units")).toEqual({ text: "0 units" });
    expect(formatFigure("1.5E+3", "units")).toEqual({ text: "1500 units" });
  });

  it("rounds money in cents that isn't an integer to the cent, keeping the exact value", () => {
    expect(formatFigure("98765.4933282548091068274123968", "USD cents")).toEqual({
      text: "$987.65",
      exact: "$987.654933282548091068274123968",
    });
    expect(formatFigure("-21400.5", "USD cents")).toEqual({ text: "-$214.01", exact: "-$214.005" });
    expect(formatFigure("1E+3", "USD cents")).toEqual({ text: "$10.00" });
  });

  it("groups from five digits: a year stays as written", () => {
    expect(formatFigure(2026, "units")).toEqual({ text: "2026 units" });
    expect(formatFigure("12345.678", "units")).toEqual({
      text: "12,345.68 units",
      exact: "12,345.678 units",
    });
  });

  it("rounds an output with no unit; a param with no unit stays as written", () => {
    expect(formatOutput("x", { x: "0.01825741858350553711523232609" })).toEqual({
      text: "0.0183",
      exact: "0.01825741858350553711523232609",
    });
    expect(formatOutput("x", { x: "0E-26" })).toEqual({ text: "0" });
    expect(formatValue("0.0825")).toBe("0.0825");
    expect(formatValue("0.01825741858350553711523232609")).toBe("0.01825741858350553711523232609");
  });

  it("shows an output code rounded by a declared rule as written", () => {
    const rule = { places: "rate_places", mode: "rate_mode" };
    expect(formatOutput("x", { x: "0.08254" }, { unit: null, rounding: rule })).toEqual({
      text: "0.08254",
    });
    expect(formatOutput("x", { x: "1523217.0000" }, { unit: "units", rounding: rule })).toEqual({
      text: "1523217.0000 units",
    });
    expect(formatOutput("x", { x: "0.08254" }, { unit: null })).toEqual({
      text: "0.0825",
      exact: "0.08254",
    });
  });

  it("past Intl's range shows the exact string in compact scientific form, never a false exact", () => {
    expect(formatFigure("1.5E-101", "units")).toEqual({ text: "1.5E-101 units" });
    expect(formatFigure("1E+400", "units")).toEqual({ text: "1E+400 units" });
    expect(formatFigure("-0.000123E-99", "units")).toEqual({ text: "-1.23E-103 units" });
    const fine = `0.1${"1".repeat(105)}`;
    expect(formatFigure(fine, "units")).toEqual({ text: "0.111 units", exact: `${fine} units` });
  });

  it("shows figures that round alike by their exact values, when compared", () => {
    const a = formatFigure("791.4933", "units");
    const b = formatFigure("791.4911", "units");
    const c = formatFigure("12.5", "units");
    expect(apart([a, b, c]).map((f) => f.text)).toEqual([
      "791.4933 units",
      "791.4911 units",
      "12.5 units",
    ]);
    expect(apart([a, a])).toEqual([a, a]);
  });

  it("gives no exact value when nothing was rounded, only grouped", () => {
    expect(formatFigure(12, "days")).toEqual({ text: "12 days" });
    expect(formatFigure(12345, "days")).toEqual({ text: "12,345 days" });
    expect(formatFigure(406600, "USD cents")).toEqual({ text: "$4,066.00" });
    expect(formatFigure("C-0418")).toEqual({ text: "C-0418" });
  });
});

describe("formatMicroUsd", () => {
  it("shows two decimals, under a cent as <$0.01, and nothing as $0.00", () => {
    expect(formatMicroUsd(730_000)).toBe("$0.73");
    expect(formatMicroUsd(1_234_560_000)).toBe("$1,234.56");
    expect(formatMicroUsd(10_000)).toBe("$0.01");
    expect(formatMicroUsd(9_999)).toBe("<$0.01");
    expect(formatMicroUsd(1)).toBe("<$0.01");
    expect(formatMicroUsd(0)).toBe("$0.00");
  });

  it("rounds half a cent up, from the exact decimal", () => {
    expect(formatMicroUsd(14_999)).toBe("$0.01");
    expect(formatMicroUsd(15_000)).toBe("$0.02");
    expect(formatMicroUsd(1_005_000)).toBe("$1.01");
  });
});

describe("formatOutput", () => {
  const cash = { unit: "XXX cents", currency: "local_currency" };

  it("keeps the record's own currency on rounded, non-integer cents, with the exact value", () => {
    expect(formatOutput("cash", { cash: "406600.4933", local_currency: "EUR" }, cash)).toEqual({
      text: "€4,066.00",
      exact: "€4,066.004933",
    });
    expect(formatOutput("cash", { cash: "406600.4933" }, cash)).toEqual({
      text: "4,066.00",
      exact: "4,066.004933",
    });
  });

  it("shows money in each record's own currency from the code the same call returned", () => {
    expect(formatOutput("cash", { cash: 406600, local_currency: "EUR" }, cash).text).toBe(
      "€4,066.00",
    );
    expect(formatOutput("cash", { cash: 406600, local_currency: "INR" }, cash).text).toBe(
      "₹4,066.00",
    );
  });

  it("falls back to the output's unit: no code, or an output with one currency", () => {
    expect(formatOutput("cash", { cash: 406600 }, cash).text).toBe("4,066.00");
    expect(formatOutput("cash", { cash: 406600, local_currency: "euro" }, cash).text).toBe(
      "4,066.00",
    );
    expect(formatOutput("pay", { pay: 100 }, { unit: "GBP cents" }).text).toBe("£1.00");
    expect(formatOutput("pay", undefined, { unit: "GBP cents" }).text).toBe("–");
  });
});
