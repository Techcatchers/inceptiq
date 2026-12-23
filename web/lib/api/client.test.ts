import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { z } from "zod";
import { server } from "@/test/msw";
import { api, ApiError, apiSend, declared, messageOf } from "./client";

const Thing = z.object({ id: z.string() });

describe("api", () => {
  it("parses a JSON response with its schema", async () => {
    server.use(http.get("/api/thing", () => HttpResponse.json({ id: "t1", extra: true })));
    await expect(api("/api/thing", Thing)).resolves.toEqual({ id: "t1" });
  });

  it("throws ApiError with the status and the backend's detail", async () => {
    server.use(
      http.get("/api/thing", () => HttpResponse.json({ detail: "Nope." }, { status: 403 })),
    );
    const error = await api("/api/thing", Thing).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 403, message: "Nope.", type: null });
  });

  it("keeps an RFC 9457 problem's type", async () => {
    server.use(
      http.get("/api/thing", () =>
        HttpResponse.json(
          { type: "reconnect_needed", detail: "Reconnect it.", status: 409 },
          { status: 409 },
        ),
      ),
    );
    const error = await api("/api/thing", Thing).catch((e: unknown) => e);
    expect(error).toMatchObject({
      status: 409,
      message: "Reconnect it.",
      type: "reconnect_needed",
    });
  });

  it("fails loudly when the shape is wrong", async () => {
    server.use(http.get("/api/thing", () => HttpResponse.json({ id: 1 })));
    await expect(api("/api/thing", Thing)).rejects.toThrow();
  });

  it("sends JSON bodies as JSON and files as themselves", async () => {
    const seen: (string | null)[] = [];
    server.use(
      http.put("/api/thing", ({ request }) => {
        seen.push(request.headers.get("Content-Type"));
        return new HttpResponse(null, { status: 204 });
      }),
    );
    await apiSend("/api/thing", { method: "PUT", body: { a: 1 } });
    await apiSend("/api/thing", { method: "PUT", body: new Blob(["x"], { type: "image/png" }) });
    await apiSend("/api/thing", { method: "PUT" });
    expect(seen).toEqual(["application/json", "image/png", null]);
  });

  it("gives a message for any error", () => {
    expect(messageOf(new Error("boom"))).toBe("boom");
    expect(messageOf("odd")).toBe("Something went wrong.");
  });

  it("declared() returns the schema it checks", () => {
    expect(declared<{ id: string }>()(Thing)).toBe(Thing);
  });
});
