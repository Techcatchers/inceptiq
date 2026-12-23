// Opens CR-1061's Simulate tab on a two-run row (test/simulate-two-runs.ts), with the approve card's
// routes, for the two-run specs.
import type { Page } from "@playwright/test";
import { approveWorld, mockApprove, simWorld, type SimWorld } from "./approve";

export async function openTwo(page: Page, url: string, world: Partial<SimWorld> = {}) {
  const w = simWorld({ twoRun: "ok", ...world });
  await mockApprove(page, w, approveWorld());
  await page.goto(url);
  return w;
}
