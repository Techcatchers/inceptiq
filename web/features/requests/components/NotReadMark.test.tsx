import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NotReadMark } from "./NotReadMark";

const NOT_READ = "not re-read: LOGIQ re-reads only while questions are open.";

describe("NotReadMark", () => {
  it.each([
    {
      what: "a Jira reply LOGIQ didn't re-read",
      read: false,
      source_system: "jira",
      text: `From Jira · stored, ${NOT_READ}`,
    },
    {
      what: "a reply typed here LOGIQ didn't re-read",
      read: false,
      source_system: null,
      text: `Stored, ${NOT_READ}`,
    },
    { what: "a Jira reply LOGIQ read", read: true, source_system: "jira", text: "From Jira" },
    {
      what: "a system the catalog doesn't list, as-is and capitalised",
      read: true,
      source_system: "servicedesk",
      text: "From Servicedesk",
    },
  ])("marks $what", ({ read, source_system, text }) => {
    const { container } = render(<NotReadMark entry={{ read, source_system }} />);
    expect(container.querySelector("p")?.textContent).toBe(text);
    expect(container.querySelector("button")).toBeNull();
  });

  it.each([
    { what: "a reply typed here that LOGIQ read", read: true },
    { what: "an entry that isn't a reply", read: null },
  ])("shows nothing for $what", ({ read }) => {
    const { container } = render(<NotReadMark entry={{ read, source_system: null }} />);
    expect(container).toBeEmptyDOMElement();
  });
});
