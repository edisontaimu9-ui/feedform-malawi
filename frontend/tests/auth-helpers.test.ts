import { describe, expect, it } from "vitest";
import { ROLES, hasRole } from "../src/auth/roles";
import { describeEvent, eventLabel } from "../src/features/audit/describe";
import { deviceName } from "../src/utils/device";
import { formatDateTime } from "../src/utils/format";
import type { AuditEvent } from "../src/types/api";

const event = (over: Partial<AuditEvent>): AuditEvent => ({
  id: 1,
  created_at: "2026-12-19T10:00:00Z",
  user_id: 1,
  username: "amina",
  event: "login",
  method: null,
  path: null,
  status_code: null,
  request_id: null,
  ip_address: null,
  detail: null,
  ...over,
});

describe("roles", () => {
  it("each role includes the ones before it", () => {
    for (const [i, role] of ROLES.entries()) {
      for (const [j, minimum] of ROLES.entries()) expect(hasRole(role, minimum)).toBe(i >= j);
    }
  });

  it("gives nothing to nobody or to a role it does not know", () => {
    expect(hasRole(null, "viewer")).toBe(false);
    expect(hasRole(undefined, "viewer")).toBe(false);
    expect(hasRole("superuser", "viewer")).toBe(false);
    expect(hasRole("", "viewer")).toBe(false);
  });
});

describe("describing audit events", () => {
  it("names every event and falls back to the raw name for one it does not know", () => {
    expect(eventLabel("login_failed")).toBe("Failed sign-in");
    expect(eventLabel("data_changed")).toBe("Data changed");
    expect(eventLabel("something_new")).toBe("something_new");
  });

  it("describes a data change by its route, not by the body", () => {
    const e = event({ event: "data_changed", method: "PATCH", path: "/suppliers/7", status_code: 200, detail: { route: "/suppliers/{supplier_id}" } });
    expect(describeEvent(e)).toBe("PATCH /suppliers/{supplier_id} → 200");
    expect(describeEvent(event({ event: "data_changed", method: "DELETE", path: "/prices/3", status_code: 204 }))).toBe(
      "DELETE /prices/3 → 204",
    );
  });

  it("describes a user change with before and after, and the sign-ins it ended", () => {
    const e = event({
      event: "user_updated",
      detail: {
        by: 1,
        changes: { role: { from: "viewer", to: "nutritionist" }, is_active: { from: true, to: false }, display_name: { from: "A", to: "B" } },
        sessions_revoked: 2,
      },
    });
    expect(describeEvent(e)).toBe("role: viewer → nutritionist; active: yes → no; name: A → B; 2 sign-in(s) ended");
  });

  it("describes the other administrator actions", () => {
    expect(describeEvent(event({ event: "user_created", detail: { role: "viewer" } }))).toBe("role: viewer");
    expect(describeEvent(event({ event: "login_failed", detail: { reason: "wrong_password" } }))).toBe("wrong password");
    expect(describeEvent(event({ event: "account_locked", detail: { minutes: 15 } }))).toBe("for 15 minutes");
    expect(describeEvent(event({ event: "sessions_revoked", detail: { count: 3 } }))).toBe("3 sign-in(s) ended");
    expect(describeEvent(event({ event: "password_reset", detail: { sessions_revoked: 1 } }))).toBe("1 sign-in(s) ended");
    expect(describeEvent(event({ event: "account_unlocked", detail: { was_locked: false } }))).toBe(
      "was not locked, wrong attempts cleared",
    );
    expect(describeEvent(event({ event: "account_unlocked", detail: { was_locked: true } }))).toBe("");
  });

  it("copes with events that carry no detail or odd detail", () => {
    expect(describeEvent(event({ event: "login" }))).toBe("");
    expect(describeEvent(event({ event: "user_updated", detail: { changes: "nonsense" } }))).toBe("");
    expect(describeEvent(event({ event: "user_updated", detail: { changes: { role: "x" } } }))).toBe("role");
    expect(describeEvent(event({ event: "brand_new", detail: { a: 1 } }))).toBe("");
  });
});

describe("device names", () => {
  it.each([
    ["Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/126.0 Mobile Safari/537.36", "Chrome on Android"],
    ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36 Edg/126.0", "Edge on Windows"],
    ["Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0", "Firefox on Windows"],
    ["Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Version/17.5 Safari/604.1", "Safari on iPhone or iPad"],
    ["Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 CriOS/126.0 Safari/604.1", "Chrome on iPhone or iPad"],
    ["Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/17.5 Safari/605.1.15", "Safari on Mac"],
    ["Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36 OPR/110.0", "Opera on Linux"],
    ["curl/8.5.0", "Unknown device"],
  ])("%s", (ua, expected) => {
    expect(deviceName(ua)).toBe(expected);
  });

  it("copes with a missing user agent", () => {
    expect(deviceName(null)).toBe("Unknown device");
    expect(deviceName(undefined)).toBe("Unknown device");
    expect(deviceName("")).toBe("Unknown device");
  });
});

describe("dates", () => {
  it("shows a moment and copes with a missing or broken one", () => {
    expect(formatDateTime("2026-12-19T10:05:00Z")).toMatch(/2026/);
    expect(formatDateTime(null)).toBe("—");
    expect(formatDateTime(undefined)).toBe("—");
    expect(formatDateTime("not a date")).toBe("—");
  });
});
