export interface ErrorDetail {
  field: string;
  issue: string;
}

export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: ErrorDetail[];
    request_id: string | null;
  };
}

export interface Readiness {
  status: string;
  database: string;
  schema_revision: string;
}

export interface VersionInfo {
  app: string;
  version: string;
  api_version: string;
  environment: string;
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export type SourceType = "laboratory" | "published_reference" | "supplier_provided" | "user_estimate";
export type VerificationStatus = "verified" | "unverified" | "estimated";
export type Availability = "available" | "limited" | "unavailable";

export interface Nutrient {
  id: number;
  code: string;
  name: string;
  unit: string;
  basis: string;
  nutrient_group: string;
  display_order: number;
  species_specific: boolean;
  description: string | null;
}

export interface Category {
  id: number;
  code: string;
  name: string;
  sort_order: number;
}

export interface Currency {
  code: string;
  name: string;
  symbol: string;
  minor_units: number;
}

export interface DataSource {
  id: number;
  source_type: SourceType;
  title: string;
  publisher: string | null;
  publication_year: number | null;
  edition: string | null;
  url: string | null;
  citation_text: string | null;
  lab_name: string | null;
  sample_reference: string | null;
  notes: string | null;
}

export type DataSourceInput = Partial<Omit<DataSource, "id">> & {
  source_type: SourceType;
  title: string;
};

export interface NutrientValue {
  id: number;
  nutrient: Nutrient;
  species_id: number | null;
  value: number;
  data_source: DataSource;
  verification_status: VerificationStatus;
  analysis_date: string | null;
  is_selected: boolean;
  notes: string | null;
}

export interface NutrientEntry {
  nutrient: Nutrient;
  status: "ok" | "missing" | "no_selected_value";
  selected: NutrientValue | null;
  alternatives: NutrientValue[];
}

export interface IngredientSummary {
  id: number;
  name: string;
  category: Category;
  availability_status: Availability;
  is_active: boolean;
  default_min_inclusion_pct: number | null;
  default_max_inclusion_pct: number | null;
  cp: number | null;
  me_poultry: number | null;
  missing_core_count: number;
  updated_at: string;
}

export interface IngredientDetail {
  id: number;
  name: string;
  category: Category;
  description: string | null;
  availability_status: Availability;
  is_active: boolean;
  default_min_inclusion_pct: number | null;
  default_max_inclusion_pct: number | null;
  max_inclusion_rationale: string | null;
  quality_notes: string | null;
  created_at: string;
  updated_at: string;
  nutrients: NutrientEntry[];
  missing_core_nutrients: string[];
  core_complete: boolean;
}

export interface IngredientInput {
  name: string;
  category_id: number;
  description?: string | null;
  availability_status: Availability;
  default_min_inclusion_pct?: number | null;
  default_max_inclusion_pct?: number | null;
  max_inclusion_rationale?: string | null;
  quality_notes?: string | null;
}

export interface Supplier {
  id: number;
  name: string;
  contact_person: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  district: string | null;
  notes: string | null;
  is_active: boolean;
}

export type SupplierInput = Partial<Omit<Supplier, "id" | "is_active">> & { name: string };

export interface Price {
  id: number;
  ingredient_id: number;
  supplier: Supplier;
  price_per_kg: string;
  currency_code: string;
  transport_cost_per_kg: string;
  min_order_kg: number | null;
  available_quantity_kg: number | null;
  availability_status: Availability;
  effective_from: string;
  effective_to: string | null;
  notes: string | null;
}

export interface ComparisonRow {
  price_id: number;
  supplier: Supplier;
  price_per_kg: string;
  transport_cost_per_kg: string;
  comparison_price_per_kg: string;
  delivered_price_per_kg: string;
  transport_share_pct: number;
  availability_status: Availability;
  min_order_kg: number | null;
  available_quantity_kg: number | null;
  effective_from: string;
  rank: number | null;
  difference_per_kg: string | null;
  difference_pct: number | null;
  total_cost: string | null;
  issues: { code: string; message: string; blocking: boolean }[];
}

export interface PriceComparison {
  ingredient_id: number;
  ingredient_name: string;
  price_date: string;
  currency_code: string;
  include_transport: boolean;
  quantity_kg: number | null;
  rows: ComparisonRow[];
  cheapest_supplier_id: number | null;
  cheapest_without_transport_supplier_id: number | null;
  cheapest_with_transport_supplier_id: number | null;
  transport_changes_cheapest: boolean;
  other_currency_prices: number;
  notes: string[];
}

export interface FormulationComparison {
  formulations: {
    id: number;
    name: string;
    method: "manual" | "pearson" | "optimised";
    adequacy_status: FormulationSummary["adequacy_status"];
    specification_name: string | null;
    feeding_stage: string | null;
    batch_size_kg: number;
    currency: string;
    price_date: string;
    transport_included: boolean;
    total_cost: string | null;
    cost_per_kg: string | null;
    cost_per_50kg: string | null;
    cost_per_100kg: string | null;
    rank: number | null;
    difference_per_kg: string | null;
    difference_pct: number | null;
    issues: { code: string; message: string }[];
  }[];
  cheapest_formulation_id: number | null;
  ingredients: {
    ingredient_id: number;
    name: string;
    entries: ({ quantity_kg: number; inclusion_pct: number; price_per_kg: string | null; supplier_name: string | null } | null)[];
  }[];
  nutrients: {
    nutrient_code: string;
    nutrient_name: string;
    unit: string;
    entries: ({ value: number | null; status: string; minimum: number | null; maximum: number | null } | null)[];
  }[];
  notes: string[];
  notice: string;
}

export interface RowIssue {
  row: number;
  column: string | null;
  issue: string;
}

export interface ImportResult {
  validate_only: boolean;
  committed: boolean;
  rows_total: number;
  ingredients_created: number;
  ingredients_matched: number;
  data_sources_created: number;
  values_added: number;
  values_selected: number;
  values_not_selected: number;
  warnings: RowIssue[];
  errors: RowIssue[];
}

// Concentrations are sent as strings so the server reads them as exact decimals.
export type PearsonInput = { ingredient_id: number } | { value: string; name?: string };

export interface PearsonRequest {
  a: PearsonInput;
  b: PearsonInput;
  target: string;
  batch_kg: string;
  nutrient_code: string;
}

export interface PearsonShare {
  ingredient_id: number | null;
  name: string;
  source: "stored" | "entered";
  verification: VerificationStatus | null;
  concentration: number;
  parts: number;
  inclusion_pct: number;
  quantity_kg: number;
}

export interface PearsonResult {
  nutrient_code: string;
  nutrient_name: string;
  unit: string;
  basis: string;
  target: number;
  batch_kg: number;
  total_parts: number;
  a: PearsonShare;
  b: PearsonShare;
  notice: string;
}

export interface EvaluateRequest {
  ingredients: { ingredient_id: number; quantity_kg: string }[];
  batch_kg: string;
  /** Limits come from this specification; entries in `targets` override it per nutrient. */
  specification_id?: number;
  targets: Record<string, { minimum?: string; maximum?: string }>;
}

export type EvaluationStatus = "meets" | "fails" | "incomplete_data" | "batch_mismatch" | "not_assessed";

export interface NutrientCheck {
  nutrient_code: string;
  nutrient_name: string;
  unit: string;
  status: "meets" | "below_min" | "above_max" | "missing_data";
  value: number | null;
  minimum: number | null;
  maximum: number | null;
  gap: number | null;
}

/** Money arrives as decimal strings; null means it could not be calculated. */
export interface EvaluateResult {
  currency: string;
  total_kg: number;
  ingredients: {
    ingredient_id: number;
    name: string;
    quantity_kg: number;
    inclusion_pct: number;
    cost: string | null;
    price: { supplier: { id: number; name: string } | null; note: string | null };
  }[];
  nutrients: {
    code: string;
    name: string;
    unit: string;
    value: number | null;
    display_value: number | null;
    missing_ingredients: string[];
    weakest_verification: VerificationStatus | null;
  }[];
  cost: {
    total: string | null;
    per_kg: string | null;
    per_50kg: string | null;
    per_100kg: string | null;
    missing_price_ingredients: string[];
  };
  data_quality: { fully_verified: boolean; nutrients_incomplete: number };
  warnings: string[];
  notice: string;
  specification: SpecificationRef | null;
  evaluation: {
    status: EvaluationStatus;
    batch: { batch_kg: number; total_kg: number; difference_kg: number; balanced: boolean };
    checks: NutrientCheck[];
  };
}

export interface FormulationSave extends EvaluateRequest {
  name: string;
}

export interface FormulationSummary {
  id: number;
  name: string;
  specification_id: number | null;
  specification_name: string | null;
  feeding_stage: string | null;
  batch_size_kg: number;
  adequacy_status: Exclude<EvaluationStatus, "batch_mismatch">;
  currency: string;
  total_cost: string | null;
  cost_per_kg: string | null;
  updated_at: string;
}

export interface FormulationDetail extends FormulationSummary {
  ingredients: { ingredient_id: number; name: string; quantity_kg: number }[];
  nutrients: { nutrient_code: string; minimum: number | null; maximum: number | null }[];
}

export type SpecStatus = "draft" | "approved" | "archived";

export interface FeedingStage {
  id: number;
  code: string;
  name: string;
  sort_order: number;
}

export interface Requirement {
  nutrient_code: string;
  nutrient_name: string;
  unit: string;
  basis: string;
  minimum: number | null;
  target: number | null;
  maximum: number | null;
  notes: string | null;
}

export interface SpecificationSummary {
  id: number;
  name: string;
  version: string;
  feeding_stage: { id: number; code: string; name: string };
  breed_or_strain: string | null;
  source: {
    id: number;
    title: string;
    source_type: SourceType;
    publisher: string | null;
    publication_year: number | null;
    edition: string | null;
  };
  publication_year: number | null;
  status: SpecStatus;
  is_user_edited: boolean;
  requirement_count: number;
  digestible_basis: string | null;
  created_at: string;
  updated_at: string;
}

export interface SpecificationDetail extends SpecificationSummary {
  notes: string | null;
  requirements: Requirement[];
}

export interface SpecificationRef {
  id: number;
  name: string;
  version: string;
  status: SpecStatus;
  feeding_stage: { id: number; code: string; name: string };
  breed_or_strain: string | null;
  source_title: string;
  source_type: SourceType;
  publication_year: number | null;
  digestible_basis: string | null;
}

export interface SpecificationInput {
  name: string;
  version: string;
  feeding_stage_code: string;
  breed_or_strain: string | null;
  data_source_id: number;
  publication_year: number | null;
  notes: string | null;
}

export interface RequirementInput {
  minimum?: string;
  target?: string;
  maximum?: string;
  notes?: string;
}

// ---- Optimiser (Phase 7). The server sends exact amounts as strings. ----

export type OptimisationStatus =
  | "optimal"
  | "infeasible"
  | "unbounded"
  | "missing_data"
  | "solver_error"
  | "rounding_failed";

export interface OptimiseIngredientInput {
  ingredient_id: number;
  min_inclusion_pct?: number;
  max_inclusion_pct?: number;
  available_kg?: string;
}

export interface OptimiseRequest {
  ingredients: OptimiseIngredientInput[];
  batch_kg: string;
  specification_id?: number;
  targets: Record<string, { minimum?: string; maximum?: string }>;
}

export interface RunSummary {
  id: number;
  status: OptimisationStatus;
  batch_size_kg: number;
  currency: string;
  formulation_id: number | null;
  created_at: string;
}

export interface OptimisedIngredient {
  key: string;
  name: string;
  quantity_kg: string;
  inclusion_pct: string;
  cost: string;
}

export interface NutrientMargin {
  code: string;
  value: string;
  minimum: string | null;
  maximum: string | null;
  margin_to_minimum: string | null;
  margin_to_maximum: string | null;
  minimum_binding: boolean;
  maximum_binding: boolean;
}

export interface IngredientLimit {
  key: string;
  name: string;
  limit: "minimum_inclusion" | "maximum_inclusion" | "available_quantity";
  quantity_kg: string;
}

export type LimitKind =
  | "nutrient_minimum"
  | "nutrient_maximum"
  | "minimum_inclusion"
  | "maximum_inclusion"
  | "available_quantity";

export interface Diagnosis {
  total_minimum_kg: string;
  total_maximum_kg: string;
  batch_problem: "minimums_exceed_batch" | "cannot_fill_batch" | null;
  nutrient_reach: {
    code: string;
    minimum: string | null;
    maximum: string | null;
    attainable_minimum: string;
    attainable_maximum: string;
    minimum_unreachable: boolean;
    maximum_unreachable: boolean;
  }[];
  conflict: {
    limit: {
      kind: LimitKind;
      value: string;
      nutrient_code: string | null;
      ingredient_key: string | null;
      ingredient_name: string | null;
    };
    relaxed_to: string | null;
  }[];
  explanation: string[];
}

export interface OptimisationResult {
  status: OptimisationStatus;
  message: string;
  batch_kg: string;
  ingredients: OptimisedIngredient[];
  total_cost: string | null;
  cost_per_kg: string | null;
  cost_per_50kg: string | null;
  cost_per_100kg: string | null;
  tightened_for_rounding: boolean;
  nutrients: Record<string, string>;
  nutrient_margins: NutrientMargin[];
  ingredient_limits: IngredientLimit[];
  missing: { ingredient_key: string; ingredient_name: string; item: string }[];
  diagnosis: Diagnosis | null;
}

export interface RunDetail extends RunSummary {
  solver: string;
  price_date: string;
  specification: SpecificationRef | null;
  nutrients: { code: string; name: string; unit: string }[];
  result: OptimisationResult;
  warnings: string[];
  notice: string;
}

// ---- Sensitivity analysis (Phase 8E/8F). Differences are scenario minus base. ----

export type ShiftStatus = "entered" | "left" | "changed" | "unchanged";

export interface IngredientShift {
  key: string;
  name: string;
  base_kg: string;
  scenario_kg: string;
  change_kg: string;
  base_pct: string;
  scenario_pct: string;
  change_pct_points: string;
  status: ShiftStatus;
}

export interface MixComparison {
  cost_per_kg_change: string;
  cost_per_kg_change_pct: string | null;
  total_cost_change: string;
  cost_per_50kg_change: string;
  cost_per_100kg_change: string;
  mix_changed: boolean;
  ingredients: IngredientShift[];
}

export interface ScenarioInput {
  name: string;
  price_changes?: { ingredient_id: number; change_pct: number }[];
  unavailable_ingredient_ids?: number[];
  added_ingredients?: OptimiseIngredientInput[];
  include_transport?: boolean;
  transport_change_pct?: number;
  target_changes?: Record<string, { minimum?: string; maximum?: string }>;
}

export interface SensitivityRequest {
  run_id: number;
  scenarios: ScenarioInput[];
}

export interface ScenarioOutcome {
  name: string;
  changes: string[];
  warnings: string[];
  result: OptimisationResult;
  comparison: MixComparison | null;
  not_compared_reason: string | null;
}

export interface SensitivityResponse {
  run_id: number | null;
  price_date: string;
  currency: string;
  include_transport: boolean;
  specification: SpecificationRef | null;
  nutrients: { code: string; name: string; unit: string }[];
  base: ScenarioOutcome;
  scenarios: ScenarioOutcome[];
  warnings: string[];
  notes: string[];
  notice: string;
}

// ---------------------------------------------------------------- login, users and audit (10B2e)

export type Role = "viewer" | "nutritionist" | "admin";

/** The signed-in person (`/auth/me`, `/auth/login`). */
export interface AuthUser {
  id: number;
  username: string;
  display_name: string;
  role: Role;
  must_change_password: boolean;
}

/** One account as an administrator sees it. */
export interface UserRecord {
  id: number;
  username: string;
  display_name: string;
  role: Role;
  is_active: boolean;
  must_change_password: boolean;
  is_locked: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  password_changed_at: string | null;
  created_at: string;
  updated_at: string;
}

/** One request for an account. The server never sends the password the person chose. */
export interface AccountRequest {
  id: number;
  username: string;
  display_name: string;
  status: "pending" | "approved" | "rejected";
  requested_at: string;
  decided_at: string | null;
  decided_by_id: number | null;
  decided_role: Role | null;
}

export interface RegistrationReceived {
  status: string;
  message: string;
}

export interface UserCreate {
  username: string;
  display_name: string;
  role: Role;
  password: string;
}

export interface UserUpdate {
  display_name?: string;
  role?: Role;
  is_active?: boolean;
}

/** One sign-in of a person. The server never sends the token. */
export interface UserSession {
  id: number;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  revoked_at: string | null;
  user_agent: string | null;
  ip_address: string | null;
  is_active: boolean;
}

export interface AuditEvent {
  id: number;
  created_at: string;
  user_id: number | null;
  username: string | null;
  event: string;
  method: string | null;
  path: string | null;
  status_code: number | null;
  request_id: string | null;
  ip_address: string | null;
  detail: Record<string, unknown> | null;
}

export interface AssistantHealth {
  status: string;
  model: string | null;
}

export interface AssistantTurn {
  role: "user" | "assistant";
  content: string;
}

export interface AssistantAnswer {
  status: "answered" | "no_answer";
  answer: string;
  sources: { document: string; heading: string }[];
  unverified_numbers: string[];
}
