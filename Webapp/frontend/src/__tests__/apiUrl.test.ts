/* Where the API lives, decided at build time.
 *
 * This is the piece that fails silently. Get it wrong and the site builds, loads,
 * renders its shell, and then every request 404s against the static origin - which
 * looks like an outage rather than a misconfiguration.
 */

import { afterEach, describe, expect, it, vi } from "vitest";

import { apiUrl, register } from "../api";

describe("apiUrl", () => {
  it("leaves paths relative when no base is configured", () => {
    // The development default. Vite proxies /api, so the browser talks to one
    // origin and the CORS allowlist stays short.
    expect(apiUrl("/api/spaces")).toBe("/api/spaces");
  });

  it("keeps the path intact", () => {
    expect(apiUrl("/api/molecules/mol_1/structure.svg?width=320")).toBe(
      "/api/molecules/mol_1/structure.svg?width=320",
    );
  });
});

describe("API validation errors", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("renders FastAPI field errors as readable text", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [
              {
                type: "string_pattern_mismatch",
                loc: ["body", "handle"],
                msg: "String should match pattern",
              },
            ],
          }),
          { status: 422, statusText: "Unprocessable Entity" },
        ),
      ),
    );
    await expect(
      register({
        handle: "bad;",
        password: "a-long-enough-password",
        invite_code: "code",
      }),
    ).rejects.toThrow("Handle must start with a letter or number");
  });

  it("renders a short handle error as readable text", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [
              {
                type: "string_too_short",
                loc: ["body", "handle"],
                msg: "String should have at least 2 characters",
              },
            ],
          }),
          { status: 422, statusText: "Unprocessable Entity" },
        ),
      ),
    );
    await expect(
      register({
        handle: "x",
        password: "a-long-enough-password",
        invite_code: "code",
      }),
    ).rejects.toThrow("Handle must contain at least 2 characters");
  });
});

describe("apiUrl with a configured base", () => {
  // The base is read once at module load, because a static host has nothing to
  // read a runtime setting from. So the module has to be re-imported to see it.
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  async function withBase(base: string) {
    vi.stubEnv("VITE_API_BASE", base);
    vi.resetModules();
    return (await import("../api")).apiUrl;
  }

  it("puts the API origin in front of every path", async () => {
    const url = await withBase("https://flex-api.example.org");
    expect(url("/api/spaces")).toBe("https://flex-api.example.org/api/spaces");
  });

  it("does not double the slash when the base carries one", async () => {
    // A trailing slash is the obvious thing to paste, and //api would 404 on
    // some servers and quietly redirect on others.
    const url = await withBase("https://flex-api.example.org/");
    expect(url("/api/spaces")).toBe("https://flex-api.example.org/api/spaces");
  });
});
