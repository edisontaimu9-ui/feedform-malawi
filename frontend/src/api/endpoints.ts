import type {
  AccountRequest,
  AssistantAnswer,
  AssistantHealth,
  AssistantTurn,
  AuditEvent,
  AuthUser,
  Category,
  Currency,
  DataSource,
  DataSourceInput,
  IngredientDetail,
  IngredientInput,
  IngredientSummary,
  ImportResult,
  EvaluateRequest,
  EvaluateResult,
  FormulationComparison,
  FormulationDetail,
  FeedingStage,
  FormulationSave,
  FormulationSummary,
  Nutrient,
  OptimiseRequest,
  PearsonRequest,
  PearsonResult,
  RegistrationReceived,
  Role,
  NutrientValue,
  Page,
  Price,
  PriceComparison,
  Requirement,
  RequirementInput,
  RunDetail,
  RunSummary,
  SensitivityRequest,
  SensitivityResponse,
  SpecificationDetail,
  SpecificationInput,
  SpecificationSummary,
  Supplier,
  SupplierInput,
  UserCreate,
  UserRecord,
  UserSession,
  UserUpdate,
} from "../types/api";
import { api, qs, request, requestFile, requestText } from "./client";

export type ExportFormat = "csv" | "xlsx";

export const assistantApi = {
  health: () => api.get<AssistantHealth>("/assistant/health"),
  ask: (question: string, history: AssistantTurn[]) =>
    api.post<AssistantAnswer>("/assistant/chat", { question, history }),
};

export const referenceApi = {
  nutrients: () => api.get<Nutrient[]>("/nutrients"),
  categories: () => api.get<Category[]>("/ingredient-categories"),
  currencies: () => api.get<Currency[]>("/currencies"),
  feedingStages: () => api.get<FeedingStage[]>("/feeding-stages"),
};

export interface IngredientQuery {
  q?: string;
  category_id?: string;
  availability_status?: string;
  status?: string;
  incomplete?: string;
  sort?: string;
  page?: number;
  page_size?: number;
}

export const ingredientApi = {
  list: (query: IngredientQuery) => api.get<Page<IngredientSummary>>(`/ingredients${qs({ ...query })}`),
  get: (id: number) => api.get<IngredientDetail>(`/ingredients/${id}`),
  create: (data: IngredientInput) => api.post<IngredientDetail>("/ingredients", data),
  update: (id: number, data: Partial<IngredientInput>) =>
    api.patch<IngredientDetail>(`/ingredients/${id}`, data),
  deactivate: (id: number) => api.post<IngredientDetail>(`/ingredients/${id}/deactivate`),
  reactivate: (id: number) => api.post<IngredientDetail>(`/ingredients/${id}/reactivate`),
  remove: (id: number) => api.delete(`/ingredients/${id}?confirm=true`),
  addValue: (id: number, data: Record<string, unknown>) =>
    api.post<NutrientValue>(`/ingredients/${id}/nutrient-values`, data),
  updateValue: (id: number, valueId: number, data: Record<string, unknown>) =>
    api.patch<NutrientValue>(`/ingredients/${id}/nutrient-values/${valueId}`, data),
  selectValue: (id: number, valueId: number) =>
    api.post<NutrientValue>(`/ingredients/${id}/nutrient-values/${valueId}/select`),
  deleteValue: (id: number, valueId: number) =>
    api.delete(`/ingredients/${id}/nutrient-values/${valueId}`),
  prices: (id: number, history: boolean) =>
    api.get<Price[]>(`/ingredients/${id}/prices${qs({ history })}`),
  compare: (id: number, query: { include_transport?: boolean; quantity_kg?: string }) =>
    api.get<PriceComparison>(`/ingredients/${id}/price-comparison${qs(query)}`),
  addPrice: (id: number, data: Record<string, unknown>) =>
    api.post<Price>(`/ingredients/${id}/prices`, data),
  importCsv: (csv: string, validateOnly: boolean) =>
    api.postCsv<ImportResult>(`/ingredients/import${qs({ validate_only: validateOnly })}`, csv),
  exportCsv: (includeInactive: boolean) =>
    requestText(`/ingredients/export${qs({ include_inactive: includeInactive })}`),
  template: () => requestText("/ingredients/import-template"),
};

export const priceApi = {
  update: (id: number, data: Record<string, unknown>) => api.patch<Price>(`/prices/${id}`, data),
  remove: (id: number) => api.delete(`/prices/${id}`),
};

export const supplierApi = {
  list: (query: { q?: string; status?: string; page?: number; page_size?: number }) =>
    api.get<Page<Supplier>>(`/suppliers${qs(query)}`),
  create: (data: SupplierInput) => api.post<Supplier>("/suppliers", data),
  update: (id: number, data: Partial<SupplierInput>) => api.patch<Supplier>(`/suppliers/${id}`, data),
  deactivate: (id: number) => api.post<Supplier>(`/suppliers/${id}/deactivate`),
  reactivate: (id: number) => api.post<Supplier>(`/suppliers/${id}/reactivate`),
  remove: (id: number) => api.delete(`/suppliers/${id}`),
};

export const sourceApi = {
  list: (query: { q?: string; source_type?: string; page?: number; page_size?: number }) =>
    api.get<Page<DataSource>>(`/data-sources${qs(query)}`),
  create: (data: DataSourceInput) => api.post<DataSource>("/data-sources", data),
  update: (id: number, data: Partial<DataSourceInput>) =>
    api.patch<DataSource>(`/data-sources/${id}`, data),
  remove: (id: number) => api.delete(`/data-sources/${id}`),
};

