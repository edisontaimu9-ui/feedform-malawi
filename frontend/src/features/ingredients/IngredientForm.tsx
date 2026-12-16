import { useState } from "react";
import { ApiError } from "../../api/client";
import { SelectField, TextAreaField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import type { Availability, Category, IngredientDetail, IngredientInput } from "../../types/api";

const clean = (s: string): string | null => (s.trim() === "" ? null : s.trim());
const pct = (s: string): number | null => (s.trim() === "" ? null : Number(s));

export function IngredientForm(props: {
  initial?: IngredientDetail;
  categories: Category[];
  submitLabel: string;
  onSubmit: (data: IngredientInput) => Promise<void>;
  onCancel?: () => void;
}) {
  const i = props.initial;
  const [name, setName] = useState(i?.name ?? "");
  const [categoryId, setCategoryId] = useState(i ? String(i.category.id) : "");
  const [availability, setAvailability] = useState<Availability>(i?.availability_status ?? "available");
  const [minPct, setMinPct] = useState(i?.default_min_inclusion_pct?.toString() ?? "");
  const [maxPct, setMaxPct] = useState(i?.default_max_inclusion_pct?.toString() ?? "");
  const [rationale, setRationale] = useState(i?.max_inclusion_rationale ?? "");
  const [description, setDescription] = useState(i?.description ?? "");
  const [quality, setQuality] = useState(i?.quality_notes ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLocalError(null);
    const min = pct(minPct);
    const max = pct(maxPct);
    if ((min !== null && Number.isNaN(min)) || (max !== null && Number.isNaN(max))) {
      setLocalError("Inclusion limits must be numbers.");
      return;
    }
    if (min !== null && max !== null && min > max) {
      setLocalError("Minimum inclusion cannot be above the maximum.");
      return;
    }
    setBusy(true);
    try {
      await props.onSubmit({
        name: name.trim(),
        category_id: Number(categoryId),
        availability_status: availability,
        default_min_inclusion_pct: min,
        default_max_inclusion_pct: max,
        max_inclusion_rationale: clean(rationale),
        description: clean(description),
        quality_notes: clean(quality),
      });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="form" aria-label="Ingredient">
      <TextField label="Name" required value={name} onChange={setName} maxLength={150} />
      <SelectField
        label="Category"
        required
        value={categoryId}
        placeholder="Select a category"
        onChange={setCategoryId}
        options={props.categories.map((c) => ({ value: String(c.id), label: c.name }))}
      />
      <SelectField
        label="Availability"
        value={availability}
        onChange={(v) => setAvailability(v as Availability)}
        options={[
          { value: "available", label: "Available" },
          { value: "limited", label: "Limited" },
          { value: "unavailable", label: "Unavailable" },
        ]}
      />
      <TextField
        label="Minimum inclusion (%)"
        value={minPct}
        onChange={setMinPct}
        inputMode="decimal"
        hint="Leave blank if no minimum has been decided."
      />
      <TextField
        label="Maximum inclusion (%)"
        value={maxPct}
        onChange={setMaxPct}
        inputMode="decimal"
        hint="Leave blank if no limit has been recorded. Blank is not the same as unlimited."
      />
      <TextAreaField
        label="Reason for the maximum"
        value={rationale}
        onChange={setRationale}
        hint="e.g. fibre, anti-nutritional factors, mycotoxin risk, palatability. Cite where possible."
      />
      <TextAreaField label="Description" value={description} onChange={setDescription} />
      <TextAreaField label="Quality notes" value={quality} onChange={setQuality} />
      {localError && (
        <div role="alert" className="alert">
          {localError}
        </div>
      )}
      <FormError error={error} />
      <div className="row">
        <button className="btn btn-primary" type="submit" disabled={busy}>
          {props.submitLabel}
        </button>
        {props.onCancel && (
          <button className="btn" type="button" onClick={props.onCancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
