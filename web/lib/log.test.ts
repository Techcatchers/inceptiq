import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { server } from "@/test/msw";
import { logClientError } from "./log";

describe("logClientError", () => {
  it("posts ui.client_error to /api/client-logs, with the path only", async () => {
    const bodies: unknown[] = [];
    const seen = new Promise<void>((resolve) => {
      server.use(
        http.post("/api/client-logs", async ({ request }) => {
          bodies.push(await request.json());
          resolve();
          return new HttpResponse(null, { status: 204 });
        }),
      );
    });
    logClientError(new Error("boom"), "test");
    logClientError("not an error", "test");
    await seen;
    expect(bodies[0]).toMatchObject({
      event: "ui.client_error",
      message: "boom",
      where: "test",
      route: "/",
    });
  });

  it("never throws when the log endpoint fails", () => {
    server.use(http.post("/api/client-logs", () => HttpResponse.error()));
    expect(() => {
      logClientError(new Error("boom"), "test");
    }).not.toThrow();
  });
});