export const formulationApi = {
  list: () => api.get<Page<FormulationSummary>>("/formulations?page_size=200"),
  get: (id: number) => api.get<FormulationDetail>(`/formulations/${id}`),
  create: (data: FormulationSave) => api.post<FormulationDetail>("/formulations", data),
  replace: (id: number, data: FormulationSave) =>
    request<FormulationDetail>(`/formulations/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  remove: (id: number) => api.delete(`/formulations/${id}`),
  reportPdf: (id: number) => requestFile(`/formulations/${id}/report.pdf`, `feedform-report-${id}.pdf`),
  exportFile: (id: number, format: ExportFormat) =>
    requestFile(`/formulations/${id}/export${qs({ format })}`, `feedform-formulation-${id}.${format}`),
};

export const comparisonApi = {
  compare: (formulationIds: number[]) =>
    api.post<FormulationComparison>("/comparisons", { formulation_ids: formulationIds }),
  exportFile: (formulationIds: number[], format: ExportFormat) =>
    requestFile(`/comparisons/export${qs({ format })}`, `feedform-comparison.${format}`, {
      method: "POST",
      body: JSON.stringify({ formulation_ids: formulationIds }),
    }),
};

export const calculationApi = {
  evaluate: (data: EvaluateRequest) => api.post<EvaluateResult>("/calculations/evaluate", data),
  pearson: (data: PearsonRequest) => api.post<PearsonResult>("/calculations/pearson-square", data),
};

export const specificationApi = {
  list: (query: { q?: string; feeding_stage?: string; status?: string; page?: number; page_size?: number }) =>
    api.get<Page<SpecificationSummary>>(`/specifications${qs(query)}`),
  get: (id: number) => api.get<SpecificationDetail>(`/specifications/${id}`),
  create: (data: SpecificationInput) => api.post<SpecificationDetail>("/specifications", data),
  update: (id: number, data: Partial<SpecificationInput> & { status?: string }) =>
    api.patch<SpecificationDetail>(`/specifications/${id}`, data),
  remove: (id: number) => api.delete(`/specifications/${id}`),
  copy: (id: number, data: { name: string; version: string }) =>
    api.post<SpecificationDetail>(`/specifications/${id}/copy`, data),
  putRequirement: (id: number, code: string, data: RequirementInput) =>
    request<Requirement>(`/specifications/${id}/requirements/${code}`, { method: "PUT", body: JSON.stringify(data) }),
  removeRequirement: (id: number, code: string) => api.delete(`/specifications/${id}/requirements/${code}`),
};

export const optimisationApi = {
  list: (pageSize = 10) => api.get<Page<RunSummary>>(`/optimisations${qs({ page_size: pageSize })}`),
  get: (id: number) => api.get<RunDetail>(`/optimisations/${id}`),
  run: (data: OptimiseRequest) => api.post<RunDetail>("/optimisations", data),
  save: (id: number, data: { name: string; description?: string }) =>
    api.post<FormulationDetail>(`/optimisations/${id}/save`, data),
  exportFile: (id: number, format: ExportFormat) =>
    requestFile(`/optimisations/${id}/export${qs({ format })}`, `feedform-run-${id}.${format}`),
};

export const sensitivityApi = {
  analyse: (data: SensitivityRequest) => api.post<SensitivityResponse>("/sensitivity-analyses", data),
  exportFile: (data: SensitivityRequest, format: ExportFormat) =>
    requestFile(`/sensitivity-analyses/export${qs({ format })}`, `feedform-sensitivity.${format}`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

export const authApi = {
  login: (username: string, password: string) => api.post<AuthUser>("/auth/login", { username, password }),
  logout: () => api.post<void>("/auth/logout"),
  me: () => api.get<AuthUser>("/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    api.post<void>("/auth/change-password", { current_password, new_password }),
  /** Ask for an account. Nothing is created until an administrator approves. */
  register: (username: string, display_name: string, password: string) =>
    api.post<RegistrationReceived>("/auth/register", { username, display_name, password }),
};

export const accountRequestApi = {
  list: (status = "pending") => api.get<Page<AccountRequest>>(`/account-requests${qs({ status, page_size: 100 })}`),
  approve: (id: number, role: Role) => api.post<AccountRequest>(`/account-requests/${id}/approve`, { role }),
  reject: (id: number) => api.post<AccountRequest>(`/account-requests/${id}/reject`),
};

export interface UserQuery {
  q?: string;
  role?: string;
  status?: string;
  page?: number;
  page_size?: number;
}

export const userApi = {
  list: (query: UserQuery) => api.get<Page<UserRecord>>(`/users${qs({ ...query })}`),
  get: (id: number) => api.get<UserRecord>(`/users/${id}`),
  create: (data: UserCreate) => api.post<UserRecord>("/users", data),
  update: (id: number, data: UserUpdate) => api.patch<UserRecord>(`/users/${id}`, data),
  resetPassword: (id: number, password: string) =>
    api.post<UserRecord>(`/users/${id}/reset-password`, { password }),
  unlock: (id: number) => api.post<UserRecord>(`/users/${id}/unlock`),
  sessions: (id: number) => api.get<UserSession[]>(`/users/${id}/sessions`),
  endSessions: (id: number) => api.delete(`/users/${id}/sessions`),
};

export interface AuditQuery {
  user_id?: string;
  event?: string;
  date_from?: string;
  date_to?: string;
  page?: number;
  page_size?: number;
}

export const auditApi = {
  list: (query: AuditQuery) => api.get<Page<AuditEvent>>(`/audit-events${qs({ ...query })}`),
};
