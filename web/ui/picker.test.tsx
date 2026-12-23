import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Button } from "./button";
import { Picker, type PickerGroup, type PickerItem } from "./picker";

const GROUPS: PickerGroup[] = [
  {
    label: "Departments",
    items: [{ id: "fin", name: "Finance", meta: "Priya Shah signs off", kind: "department" }],
  },
  {
    label: "People in Comp plan FY27",
    items: [
      {
        id: "marcus",
        name: "Marcus Delaney",
        login: "marcus.delaney@kestrel.example",
        meta: "Finance · signed in 13 Nov",
        kind: "person",
      },
      {
        id: "lena",
        name: "Lena Brandt",
        login: "lena.brandt",
        meta: "Compensation",
        kind: "person",
      },
    ],
  },
];

function Single({ onConfirm }: { onConfirm: (item: PickerItem) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Picker
      mode="single"
      isOpen={open}
      onOpenChange={setOpen}
      trigger={<Button variant="secondary">Assign</Button>}
      title="Assign D4 to someone in Finance"
      filterLabel="Filter people in Finance"
      groups={GROUPS}
      footerMeta="You can reassign it until it's answered."
      confirmLabel={(item) => (item ? `Assign to ${item.name.split(" ")[0] ?? ""}` : "Assign")}
      onConfirm={(item) => {
        onConfirm(item);
        setOpen(false);
      }}
    />
  );
}

function Add({ onAdd }: { onAdd: (item: PickerItem) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Picker
      mode="add"
      isOpen={open}
      onOpenChange={setOpen}
      trigger={<Button variant="ghost">Mention</Button>}
      title="Mention a department or person"
      filterLabel="Filter departments and people"
      groups={GROUPS}
      disabledKeys={["fin"]}
      onAdd={onAdd}
    />
  );
}

const PROJECTS: PickerGroup[] = [
  {
    label: "Projects in Kestrel Components",
    items: [
      { id: "comp-fy27", name: "Comp plan FY27", kind: "project" },
      { id: "partner", name: "Partner commission", kind: "project" },
      { id: "snop-2027", name: "S&OP 2027", kind: "project" },
    ],
  },
];

function Choose({ onChoose, action }: { onChoose: (item: PickerItem) => void; action?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <Picker
      mode="choose"
      current="comp-fy27"
      onChoose={onChoose}
      isOpen={open}
      onOpenChange={setOpen}
      trigger={<Button variant="inline">Comp plan FY27</Button>}
      title="Choose a project"
      filterLabel="Search projects"
      groups={PROJECTS}
      placement="bottom"
      noMatch={(text) => `No project matches “${text}”.`}
      footerAction={action && <Button variant="ghost">New project</Button>}
    />
  );
}

