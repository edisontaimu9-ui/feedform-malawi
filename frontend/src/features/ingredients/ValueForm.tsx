import { useState } from "react";
import { ApiError } from "../../api/client";
import { ingredientApi, sourceApi } from "../../api/endpoints";
import { CheckField, SelectField, TextAreaField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import type { Nutrient, NutrientValue, SourceType, VerificationStatus } from "../../types/api";
import { ALLOWED_STATUSES, SOURCE_TYPE_LABELS, STATUS_LABELS, unitLabel } from "../../utils/format";
import { SourceForm } from "../sources/SourceForm";

export function ValueForm(props: {
  ingredientId: number;
  nutrients: Nutrient[];
  nutrientCode?: string;
  editing?: NutrientValue;
  hasSelected: boolean;
  onDone: () => void;
  onCancel: () => void;
}) {
  const { editing } = props;
  const sources = useApi(() => sourceApi.list({ page_size: 200 }));
  const [nutrientCode, setNutrientCode] = useState(editing?.nutrient.code ?? props.nutrientCode ?? "");
  const [value, setValue] = useState(editing ? String(editing.value) : "");
  const [sourceId, setSourceId] = useState(editing ? String(editing.data_source.id) : "");
  const [status, setStatus] = useState<VerificationStatus | "">(editing?.verification_status ?? "");
  const [date, setDate] = useState(editing?.analysis_date ?? "");
  const [notes, setNotes] = useState(editing?.notes ?? "");
  const [use, setUse] = useState(!props.hasSelected);
  const [newSource, setNewSource] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const source = sources.data?.items.find((s) => String(s.id) === sourceId);
  const statusOptions = source ? ALLOWED_STATUSES[source.source_type as SourceType] : [];
  const effectiveStatus = status && statusOptions.includes(status) ? status : (statusOptions[0] ?? "");
  const nutrient = props.nutrients.find((n) => n.code === nutrientCode);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLocalError(null);
    const number = Number(value);
    if (value.trim() === "" || !Number.isFinite(number) || number < 0) {
      setLocalError("Enter a number of 0 or more. If the value is unknown, do not add one — it stays 'missing'.");
      return;
    }
    if (!source) {
      setLocalError("Choose the data source this value comes from.");
      return;
    }
    setBusy(true);
    try {
      if (editing) {
        await ingredientApi.updateValue(props.ingredientId, editing.id, {
          value: number,
          data_source_id: source.id,
          verification_status: effectiveStatus,
          analysis_date: date || null,
          notes: notes.trim() || null,
        });
      } else {
        await ingredientApi.addValue(props.ingredientId, {
          nutrient_code: nutrientCode,
          value: number,
          data_source_id: source.id,
          verification_status: effectiveStatus,
          analysis_date: date || null,
          notes: notes.trim() || null,
          select: use,
        });
      }
      props.onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card inset">
      <h3>{editing ? "Edit nutrient value" : "Add nutrient value"}</h3>
      <form className="form" onSubmit={submit} aria-label="Nutrient value">
        <SelectField
          label="Nutrient"
          required
          value={nutrientCode}
          placeholder="Select a nutrient"
          onChange={setNutrientCode}
          options={props.nutrients.map((n) => ({ value: n.code, label: `${n.name} (${unitLabel(n.unit)})` }))}
        />
        {editing && <p className="muted">The nutrient cannot be changed. Delete this value and add a new one instead.</p>}
        <TextField
          label={`Value${nutrient ? ` (${unitLabel(nutrient.unit)}, as fed)` : ""}`}
          required
          value={value}
          onChange={setValue}
          inputMode="decimal"
        />
        <SelectField
          label="Data source"
          required
          value={sourceId}
          placeholder="Select a source"
          onChange={setSourceId}
          options={(sources.data?.items ?? []).map((s) => ({
            value: String(s.id),
            label: `${s.title} — ${SOURCE_TYPE_LABELS[s.source_type]}`,
          }))}
        />
        {!newSource && (
          <button type="button" className="btn" onClick={() => setNewSource(true)}>
            Add a new data source
          </button>
        )}
        {newSource && (
          <div className="card inset">
            <h4>New data source</h4>
            <SourceForm
              submitLabel="Save source"
              onCancel={() => setNewSource(false)}
              onSubmit={async (data) => {
                const created = await sourceApi.create(data);
                await sources.reload();
                setSourceId(String(created.id));
                setNewSource(false);
              }}
            />
          </div>
        )}
        {source && (
          <SelectField
            label="Verification status"
            value={effectiveStatus}
            onChange={(v) => setStatus(v as VerificationStatus)}
            options={statusOptions.map((s) => ({ value: s, label: STATUS_LABELS[s] }))}
            hint={
              source.source_type === "user_estimate"
                ? "Your own estimates can only be marked as estimated."
                : source.source_type === "supplier_provided"
                  ? "Supplier figures stay unverified until confirmed by a laboratory."
                  : undefined
            }
          />
        )}
        {(source?.source_type === "laboratory" || date) && (
          <TextField
            label="Analysis date"
            required={source?.source_type === "laboratory"}
            type="date"
            value={date}
            onChange={setDate}
          />
        )}
        <TextAreaField label="Notes" value={notes} onChange={setNotes} />
        {!editing && (
          <CheckField
            label="Use this value in calculations"
            checked={use}
            onChange={setUse}
            hint={props.hasSelected ? "Another value is currently used; ticking this replaces it." : ""}
          />
        )}
        {localError && (
          <div role="alert" className="alert">
            {localError}
          </div>
        )}
        <FormError error={error} />
        <div className="row">
          <button className="btn btn-primary" type="submit" disabled={busy}>
            Save value
          </button>
          <button className="btn" type="button" onClick={props.onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
