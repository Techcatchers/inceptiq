// Home's composer grows with its text, from 2 lines up to 12, then scrolls.
import { expect, test } from "@playwright/test";
import { crWorld, mockRequests } from "./fixtures/requests";

test("the composer grows line by line up to 12 lines, then scrolls", async ({ page }) => {
  await mockRequests(page, crWorld({}));
  await page.goto("/");
  const box = page.getByRole("textbox", { name: "Describe a change in Commission FY27" });
  const lines = (n: number) =>
    Array.from({ length: n }, (_, i) => `Line ${String(i + 1)}`).join("\n");
  const size = () =>
    box.evaluate((el) => ({
      height: el.clientHeight,
      line: parseFloat(getComputedStyle(el).lineHeight),
      scrolls: el.scrollHeight > el.clientHeight,
    }));
  const empty = await size();
  expect(Math.round(empty.height / empty.line)).toBe(2);
  await box.fill(lines(6));
  const six = await size();
  expect(Math.round(six.height / six.line)).toBe(6);
  expect(six.scrolls).toBe(false);
  await box.fill(lines(20));
  const twenty = await size();
  expect(Math.round(twenty.height / twenty.line)).toBe(12);
  expect(twenty.scrolls).toBe(true);
});
