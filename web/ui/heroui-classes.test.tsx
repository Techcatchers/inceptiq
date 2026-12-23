// HeroUI's slot components merge their className a second time, with Tailwind's default theme, which
// drops a theme size next to a colour (text-title + text-ink keeps only one). These parts must keep
// both: the size and colour either come from HeroUI's own (token-set) defaults or sit on an inner span.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Avatar } from "./avatar";
import { Badge } from "./badge";
import { Banner } from "./banner";
import { Button } from "./button";
import { Card, CardFooter } from "./card";
import { Chip } from "./chip";
import { Menu } from "./menu";
import { OrgMark } from "./org-mark";
import { Description, FieldError, Input, Label, TextField } from "./text-field";

const classes = (el: Element | null) => (el?.getAttribute("class") ?? "").split(/\s+/);

describe("ui/ classes survive HeroUI's merge", () => {
  it("text fields: HeroUI's sizes and colours, plus ours", () => {
    render(
      <TextField isInvalid>
        <Label>Name</Label>
        <Input mono />
        <Description>Help</Description>
        <FieldError>Wrong</FieldError>
      </TextField>,
    );
    expect(classes(screen.getByText("Name"))).toEqual(
      expect.arrayContaining(["label", "after:hidden"]),
    );
    expect(classes(screen.getByRole("textbox"))).toEqual(
      expect.arrayContaining(["input", "font-mono", "h-9", "shadow-none"]),
    );
    expect(classes(screen.getByText("Help"))).toContain("description");
    expect(classes(screen.getByText("Wrong"))).toEqual(
      expect.arrayContaining(["field-error", "px-0"]),
    );
  });

  it("badge: tag size and muted ink together", () => {
    render(<Badge>First party</Badge>);
    expect(classes(screen.getByText("First party"))).toEqual(
      expect.arrayContaining(["text-tag", "text-ink-muted", "font-medium"]),
    );
  });

  it("chip: the neutral colour", () => {
    render(<Chip>Arriving in turn</Chip>);
    const chip = screen.getByText("Arriving in turn").closest(".chip");
    expect(classes(chip)).toEqual(expect.arrayContaining(["bg-surface-muted", "text-ink-muted"]));
  });

  it("banner: body size, and the tone's ink on the title", () => {
    render(
      <Banner tone="danger" title="It broke">
        Detail
      </Banner>,
    );
    const alert = screen.getByRole("alert");
    expect(classes(alert)).toEqual(expect.arrayContaining(["text-body", "bg-danger-tint"]));
    expect(classes(screen.getByText("It broke"))).toContain("text-danger");
  });

  it("avatar and org mark: initials keep both size and colour", () => {
    render(
      <>
        <Avatar name="sofia.lindqvist" />
        <OrgMark name="Kestrel" src={null} />
      </>,
    );
    expect(classes(screen.getByText("SL"))).toEqual(
      expect.arrayContaining(["text-tag", "text-ink-muted"]),
    );
    expect(classes(screen.getByText("K"))).toEqual(
      expect.arrayContaining(["text-meta", "text-accent-strong"]),
    );
  });

  it("button: house colour and weight on HeroUI's button", () => {
    render(<Button variant="primary">Save</Button>);
    expect(classes(screen.getByRole("button", { name: "Save" }))).toEqual(
      expect.arrayContaining(["button", "bg-accent", "text-card", "font-semibold"]),
    );
  });

  it("card footer text sits on its own element", () => {
    render(
      <Card>
        <CardFooter>
          <p className="text-meta text-ink-muted">Next: Jira.</p>
        </CardFooter>
      </Card>,
    );
    expect(classes(screen.getByText("Next: Jira."))).toEqual(
      expect.arrayContaining(["text-meta", "text-ink-muted"]),
    );
  });

  it("menu items keep the body size", async () => {
    const user = userEvent.setup();
    render(
      <Menu
        label="Account"
        trigger="Open"
        sections={[
          {
            label: "Go",
            items: [{ id: "a", label: "Business profile", textValue: "Business profile" }],
          },
        ]}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Account" }));
    expect(classes(await screen.findByRole("menuitem", { name: "Business profile" }))).toContain(
      "text-body",
    );
  });
});
