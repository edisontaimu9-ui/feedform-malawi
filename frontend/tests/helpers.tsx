import { vi } from "vitest";

export type Handler = (url: URL, init: RequestInit | undefined) => unknown | Response;

/** Routes are "METHOD /path" (path relative to /api/v1); first match wins. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const fn = vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input, "http://test");
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ method, path: path + url.search, body: init?.body ? safeJson(init.body as string) : undefined });
    for (const [key, handler] of Object.entries(routes)) {
      const [m, p] = key.split(" ");
      if (m === method && new RegExp(`^${p}$`).test(path)) {
        const out = await handler(url, init);
        if (out instanceof Response) return out;
        return new Response(out === undefined ? null : JSON.stringify(out), {
          status: out === undefined ? 204 : 200,
        });
      }
    }
    return new Response(
      JSON.stringify({ error: { code: "NOT_FOUND", message: `no mock for ${method} ${path}`, details: [], request_id: null } }),
      { status: 404 },
    );
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export function apiError(status: number, code: string, message: string, details: { field: string; issue: string }[] = []) {
  return new Response(JSON.stringify({ error: { code, message, details, request_id: "r1" } }), { status });
}

export const nutrient = (code: string, name: string, unit = "pct") => ({
  id: code.length,
  code,
  name,
  unit,
  basis: "not_applicable",
  nutrient_group: "proximate",
  display_order: 1,
  species_specific: false,
  description: null,
});

export const category = { id: 1, code: "energy_source", name: "Energy source", sort_order: 1 };
export const source = (over: Record<string, unknown> = {}) => ({
  id: 1,
  source_type: "user_estimate",
  title: "My estimate",
  publisher: null,
  publication_year: null,
  edition: null,
  url: null,
  citation_text: null,
  lab_name: null,
  sample_reference: null,
  notes: null,
  ...over,
});

// ------------------------------------------------------------------ signed-in person (10B2e)

import type { ReactNode } from "react";
import { AuthContext, type AuthValue } from "../src/auth/AuthContext";
import { hasRole } from "../src/auth/roles";
import type { AuthUser, Role } from "../src/types/api";

export const person = (role: Role, over: Partial<AuthUser> = {}): AuthUser => ({
  id: 1,
  username: `test.${role}`,
  display_name: `Test ${role}`,
  role,
  must_change_password: false,
  ...over,
});

/** A signed-in person for a test that renders a screen directly (no server, no cookie). */
export function authValue(role: Role, over: Partial<AuthValue> = {}): AuthValue {
  const user = person(role);
  return {
    status: "signed_in",
    user,
    notice: null,
    error: null,
    signIn: async () => undefined,
    signOut: async () => undefined,
    changePassword: async () => undefined,
    retry: () => undefined,
    can: (minimum) => hasRole(role, minimum),
    ...over,
  };
}

/** Most tests are about what a screen does, so they run as an administrator, who may do everything. */
export function SignedInAs({ role = "admin", children }: { role?: Role; children: ReactNode }) {
  return <AuthContext.Provider value={authValue(role)}>{children}</AuthContext.Provider>;
}
