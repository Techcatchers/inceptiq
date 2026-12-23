import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { AS_EDITOR, CONNECTION } from "@/test/fixtures";
import { AZ_ON, AZ_REFUSED, AZ_SIGN_IN_FAILED, AZ_UNANSWERED } from "@/test/token-fixtures";
import { ConnectionSchema, type Manifest } from "./api";
import { viewFrom } from "./helpers";
import {
  isTokenRow,
  missingToken,
  offersToken,
  tokenAccount,
  tokenCopy,
  tokenHref,
  tokenProblem,
  tokenRefusal,
} from "./token-helpers";

const copy = tokenCopy("azure_devops");
if (!copy) throw new Error("azure_devops has no token copy");

const refused = (body: object) => {
  const error = new ApiError(422, "x", "credentials_refused");
  error.body = { type: "credentials_refused", privileges: [], errors: [], ...body };
  return error;
};
const manifest = (fallback: string | null): Manifest => ({
  id: "azure_devops",
  name: "Azure DevOps",
  version: "0.1.0",
  capabilities: [],
  fallback_auth: fallback,
  enabled: true,
  sign_in: true,
});
const as = (c: unknown) => ConnectionSchema.parse(c);

describe("the token form's refusals, in §11's words", () => {
  it("words auth_refused, the unknown organization and unreachable exactly", () => {
    expect(tokenRefusal(refused({ reason: "auth_refused" }), copy)).toEqual({
      at: "banner",
      message:
        "Azure DevOps refused this token. Check it's for this organization, has Code (Read) and hasn't expired.",
    });
    expect(
      tokenRefusal(refused({ reason: "invalid_field", errors: [{ field: "organization" }] }), copy),
    ).toEqual({ at: "account", message: "No organization by that name." });
    expect(tokenRefusal(refused({ reason: "unreachable" }), copy)).toEqual({
      at: "banner",
      message: "Azure DevOps didn't answer. Try again.",
    });
  });

  it("never shows the server's text for anything else", () => {
    const other = tokenRefusal(new ApiError(500, "secret server words"), copy);
    expect(other.at).toBe("banner");
    expect(other.message).not.toContain("secret server words");
    expect(tokenRefusal(new TypeError("offline"), copy).message).toMatch(/couldn't be reached/);
  });

  it("asks for a blank field before sending", () => {
    expect(missingToken({ account: " ", secret: "x" }, copy)).toEqual({
      at: "account",
      message: "Enter the organization.",
    });
    expect(missingToken({ account: "kestrel-co", secret: "" }, copy)).toEqual({
      at: "secret",
      message: "Paste the personal access token.",
    });
    expect(missingToken({ account: "kestrel-co", secret: "x" }, copy)).toBeNull();
  });
});

describe("which plugins take a token, and which rows have one", () => {
  it("offers the token where the catalog words it and the manifest takes it", () => {
    expect(offersToken("azure_devops", undefined)).toBe(true);
    expect(offersToken("azure_devops", [manifest("api_key")])).toBe(true);
    expect(offersToken("azure_devops", [manifest(null)])).toBe(false);
    expect(offersToken("github", undefined)).toBe(false);
  });

  it("links to the sign-in step's token form, which the URL reads back", () => {
    expect(tokenHref("azure_devops")).toBe(
      "/integrations/?connect=azure_devops&step=signin&with=token",
    );
    expect(viewFrom(new URLSearchParams("connect=azure_devops&with=token"))).toMatchObject({
      plugin: "azure_devops",
      step: "signin",
      token: true,
    });
  });

  it("tells a token row from a sign-in by `via`, for every role", () => {
    expect(isTokenRow(as(AZ_ON))).toBe(true);
    expect(isTokenRow(as(AS_EDITOR(AZ_ON)))).toBe(true);
    expect(tokenAccount(as(AZ_ON))).toBe("kestrel-co");
    expect(isTokenRow(as(AZ_SIGN_IN_FAILED))).toBe(false);
    expect(isTokenRow(as(CONNECTION))).toBe(false);
  });

  it("says why a token row's check failed, from the code admins are sent", () => {
    expect(tokenProblem(as(AZ_ON))).toBeNull();
    expect(tokenProblem(as(AZ_REFUSED))).toBe("refused");
    expect(tokenProblem(as(AZ_UNANSWERED))).toBe("unanswered");
    expect(tokenProblem(as(AS_EDITOR(AZ_REFUSED)))).toBe("unknown");
    // A sign-in's failed check is the reconnect banner's, never the token's.
    expect(tokenProblem(as(AZ_SIGN_IN_FAILED))).toBeNull();
  });
});