describe("Picker", () => {
  it("opens as a labelled dialog anchored to its trigger, on the filter field", async () => {
    const user = userEvent.setup();
    render(<Single onConfirm={vi.fn()} />);
    const trigger = screen.getByRole("button", { name: "Assign" });
    await user.click(trigger);
    const dialog = await screen.findByRole("dialog", { name: "Assign D4 to someone in Finance" });
    const filter = within(dialog).getByRole("searchbox", { name: "Filter people in Finance" });
    await waitFor(() => {
      expect(filter).toHaveFocus();
    });
    expect(within(dialog).getByRole("group", { name: "Departments" })).toBeInTheDocument();
    expect(within(dialog).getAllByRole("option")).toHaveLength(3);
    expect(within(dialog).getByText("You can reassign it until it's answered.")).toBeVisible();
  });

  it("filters on the name and the login before any @, never the meta or the email domain", async () => {
    const user = userEvent.setup();
    render(<Single onConfirm={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Assign" }));
    const dialog = await screen.findByRole("dialog");
    const filter = within(dialog).getByRole("searchbox");
    await user.type(filter, "lena.b");
    expect(
      within(dialog)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["LBLena BrandtCompensation"]);
    await user.clear(filter);
    await user.type(filter, "kestrel");
    expect(filter).toHaveValue("kestrel");
    // React Aria renders the empty state in the listbox, as its one row.
    expect(
      within(dialog)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Nothing matches “kestrel”."]);
    await user.clear(filter);
    await user.type(filter, "signed");
    expect(within(dialog).getByText("Nothing matches “signed”.")).toBeInTheDocument();
  });

  it("in single mode, a choice names the confirm, which is unavailable until then", async () => {
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<Single onConfirm={onConfirm} />);
    await user.click(screen.getByRole("button", { name: "Assign" }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Assign" });
    expect(confirm).toHaveAttribute("aria-disabled", "true");
    await user.click(confirm);
    expect(onConfirm).not.toHaveBeenCalled();
    await user.type(within(dialog).getByRole("searchbox"), "marc");
    await user.keyboard("{ArrowDown}{Enter}");
    expect(within(dialog).getByRole("option", { name: /Marcus Delaney/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await user.click(within(dialog).getByRole("button", { name: "Assign to Marcus" }));
    expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ id: "marcus" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("closes on Esc and gives focus back to the trigger", async () => {
    const user = userEvent.setup();
    render(<Single onConfirm={vi.fn()} />);
    const trigger = screen.getByRole("button", { name: "Assign" });
    await user.click(trigger);
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    await waitFor(() => {
      expect(trigger).toHaveFocus();
    });
  });

  it("in add mode, a pick adds and closes; disabled rows can't be picked", async () => {
    const onAdd = vi.fn();
    const user = userEvent.setup();
    render(<Add onAdd={onAdd} />);
    await user.click(screen.getByRole("button", { name: "Mention" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("option", { name: /Finance/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await user.click(within(dialog).getByRole("option", { name: /Lena Brandt/ }));
    expect(onAdd).toHaveBeenCalledWith(expect.objectContaining({ id: "lena" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("in choose mode, the current row is selected, and a pick chooses and closes", async () => {
    const onChoose = vi.fn();
    const user = userEvent.setup();
    render(<Choose onChoose={onChoose} />);
    await user.click(screen.getByRole("button", { name: "Comp plan FY27" }));
    const dialog = await screen.findByRole("dialog", { name: "Choose a project" });
    expect(within(dialog).getByRole("option", { name: "Comp plan FY27" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(within(dialog).getByRole("option", { name: "S&OP 2027" })).toHaveAttribute(
      "aria-selected",
      "false",
    );
    await user.click(within(dialog).getByRole("option", { name: "S&OP 2027" }));
    expect(onChoose).toHaveBeenCalledWith(expect.objectContaining({ id: "snop-2027" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("in choose mode, picking the current row only closes", async () => {
    const onChoose = vi.fn();
    const user = userEvent.setup();
    render(<Choose onChoose={onChoose} />);
    await user.click(screen.getByRole("button", { name: "Comp plan FY27" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("option", { name: "Comp plan FY27" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(onChoose).not.toHaveBeenCalled();
  });

  it("with no match, hides the group and says so", async () => {
    const user = userEvent.setup();
    render(<Choose onChoose={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Comp plan FY27" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("searchbox", { name: "Search projects" }), "zzz");
    expect(await within(dialog).findByText("No project matches “zzz”.")).toBeInTheDocument();
    expect(within(dialog).queryByText("Projects in Kestrel Components")).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("option", { name: "S&OP 2027" })).not.toBeInTheDocument();
  });

  it("shows the footer action only when it's passed", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<Choose onChoose={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Comp plan FY27" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New project" })).not.toBeInTheDocument();
    unmount();
    render(<Choose onChoose={vi.fn()} action />);
    await user.click(screen.getByRole("button", { name: "Comp plan FY27" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "New project" })).toBeInTheDocument();
  });
});
