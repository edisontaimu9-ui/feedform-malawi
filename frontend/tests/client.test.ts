import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, request } from "../src/api/client";

function mockFetch(impl: () => Promise<Response>) {
  vi.stubGlobal("fetch", vi.fn(impl));
}

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("returns parsed JSON on success", async () => {
    mockFetch(async () => new Response(JSON.stringify({ status: "ok" }), { status: 200 }));
    await expect(request<{ status: string }>("/health")).resolves.toEqual({ status: "ok" });
  });

  it("maps the backend error envelope to ApiError", async () => {
    const body = {
      error: {
        code: "VALIDATION_ERROR",
        message: "Request validation failed",
        details: [{ field: "decimal_places", issue: "too big" }],
        request_id: "req-9",
      },
    };
    mockFetch(async () => new Response(JSON.stringify(body), { status: 422 }));
    const err = await request("/settings").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    const apiErr = err as ApiError;
    expect(apiErr.status).toBe(422);
    expect(apiErr.code).toBe("VALIDATION_ERROR");
    expect(apiErr.details).toEqual([{ field: "decimal_places", issue: "too big" }]);
    expect(apiErr.requestId).toBe("req-9");
  });

  it("handles non-envelope error bodies", async () => {
    mockFetch(async () => new Response("<html>bad gateway</html>", { status: 502 }));
    const err = (await request("/x").catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe("HTTP_ERROR");
    expect(err.status).toBe(502);
  });

  it("maps network failure to NETWORK_ERROR", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    const err = (await request("/x").catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe("NETWORK_ERROR");
    expect(err.status).toBe(0);
  });

  it("returns undefined for 204", async () => {
    mockFetch(async () => new Response(null, { status: 204 }));
    await expect(request("/x", { method: "DELETE" })).resolves.toBeUndefined();
  });
});
