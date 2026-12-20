import type { SourceType, VerificationStatus } from "../types/api";

const UNIT_LABELS: Record<string, string> = {
  pct: "%",
  kcal_per_kg: "kcal/kg",
  mj_per_kg: "MJ/kg",
  mg_per_kg: "mg/kg",
  iu_per_kg: "IU/kg",
};

export function unitLabel(unit: string): string {
  return UNIT_LABELS[unit] ?? unit;
}

/** Nutrient values are shown exactly as stored (no silent rounding beyond 4 decimals). */
export function formatValue(value: number, unit: string): string {
  const text = new Intl.NumberFormat("en", { maximumFractionDigits: 4 }).format(value);
  return `${text} ${unitLabel(unit)}`;
}

export function formatMoney(amount: string, currencyCode: string, minorUnits = 2): string {
  const n = Number(amount);
  const text = new Intl.NumberFormat("en", {
    minimumFractionDigits: minorUnits,
    maximumFractionDigits: Math.max(minorUnits, 4),
  }).format(n);
  return `${currencyCode} ${text}`;
}

/** Local calendar date as YYYY-MM-DD (not UTC, so late-evening entries keep the right day). */
export function todayLocal(now: Date = new Date()): string {
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${m}-${d}`;
}

export const SOURCE_TYPE_LABELS: Record<SourceType, string> = {
  laboratory: "Laboratory analysis",
  published_reference: "Published reference",
  supplier_provided: "Supplier-provided",
  user_estimate: "User estimate",
};

export const STATUS_LABELS: Record<VerificationStatus, string> = {
  verified: "Verified",
  unverified: "Unverified",
  estimated: "Estimated",
};

/** Which verification statuses are legal for a source type (mirrors the backend rules). */
export const ALLOWED_STATUSES: Record<SourceType, VerificationStatus[]> = {
  laboratory: ["unverified", "verified"],
  published_reference: ["unverified", "verified"],
  supplier_provided: ["unverified"],
  user_estimate: ["estimated"],
};

export type Tone = "ok" | "warn" | "bad" | "muted";

/** One plain label for how far a value can be trusted. */
export function provenanceLabel(
  type: SourceType,
  status: VerificationStatus,
): { text: string; tone: Tone } {
  if (type === "laboratory" && status === "verified") return { text: "Laboratory-verified", tone: "ok" };
  if (type === "published_reference" && status === "verified")
    return { text: "Published reference (verified)", tone: "ok" };
  if (type === "user_estimate") return { text: "Estimated value", tone: "warn" };
  if (type === "supplier_provided") return { text: "Supplier-provided (unverified)", tone: "warn" };
  return { text: `${SOURCE_TYPE_LABELS[type]} (unverified)`, tone: "warn" };
}

/** Plain-language name of a nutrient basis, so digestible bases are never confused. */
export function basisLabel(basis: string): string {
  switch (basis) {
    case "digestible_standardised_ileal":
      return "digestible, standardised ileal";
    case "digestible_apparent_ileal":
      return "digestible, apparent ileal";
    case "digestible_true_ileal":
      return "digestible, true ileal";
    case "total":
      return "total";
    case "available":
      return "available";
    default:
      return "";
  }
}

/** A moment as the reader's own clock shows it, e.g. "19 Dec 2026, 21:40". */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" }).format(date);
}
