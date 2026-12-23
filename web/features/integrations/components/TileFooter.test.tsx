import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PROJECTS } from "@/test/fixtures";
import { renderApp } from "@/test/render";
import { CATALOG } from "../catalog";
import { viewFrom } from "../helpers";
import { TileFooter } from "./TileFooter";

const project = PROJECTS[0];

describe("Connect, from a tile", () => {
  it.each(CATALOG.filter((e) => e.reads).map((e) => [e.id, e] as const))(
    "%s: the tile's Connect opens a flow viewFrom accepts, at the sign-in",
    (id, entry) => {
      const manifest = {
        id,
        name: entry.name,
        version: "1.0.0",
        capabilities: [],
        enabled: true,
        sign_in: true,
      };
      const { unmount } = renderApp(
        <TileFooter
          entry={entry}
          manifest={manifest}
          connection={undefined}
          project={project ?? null}
          isAdmin
        />,
      );
      const href = screen.getByRole("link", { name: `Connect ${entry.name}` }).getAttribute("href");
      const query = new URL(href ?? "", "https://app.example").searchParams;
      expect(viewFrom(query)).toMatchObject({ kind: "connect", plugin: id, step: "signin" });
      unmount();
    },
  );

  it("and nothing without a descriptor connects", () => {
    for (const entry of CATALOG.filter((e) => !e.reads)) {
      expect(viewFrom(new URLSearchParams(`connect=${entry.id}`))).toMatchObject({
        kind: "overview",
      });
    }
  });
});
