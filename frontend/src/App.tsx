import { Route, Routes } from "react-router-dom";
import { RequireRole } from "./components/Can";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { NAV_ITEMS } from "./navigation";
import { AccountPage } from "./features/auth/ChangePasswordPage";
import { AssistantPage } from "./features/assistant/AssistantPage";
import { AuditPage } from "./features/audit/AuditPage";
import { UserPage } from "./features/users/UserPage";
import { UsersPage } from "./features/users/UsersPage";
import { DataSourcesPage } from "./features/sources/DataSourcesPage";
import { ImportPage } from "./features/importing/ImportPage";
import { ComparePage } from "./features/compare/ComparePage";
import { FormulationPage } from "./features/formulation/FormulationPage";
import { IngredientPage } from "./features/ingredients/IngredientPage";
import { IngredientsPage } from "./features/ingredients/IngredientsPage";
import { NewIngredientPage } from "./features/ingredients/NewIngredientPage";
import { OptimiserPage } from "./features/optimiser/OptimiserPage";
import { PearsonPage } from "./features/pearson/PearsonPage";
import { ReportsPage } from "./features/reports/ReportsPage";
import { SensitivityPage } from "./features/sensitivity/SensitivityPage";
import { SpecificationsPage } from "./features/specifications/SpecificationsPage";
import { SuppliersPage } from "./features/suppliers/SuppliersPage";
import { Dashboard } from "./pages/Dashboard";
import { NotFound } from "./pages/NotFound";
import { PlannedPage } from "./pages/PlannedPage";

export function App() {
  return (
    <ErrorBoundary>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="ingredients" element={<IngredientsPage />} />
          <Route
            path="ingredients/new"
            element={
              <RequireRole role="nutritionist">
                <NewIngredientPage />
              </RequireRole>
            }
          />
          <Route
            path="ingredients/import"
            element={
              <RequireRole role="nutritionist">
                <ImportPage />
              </RequireRole>
            }
          />
          <Route path="ingredients/:id" element={<IngredientPage />} />
          <Route path="pearson-square" element={<PearsonPage />} />
          <Route path="formulation" element={<FormulationPage />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="optimiser" element={<OptimiserPage />} />
          <Route path="sensitivity" element={<SensitivityPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="specifications" element={<SpecificationsPage />} />
          <Route path="suppliers" element={<SuppliersPage />} />
          <Route path="data-sources" element={<DataSourcesPage />} />
          <Route path="assistant" element={<AssistantPage />} />
          <Route path="account" element={<AccountPage />} />
          <Route
            path="users"
            element={
              <RequireRole role="admin">
                <UsersPage />
              </RequireRole>
            }
          />
          <Route
            path="users/:id"
            element={
              <RequireRole role="admin">
                <UserPage />
              </RequireRole>
            }
          />
          <Route
            path="audit"
            element={
              <RequireRole role="admin">
                <AuditPage />
              </RequireRole>
            }
          />
          {NAV_ITEMS.filter((n) => n.phase !== null).map((n) => (
            <Route key={n.path} path={n.path} element={<PlannedPage />} />
          ))}
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </ErrorBoundary>
  );
}
