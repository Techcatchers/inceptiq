// Where each value comes from (ParamList): a param kept from a signed contract (ADR 0015 §4,
// the `{contract}` source) names that contract, never "Assumed, not decided".
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ParamList } from "./ParamList";

describe("ParamList", () => {
  it("names the signed contract a param was kept from", () => {
    render(
      <ParamList
        params={[
          { name: "credit_basis", value: "net", source: { contract: "CR-1042 v2" } },
          { name: "floor", value: 0, source: { assumed: [0, 1] } },
        ]}
      />,
    );
    const rows = within(
      screen.getByRole("list", { name: "Where each value comes from" }),
    ).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("From CR-1042's contract v2");
    expect(rows[0]).not.toHaveTextContent("Assumed");
    expect(rows[1]).toHaveTextContent("Assumed, not decided");
  });
});
