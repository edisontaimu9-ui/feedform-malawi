import { useState } from "react";
import { ApiError } from "../../api/client";
import { SelectField, TextAreaField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import type { DataSource, DataSourceInput, SourceType } from "../../types/api";
import { SOURCE_TYPE_LABELS } from "../../utils/format";

const TYPE_OPTIONS = (Object.keys(SOURCE_TYPE_LABELS) as SourceType[]).map((t) => ({
  value: t,
  label: SOURCE_TYPE_LABELS[t],
}));

const clean = (s: string): string | null => (s.trim() === "" ? null : s.trim());

export function SourceForm(props: {
  initial?: DataSource;
  typeLocked?: boolean;
  submitLabel: string;
  onSubmit: (data: DataSourceInput) => Promise<void>;
  onCancel?: () => void;
}) {
  const i = props.initial;
  const [type, setType] = useState<SourceType>(i?.source_type ?? "published_reference");
  const [title, setTitle] = useState(i?.title ?? "");
  const [publisher, setPublisher] = useState(i?.publisher ?? "");
  const [year, setYear] = useState(i?.publication_year ? String(i.publication_year) : "");
  const [edition, setEdition] = useState(i?.edition ?? "");
  const [url, setUrl] = useState(i?.url ?? "");
  const [lab, setLab] = useState(i?.lab_name ?? "");
  const [sample, setSample] = useState(i?.sample_reference ?? "");
  const [notes, setNotes] = useState(i?.notes ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await props.onSubmit({
        source_type: type,
        title: title.trim(),
        publisher: clean(publisher),
        publication_year: year.trim() === "" ? null : Number(year),
        edition: clean(edition),
        url: clean(url),
        lab_name: clean(lab),
        sample_reference: clean(sample),
        notes: clean(notes),
      });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="form" aria-label="Data source">
      <SelectField
        label="Source type"
        required
        value={type}
        options={TYPE_OPTIONS}
        onChange={(v) => setType(v as SourceType)}
        hint={props.typeLocked ? "Locked: nutrient values already use this source." : undefined}
      />
      <TextField label="Title" required value={title} onChange={setTitle} maxLength={300} />
      <TextField label="Publisher / organisation" value={publisher} onChange={setPublisher} />
      <TextField
        label="Publication year"
        required={type === "published_reference"}
        value={year}
        onChange={setYear}
        inputMode="numeric"
        maxLength={4}
      />
      <TextField label="Edition" value={edition} onChange={setEdition} />
      <TextField label="URL" value={url} onChange={setUrl} type="url" />
      {type === "laboratory" && (
        <>
          <TextField label="Laboratory name" required value={lab} onChange={setLab} />
          <TextField label="Sample reference" value={sample} onChange={setSample} />
        </>
      )}
      <TextAreaField label="Notes" value={notes} onChange={setNotes} />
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
