import { describe, expect, it } from "vitest";
import { qs } from "../src/api/client";
import { ALLOWED_STATUSES, formatMoney, formatValue, provenanceLabel, todayLocal } from "../src/utils/format";

describe("format helpers", () => {
  it("formats values with units and keeps precision", () => {
    expect(formatValue(21.5, "pct")).toBe("21.5 %");
    expect(formatValue(3000, "kcal_per_kg")).toBe("3,000 kcal/kg");
    expect(formatValue(0, "pct")).toBe("0 %");
    expect(formatValue(0.1234, "pct")).toBe("0.1234 %");
  });

  it("formats money with the currency code and minor units", () => {
    expect(formatMoney("1250.5000", "MWK")).toBe("MWK 1,250.50");
    expect(formatMoney("1250.123", "MWK")).toBe("MWK 1,250.123");
  });

  it("uses the local calendar date", () => {
    expect(todayLocal(new Date(2026, 0, 5, 23, 59))).toBe("2026-01-05");
  });

  it("builds query strings without empty values", () => {
    expect(qs({ a: "x", b: "", c: undefined, d: 0, e: false })).toBe("?a=x&d=0&e=false");
    expect(qs({})).toBe("");
  });

  it("never labels estimates or supplier figures as verified", () => {
    expect(provenanceLabel("user_estimate", "estimated").text).toBe("Estimated value");
    expect(provenanceLabel("supplier_provided", "unverified").text).toMatch(/unverified/);
    expect(provenanceLabel("laboratory", "verified").text).toBe("Laboratory-verified");
    expect(provenanceLabel("laboratory", "unverified").tone).toBe("warn");
  });

  it("mirrors the backend rules for allowed statuses", () => {
    expect(ALLOWED_STATUSES.user_estimate).toEqual(["estimated"]);
    expect(ALLOWED_STATUSES.supplier_provided).toEqual(["unverified"]);
    expect(ALLOWED_STATUSES.laboratory).toContain("verified");
  });
});
