import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { ingredientApi } from "../../api/endpoints";
import { CheckField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import type { ImportResult } from "../../types/api";

function download(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function ImportPage() {
  const [csv, setCsv] = useState<string | null>(null);
  const [fileName, setFileName] = useState("");
  const [checked, setChecked] = useState<ImportResult | null>(null);
  const [done, setDone] = useState<ImportResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [includeInactive, setIncludeInactive] = useState(false);

  async function guarded(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
    } finally {
      setBusy(false);
    }
  }

  const result = done ?? checked;
  const canImport = checked !== null && checked.errors.length === 0 && done === null;

  return (
    <>
      <p>
        <Link to="/ingredients">← Ingredients</Link>
      </p>
      <h1>Import / export</h1>

      <section className="card">
        <h2>Import ingredients from CSV</h2>
        <p className="muted">
          One row per ingredient and data source. Leave a nutrient cell blank when the value is unknown; blank is never
          read as zero. Existing ingredients are not changed; only extra sourced values are added. If any row has a
          problem, nothing is imported.
        </p>
        <button className="btn" type="button" onClick={() => guarded(async () => download("feedform-import-template.csv", await ingredientApi.template()))}>
          Download blank template
        </button>
        <label className="field">
          <span className="field-label">CSV file (UTF-8, up to 1 MB)</span>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              setChecked(null);
              setDone(null);
              setError(null);
              if (!file) return setCsv(null);
              setFileName(file.name);
              setCsv(await file.text());
            }}
          />
        </label>
        <div className="row">
          <button
            className="btn"
            type="button"
            disabled={!csv || busy}
            onClick={() =>
              guarded(async () => {
                setDone(null);
                setChecked(await ingredientApi.importCsv(csv!, true));
              })
            }
          >
            Check file
          </button>
          <button
            className="btn btn-primary"
            type="button"
            disabled={!canImport || busy}
            onClick={() =>
              guarded(async () => {
                setDone(await ingredientApi.importCsv(csv!, false));
              })
            }
          >
            Import
          </button>
        </div>
        <FormError error={error} />
      </section>

      {result && (
        <section className="card" aria-label="Import result">
          <h2>
            {done?.committed ? "Imported" : result.errors.length ? "Problems found" : "File looks valid"}{" "}
            {fileName && <span className="muted">({fileName})</span>}
          </h2>
          <p>
            {result.errors.length === 0 ? (
              <StatusPill tone="ok">{done?.committed ? "Saved" : "Ready to import"}</StatusPill>
            ) : (
              <StatusPill tone="bad">{`${result.errors.length} error(s) — nothing was imported`}</StatusPill>
            )}
          </p>
          <ul>
            <li>Rows read: {result.rows_total}</li>
            <li>Ingredients {done?.committed ? "created" : "to create"}: {result.ingredients_created}</li>
            <li>Existing ingredients matched: {result.ingredients_matched}</li>
            <li>Data sources {done?.committed ? "created" : "to create"}: {result.data_sources_created}</li>
            <li>
              Values {done?.committed ? "added" : "to add"}: {result.values_added} ({result.values_selected} used in
              calculations, {result.values_not_selected} kept as alternatives)
            </li>
          </ul>
          {result.errors.length > 0 && (
            <div role="alert" className="alert">
              <strong>Errors</strong>
              <ul>
                {result.errors.map((e, i) => (
                  <li key={i}>
                    Row {e.row}
                    {e.column ? `, ${e.column}` : ""}: {e.issue}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {result.warnings.length > 0 && (
            <div className="notice">
              <strong>Notes</strong>
              <ul>
                {result.warnings.map((w, i) => (
                  <li key={i}>
                    Row {w.row}: {w.issue}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {done?.committed && (
            <p>
              <Link to="/ingredients">View ingredients</Link>
            </p>
          )}
        </section>
      )}

      <section className="card">
        <h2>Export</h2>
        <p className="muted">
          Downloads ingredients with their sourced values. Which value is used in calculations is not part of the file.
        </p>
        <CheckField label="Include inactive ingredients" checked={includeInactive} onChange={setIncludeInactive} />
        <button
          className="btn"
          type="button"
          disabled={busy}
          onClick={() => guarded(async () => download("feedform-ingredients.csv", await ingredientApi.exportCsv(includeInactive)))}
        >
          Download CSV
        </button>
      </section>
    </>
  );
}
