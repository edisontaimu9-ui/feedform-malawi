import type { Role } from "./types/api";

export interface NavItem {
  path: string;
  label: string;
  short: string;
  phase: number | null;
  summary: string;
  /** The lowest role that sees this item; left out, every signed-in person does. */
  minRole?: Role;
}

/** Modules appear here when planned; each page states honestly which phase delivers it. */
export const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "Dashboard", short: "Home", phase: null, summary: "System status and progress." },
  {
    path: "/ingredients",
    label: "Ingredients",
    short: "Ingredients",
    phase: null,
    summary: "Ingredient database with sourced nutrient values and supplier prices.",
  },
  { path: "/suppliers", label: "Suppliers", short: "Suppliers", phase: null, summary: "Suppliers and contacts." },
  {
    path: "/data-sources",
    label: "Data sources",
    short: "Sources",
    phase: null,
    summary: "Laboratory reports, references and estimates behind nutrient values.",
  },
  {
    path: "/specifications",
    label: "Specifications",
    short: "Specs",
    phase: null,
    summary: "Broiler nutritional specifications with documented sources.",
  },
  {
    path: "/pearson-square",
    label: "Pearson Square",
    short: "Pearson",
    phase: null,
    summary: "Two-ingredient balancing for a single nutrient target.",
  },
  {
    path: "/formulation",
    label: "Formulation",
    short: "Formulate",
    phase: null,
    summary: "Manual multi-ingredient formulation with live nutrient analysis.",
  },
  {
    path: "/optimiser",
    label: "Optimiser",
    short: "Optimise",
    phase: null,
    summary: "Least-cost linear-programming formulation.",
  },
  {
    path: "/compare",
    label: "Compare",
    short: "Compare",
    phase: null,
    summary: "Compare saved formulations on cost, ingredients and nutrients.",
  },
  {
    path: "/sensitivity",
    label: "Sensitivity",
    short: "What if",
    phase: null,
    summary: "Test what price, availability, transport or limit changes do to the least-cost mix.",
  },
  {
    path: "/assistant",
    label: "Ask FeedForm",
    short: "Ask",
    phase: null,
    summary: "Questions about how to use the app.",
  },
  { path: "/users", label: "Users", short: "Users", phase: null, summary: "People, roles and sign-ins.", minRole: "admin" },
  {
    path: "/audit",
    label: "Audit trail",
    short: "Audit",
    phase: null,
    summary: "Who did what, and when.",
    minRole: "admin",
  },
  {
    path: "/reports",
    label: "Reports",
    short: "Reports",
    phase: null,
    summary: "PDF, CSV and Excel formulation reports.",
  },
];
