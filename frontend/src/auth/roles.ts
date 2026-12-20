import type { Role } from "../types/api";

/** Least to most powerful. A role may do everything the roles before it may do. */
export const ROLES: Role[] = ["viewer", "nutritionist", "admin"];

export const ROLE_LABELS: Record<Role, string> = {
  viewer: "Viewer",
  nutritionist: "Nutritionist",
  admin: "Administrator",
};

export const ROLE_SUMMARY: Record<Role, string> = {
  viewer: "Reads everything and uses the calculators; changes nothing.",
  nutritionist: "Also changes data: ingredients, prices, suppliers, specifications, formulations and optimiser runs.",
  admin: "Also manages people, settings and the audit trail.",
};

/** True when `role` is at least `minimum`. A role this code does not know is never enough. */
export function hasRole(role: string | null | undefined, minimum: Role): boolean {
  const have = ROLES.indexOf(role as Role);
  return have >= 0 && have >= ROLES.indexOf(minimum);
}
