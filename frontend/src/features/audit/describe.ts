import type { AuditEvent } from "../../types/api";

/** Plain names for the audit events, in the order they are offered as a filter. */
export const EVENT_LABELS: Record<string, string> = {
  login: "Signed in",
  login_failed: "Failed sign-in",
  account_locked: "Account locked",
  logout: "Signed out",
  password_changed: "Password changed",
  password_change_failed: "Wrong current password",
  user_created: "User created",
  user_updated: "User changed",
  password_reset: "Password reset",
  account_unlocked: "Account unlocked",
  sessions_revoked: "Sign-ins ended",
  account_requested: "Account requested",
  account_request_refused: "Account request refused",
  account_approved: "Account approved",
  account_rejected: "Account request rejected",
  data_changed: "Data changed",
};

export function eventLabel(event: string): string {
  return EVENT_LABELS[event] ?? event;
}

const FIELD_LABELS: Record<string, string> = {
  display_name: "name",
  role: "role",
  is_active: "active",
};

function shown(value: unknown): string {
  if (typeof value === "boolean") return value ? "yes" : "no";
  return String(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** One line saying what happened, built only from what the server recorded. */
export function describeEvent(e: AuditEvent): string {
  const detail = e.detail ?? {};
  switch (e.event) {
    case "data_changed": {
      const route = typeof detail.route === "string" ? detail.route : e.path;
      return [e.method, route, e.status_code === null ? null : `→ ${e.status_code}`].filter(Boolean).join(" ");
    }
    case "user_updated": {
      const changes = isRecord(detail.changes) ? detail.changes : {};
      const parts = Object.entries(changes).map(([field, change]) => {
        const label = FIELD_LABELS[field] ?? field;
        return isRecord(change) ? `${label}: ${shown(change.from)} → ${shown(change.to)}` : label;
      });
      if (typeof detail.sessions_revoked === "number") parts.push(`${detail.sessions_revoked} sign-in(s) ended`);
      return parts.join("; ");
    }
    case "user_created":
      return typeof detail.role === "string" ? `role: ${detail.role}` : "";
    case "login_failed":
      return typeof detail.reason === "string" ? detail.reason.replace(/_/g, " ") : "";
    case "account_locked":
      return typeof detail.minutes === "number" ? `for ${detail.minutes} minutes` : "";
    case "sessions_revoked":
      return typeof detail.count === "number" ? `${detail.count} sign-in(s) ended` : "";
    case "password_reset":
      return typeof detail.sessions_revoked === "number" ? `${detail.sessions_revoked} sign-in(s) ended` : "";
    case "account_approved":
      return typeof detail.role === "string" ? `role: ${detail.role}` : "";
    case "account_request_refused":
      return typeof detail.reason === "string" ? detail.reason.replace(/_/g, " ") : "";
    case "account_unlocked":
      return detail.was_locked === false ? "was not locked, wrong attempts cleared" : "";
    default:
      return "";
  }
}
