import { useState } from "react";
import { formulationApi } from "../../api/endpoints";
import { DownloadButtons } from "../../components/DownloadButtons";
import { SelectField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import { formatMoney } from "../../utils/format";

const num = (n: number, digits = 3) => new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(n);
const STATUS_TEXT: Record<string, string> = {
  meets: "meets its constraints",
  fails: "does not meet its constraints",
  incomplete_data: "missing data",
  not_assessed: "not assessed",
};
const STATUS_TONE: Record<string, "ok" | "bad" | "warn" | "muted"> = {
  meets: "ok",
  fails: "bad",
  incomplete_data: "warn",
  not_assessed: "muted",
};

/** Download the report and spreadsheet exports of a saved formulation. Nothing is recalculated here. */
export function ReportsPage() {
  const saved = useApi(formulationApi.list);
  const [chosen, setChosen] = useState("");
  const items = saved.data?.items ?? [];
  const current = items.find((f) => String(f.id) === chosen) ?? null;

  return (
    <div className="stack">
      <h1>Reports</h1>
      <p className="muted">
        Choose a saved formulation to download its report as a PDF, or its figures as a CSV file or an Excel workbook.
        Reports are built from the saved version, so save a formulation first if you changed it. Optimiser runs,
        comparisons and sensitivity analyses are downloaded from their own pages.
      </p>
      <section className="card" aria-labelledby="report-pick-heading">
        <h2 id="report-pick-heading">Saved formulation</h2>
        <FormError error={saved.error} />
        {saved.loading && <p className="muted">Loading saved formulations…</p>}
        {saved.data && items.length === 0 && (
          <p className="muted">
            No formulations are saved yet. Save one from the Formulation or Optimiser page and it will appear here.
          </p>
        )}
        {items.length > 0 && (
          <SelectField
            label="Formulation"
            value={chosen}
            onChange={setChosen}
            placeholder="Choose a formulation"
            options={items.map((f) => ({ value: String(f.id), label: f.name }))}
          />
        )}
        {current && (
          <div>
            <p>
              <strong>{current.name}</strong>{" "}
              <StatusPill tone={STATUS_TONE[current.adequacy_status] ?? "muted"}>
                {STATUS_TEXT[current.adequacy_status] ?? current.adequacy_status.replace("_", " ")}
              </StatusPill>
            </p>
            <p className="muted">
              {num(current.batch_size_kg)} kg batch
              {current.cost_per_kg ? ` · ${formatMoney(current.cost_per_kg, current.currency)} per kg` : ""}
              {` · ${current.specification_name ?? "no specification"}`}
              {current.feeding_stage ? ` · ${current.feeding_stage}` : ""}
            </p>
          </div>
        )}
      </section>
      {current && (
        <section className="card" aria-labelledby="report-download-heading">
          <h2 id="report-download-heading">Download</h2>
          <DownloadButtons
            key={current.id}
            title={`Download the report for ${current.name}`}
            options={[
              { label: "PDF", get: () => formulationApi.reportPdf(current.id) },
              { label: "CSV", get: () => formulationApi.exportFile(current.id, "csv") },
              { label: "Excel", get: () => formulationApi.exportFile(current.id, "xlsx") },
            ]}
          />
          <p className="muted">
            A mathematically feasible formulation is not automatically safe. Professional review is required before
            commercial feeding.
          </p>
        </section>
      )}
    </div>
  );
}
