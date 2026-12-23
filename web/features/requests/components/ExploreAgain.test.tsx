import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ExploreAgain } from "./ExploreAgain";

const noop = () => undefined;

describe("Explore again's footer", () => {
  it("names the connection's plugin from its manifest, never a hard-coded vendor", () => {
    render(
      <ExploreAgain
        action="explore"
        blocked={{ connectionId: "con_1", name: "Bitbucket" }}
        pending={false}
        onPress={noop}
      />,
    );
    expect(screen.getByRole("link", { name: "Reconnect Bitbucket" })).toHaveAttribute(
      "href",
      "/integrations/?connection=con_1",
    );
  });

  it("says Reconnect the connection when the manifest isn't known", () => {
    render(
      <ExploreAgain
        action="explore"
        blocked={{ connectionId: "con_1", name: null }}
        pending={false}
        onPress={noop}
      />,
    );
    expect(screen.getByRole("link", { name: "Reconnect the connection" })).toBeInTheDocument();
  });

  it("says Retry syncs and maps again before LOGIQ reads", () => {
    render(<ExploreAgain action="retry" blocked={null} pending={false} onPress={noop} />);
    expect(
      screen.getByText("Syncs the repos again, maps the impact, and LOGIQ reads it again"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });
});
