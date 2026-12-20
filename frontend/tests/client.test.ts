import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  CLIENT_HEADER,
  request,
  requestFile,
  requestText,
  setAuthEventHandler,
  type AuthEvent,
} from "../src/api/client";
import { api } from "../src/api/client";

function mockFetch(impl: () => Promise<Response>) {
  vi.stubGlobal("fetch", vi.fn(impl));
}

afterEach(() => {
  vi.unstubAllGlobals();
  setAuthEventHandler(null);
});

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


function envelope(status: number, code: string) {
  return new Response(JSON.stringify({ error: { code, message: "m", details: [], request_id: "r" } }), { status });
}

/** The headers of the one call a fetch mock received. */
function sentHeaders(fn: { mock: { calls: [string, RequestInit?][] } }, call = 0): Record<string, string> {
  return (fn.mock.calls[call][1]?.headers ?? {}) as Record<string, string>;
}

describe("api client and the signed-in session (10B2e)", () => {
  it("sends the client header on every call that changes data, and never on a read", async () => {
    const fn = vi.fn(async (_url: string, _init?: RequestInit) => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fn);
    await api.get("/x");
    await api.post("/x", {});
    await api.patch("/x", {});
    await api.delete("/x");
    await request("/x", { method: "PUT", body: "{}" });
    await api.postCsv("/x", "a,b");
    const sent = fn.mock.calls.map((_, i) => sentHeaders(fn, i)["X-FeedForm-Client"]);
    expect(sent).toEqual([undefined, "1", "1", "1", "1", "1"]);
    expect(CLIENT_HEADER).toEqual({ "X-FeedForm-Client": "1" });
  });

  it("sends the header on sign-in and sign-out too, and on a file request that changes data", async () => {
    const fn = vi.fn(async (_url: string, _init?: RequestInit) => new Response("x", { status: 200 }));
    vi.stubGlobal("fetch", fn);
    await api.post("/auth/login", { username: "a", password: "b" });
    await api.post("/auth/logout");
    await requestFile("/comparisons/export", "f.csv", { method: "POST", body: "{}" });
    await requestFile("/formulations/1/report.pdf", "f.pdf");
    await requestText("/ingredients/export");
    expect(fn.mock.calls.map((_, i) => sentHeaders(fn, i)["X-FeedForm-Client"])).toEqual([
      "1",
      "1",
      "1",
      undefined,
      undefined,
    ]);
  });

  it("keeps a caller's own content type for CSV and still adds the header", async () => {
    const fn = vi.fn(async (_url: string, _init?: RequestInit) => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fn);
    await api.postCsv("/ingredients/import", "a,b");
    expect(sentHeaders(fn)).toMatchObject({ "Content-Type": "text/csv", "X-FeedForm-Client": "1" });
  });

  it("sends the cookie with calls to its own origin", async () => {
    const fn = vi.fn(async (_url: string, _init?: RequestInit) => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fn);
    await api.get("/x");
    expect(fn.mock.calls[0][1]?.credentials).toBe("same-origin");
  });

  it("tells the app when a call finds that the session has ended", async () => {
    const seen: AuthEvent[] = [];
    setAuthEventHandler((e) => seen.push(e));
    vi.stubGlobal("fetch", vi.fn(async (_url: string, _init?: RequestInit) => envelope(401, "NOT_AUTHENTICATED")));
    await request("/suppliers").catch(() => undefined);
    await request("/suppliers", { method: "POST", body: "{}" }).catch(() => undefined);
    await requestText("/ingredients/export").catch(() => undefined);
    await requestFile("/formulations/1/report.pdf", "f").catch(() => undefined);
    expect(seen).toEqual(["session_ended", "session_ended", "session_ended", "session_ended"]);
  });

  it("does not treat a wrong password, or the first who-am-I, as an ended session", async () => {
    const seen: AuthEvent[] = [];
    setAuthEventHandler((e) => seen.push(e));
    vi.stubGlobal("fetch", vi.fn(async (_url: string, _init?: RequestInit) => envelope(401, "NOT_AUTHENTICATED")));
    const login = await request("/auth/login", { method: "POST", body: "{}" }).catch((e: unknown) => e);
    const me = await request("/auth/me").catch((e: unknown) => e);
    expect(seen).toEqual([]);
    expect((login as ApiError).status).toBe(401);
    expect((me as ApiError).status).toBe(401);
  });

  it("tells the app when a temporary password must be changed", async () => {
    const seen: AuthEvent[] = [];
    setAuthEventHandler((e) => seen.push(e));
    vi.stubGlobal("fetch", vi.fn(async (_url: string, _init?: RequestInit) => envelope(403, "PASSWORD_CHANGE_REQUIRED")));
    await request("/suppliers").catch(() => undefined);
    expect(seen).toEqual(["password_change_required"]);
  });

  it("stays quiet for other refusals: a role that is too low, a missing header, a lock", async () => {
    const seen: AuthEvent[] = [];
    setAuthEventHandler((e) => seen.push(e));
    for (const [status, code] of [
      [403, "FORBIDDEN"],
      [403, "CLIENT_HEADER_MISSING"],
      [423, "ACCOUNT_LOCKED"],
      [429, "TOO_MANY_ATTEMPTS"],
      [404, "NOT_FOUND"],
    ] as const) {
      vi.stubGlobal("fetch", vi.fn(async (_url: string, _init?: RequestInit) => envelope(status, code)));
      const err = (await request("/x", { method: "POST", body: "{}" }).catch((e: unknown) => e)) as ApiError;
      expect(err.code).toBe(code);
    }
    expect(seen).toEqual([]);
  });

  it("still throws the error when nobody is listening", async () => {
    vi.stubGlobal("fetch", vi.fn(async (_url: string, _init?: RequestInit) => envelope(401, "NOT_AUTHENTICATED")));
    const err = (await request("/suppliers").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(401);
  });
});
