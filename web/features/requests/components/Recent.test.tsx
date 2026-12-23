// Recent's rows, groups and Home's Show more (the request-rows design): no pills, line 2's
// status then the risk mark; grouped lists split into Needs you, then In progress, by needsYou (a
// failed run with Try again counts), empty groups not drawn, counts the whole group's; flat lists have
// no bands; with `initial`, the first few in grouped order, then 10 more a press, focus on the first
// new row and a polite count.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { summary } from "@/test/cr-list";
import type { S } from "@/test/fixtures";
import { act, stageAt } from "@/test/stage";
import type { CrSummary } from "../list-schemas";
import { Recent } from "./Recent";

const approve = stageAt({
  step: "approve",
  state: "action",
  label: "PROTOLAB's results are ready for you to approve",
  action: act("Approve the behaviour", { primary: true }),
});
const running = stageAt({ step: "simulate", state: "running", label: "PROTOLAB is simulating" });
const failed = (canSteer: boolean) =>
  stageAt({
    step: "understand",
    state: "failed",
    label: "LOGIQ didn't finish reading the request",
    action: canSteer ? act("Try again", { kind: "retry", primary: true }) : null,
  });

const cr = (i: number, stage = running, risk: S["RiskBadge"] | null = null): CrSummary =>
  summary({ id: `CR-${String(2000 + i)}`, title: `Request ${String(i + 1)}`, risk, stage });
const MEDIUM = { level: 3, label: "Medium" as const, phase: "provisional" as const };

const groups = () => screen.queryAllByRole("group");
const groupNamed = (name: string) => screen.getByRole("group", { name });
const rowsIn = (el: HTMLElement) => within(el).getAllByRole("listitem");
const ids = () => screen.getAllByRole("listitem").map((li) => li.dataset.cr);

describe("Recent", () => {
  it("draws a row with no pills: the title, then the status, time and ID, and the risk mark", () => {
    render(<Recent crs={[cr(0, approve, MEDIUM), cr(1)]} />);
    const [first, second] = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(first).toHaveTextContent(
      /^Request 1Step 3 of 4, Approve: Approve the behaviour · .+ · CR-2000Risk 3 · Medium$/,
    );
    expect(first).not.toHaveTextContent(/Needs you|provisional/);
    expect(second).toHaveTextContent(/PROTOLAB is simulating.*Risk Not assessed$/);
    const link = screen.getByRole("link", { name: "Request 1" });
    expect(link.className).toContain("line-clamp-2");
    // The link is described by its status and its risk.
    expect(link).toHaveAccessibleDescription(
      /^Step 3 of 4, Approve: ?Approve the behaviour.+CR-2000 ?Risk ?3 · Medium$/,
    );
    // Flat: no group bands.
    expect(groups()).toHaveLength(0);
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("groups into Needs you, then In progress, by needsYou: a failed run you can retry needs you", () => {
    render(
      <Recent grouped crs={[cr(0), cr(1, failed(true)), cr(2, failed(false)), cr(3, approve)]} />,
    );
    expect(screen.getByText("4 requests")).toBeInTheDocument();
    expect(groups()).toHaveLength(2);
    // Newest first inside each group: the API's order holds.
    expect(rowsIn(groupNamed("Needs you, 2")).map((li) => li.dataset.cr)).toEqual([
      "CR-2001",
      "CR-2003",
    ]);
    expect(rowsIn(groupNamed("In progress, 2")).map((li) => li.dataset.cr)).toEqual([
      "CR-2000",
      "CR-2002",
    ]);
    // Needs you first, and its band has no rule above it (the header's is there).
    const [a, b] = groups();
    expect(a).toHaveAccessibleName("Needs you, 2");
    expect(a?.firstElementChild?.className).toContain("border-t-0");
    expect(b?.firstElementChild?.className).not.toContain("border-t-0");
  });

  it("leaves an empty group out, heading and all", () => {
    render(<Recent grouped crs={[cr(0), cr(1)]} />);
    expect(groups()).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "In progress, 2" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Needs you/ })).not.toBeInTheDocument();
    expect(screen.getByText("2 requests")).toBeInTheDocument();
  });

  it("shows the first few in grouped order, then 10 more a press, focus on the first new row", async () => {
    const user = userEvent.setup();
    // 20 rows, newest first; rows 5 and 12 need you, so they lead.
    const crs = Array.from({ length: 20 }, (_, i) =>
      cr(i, i === 5 || i === 12 ? approve : running),
    );
    render(<Recent crs={crs} grouped initial={3} />);
    expect(ids()).toEqual(["CR-2005", "CR-2012", "CR-2000"]);
    // Counts are the whole group's while only some show.
    expect(groupNamed("Needs you, 2")).toBeInTheDocument();
    expect(groupNamed("In progress, 18")).toBeInTheDocument();
    expect(screen.getByText("20 requests")).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    await user.click(screen.getByRole("button", { name: "Show more" }));
    expect(ids()).toHaveLength(13);
    expect(screen.getByRole("link", { name: "Request 2" })).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent("Showing 13 of 20");
    expect(groupNamed("In progress, 18")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show more" }));
    expect(ids()).toHaveLength(20);
    expect(screen.getByRole("link", { name: "Request 14" })).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent("Showing 20 of 20");
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("starts a band only with its first shown row", () => {
    const crs = Array.from({ length: 5 }, (_, i) => cr(i, approve));
    render(<Recent crs={[...crs, cr(9)]} grouped initial={3} />);
    expect(groups()).toHaveLength(1);
    expect(screen.queryByRole("heading", { name: /In progress/ })).not.toBeInTheDocument();
  });
});
