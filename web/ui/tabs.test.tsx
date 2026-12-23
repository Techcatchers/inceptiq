// One panel rendered for the selected tab (the CR page, Contract, Requests, Knowledge base): after
// a switch, the selected tab's aria-controls must name the panel on the page (20 Nov: it kept the
// first tab's id, an axe aria-valid-attr-value failure).
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TabBar, TabPanel, Tabs } from "./tabs";

const ITEMS = [
  { id: "impact", label: "Impact" },
  { id: "foryou", label: "For you" },
];
const page = (tab: string) => (
  <Tabs selected={tab} onSelect={() => undefined}>
    <TabBar label="CR tabs" items={ITEMS} />
    <TabPanel id={tab}>{tab}</TabPanel>
  </Tabs>
);

describe("TabPanel", () => {
  it("is the panel the selected tab controls, after a switch too", () => {
    const { rerender } = render(page("impact"));
    rerender(page("foryou"));
    const tab = screen.getByRole("tab", { name: "For you" });
    expect(tab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel").id).toBe(tab.getAttribute("aria-controls"));
  });
});
