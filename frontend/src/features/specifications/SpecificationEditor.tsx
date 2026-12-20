import { useState } from "react";
import { ApiError } from "../../api/client";
import { referenceApi, sourceApi, specificationApi } from "../../api/endpoints";
import { SelectField, TextAreaField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { Requirement, RequirementInput, SpecStatus, SpecificationDetail } from "../../types/api";
import { basisLabel, unitLabel } from "../../utils/format";
import { useCanChange } from "../../auth/AuthContext";
import { Can } from "../../components/Can";

export const STATUS_TONE: Record<SpecStatus, "ok" | "warn" | "muted"> = {
  approved: "ok",
  draft: "warn",
  archived: "muted",
};

const toError = (err: unknown) => (err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
const shown = (v: number | null) => (v === null ? "–" : String(v));

function DetailsForm(props: { spec: SpecificationDetail; onSaved: () => void; disabled: boolean }) {
  const { spec } = props;
  const stages = useApi(referenceApi.feedingStages);
  const sources = useApi(() => sourceApi.list({ page_size: 200 }));
  const [name, setName] = useState(spec.name);
  const [version, setVersion] = useState(spec.version);
  const [stage, setStage] = useState(spec.feeding_stage.code);
  const [breed, setBreed] = useState(spec.breed_or_strain ?? "");
  const [sourceId, setSourceId] = useState(String(spec.source.id));
  const [year, setYear] = useState(spec.publication_year ? String(spec.publication_year) : "");
  const [notes, setNotes] = useState(spec.notes ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const [done, setDone] = useState(false);

  return (
    <form
      className="form"
      aria-label="Specification details"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        setDone(false);
        try {
          await specificationApi.update(spec.id, {
            name: name.trim(),
            version: version.trim(),
            feeding_stage_code: stage,
            breed_or_strain: breed.trim() || null,
            data_source_id: Number(sourceId),
            publication_year: year.trim() ? Number(year) : null,
            notes: notes.trim() || null,
          });
          setDone(true);
          props.onSaved();
        } catch (err) {
          setError(toError(err));
        }
      }}
    >
      {/* A person who may only look gets the fields greyed out, not a form that cannot be saved. */}
      <fieldset className="bare" disabled={props.disabled}>
      <TextField label="Name" required maxLength={150} value={name} onChange={setName} />
      <TextField label="Version" required maxLength={40} value={version} onChange={setVersion} />
      <SelectField
        label="Feeding stage"
        required
        value={stage}
        onChange={setStage}
        options={(stages.data ?? []).map((s) => ({ value: s.code, label: s.name }))}
      />
      <TextField label="Breed or strain" hint="For example the breed the source document is written for." maxLength={150} value={breed} onChange={setBreed} />
      <SelectField
        label="Source"
        required
        hint="Where these requirements come from. Add sources under Data sources."
        value={sourceId}
        onChange={setSourceId}
        options={[
          ...(sources.data?.items ?? []).map((s) => ({
            value: String(s.id),
            label: `${s.title}${s.publication_year ? ` (${s.publication_year})` : ""}`,
          })),
        ]}
      />
      <TextField label="Publication year" inputMode="numeric" value={year} onChange={setYear} />
      <TextAreaField label="Notes" value={notes} onChange={setNotes} />
      </fieldset>
      <FormError error={error} />
      {done && <p role="status">Details saved.</p>}
      <Can>
        <button className="btn btn-primary" type="submit" disabled={props.disabled}>
          Save details
        </button>
      </Can>
    </form>
  );
}

function RequirementForm(props: {
  spec: SpecificationDetail;
  editing: Requirement | null;
  onDone: () => void;
  onCancel: () => void;
}) {
  const { spec, editing } = props;
  const nutrients = useApi(referenceApi.nutrients);
  const [code, setCode] = useState(editing?.nutrient_code ?? "");
  const [minimum, setMinimum] = useState(editing?.minimum === null || !editing ? "" : String(editing.minimum));
  const [target, setTarget] = useState(editing?.target === null || !editing ? "" : String(editing.target));
  const [maximum, setMaximum] = useState(editing?.maximum === null || !editing ? "" : String(editing.maximum));
  const [notes, setNotes] = useState(editing?.notes ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const used = new Set(spec.requirements.map((r) => r.nutrient_code));
  const chosen = (nutrients.data ?? []).find((n) => n.code === code);

  return (
    <form
      className="form"
      aria-label="Requirement"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        const body: RequirementInput = {};
        if (minimum.trim()) body.minimum = minimum.trim();
        if (target.trim()) body.target = target.trim();
        if (maximum.trim()) body.maximum = maximum.trim();
        if (notes.trim()) body.notes = notes.trim();
        try {
          await specificationApi.putRequirement(spec.id, code, body);
          props.onDone();
        } catch (err) {
          setError(toError(err));
        }
      }}
    >
      <SelectField
        label="Nutrient"
        required
        placeholder="Select a nutrient"
        value={code}
        onChange={setCode}
        options={(nutrients.data ?? [])
          .filter((n) => editing?.nutrient_code === n.code || !used.has(n.code))
          .map((n) => ({
            value: n.code,
            label: `${n.name} (${unitLabel(n.unit)})${basisLabel(n.basis) ? ` · ${basisLabel(n.basis)}` : ""}`,
          }))}
      />
      {chosen && <p className="muted">Entered in {unitLabel(chosen.unit)}.</p>}
      <TextField label="Minimum" inputMode="decimal" value={minimum} onChange={setMinimum} />
      <TextField label="Target" inputMode="decimal" hint="Shown for reference. Only minimum and maximum are checked." value={target} onChange={setTarget} />
      <TextField label="Maximum" inputMode="decimal" value={maximum} onChange={setMaximum} />
      <TextAreaField label="Requirement notes" value={notes} onChange={setNotes} />
      <FormError error={error} />
      <div className="row">
        <button className="btn btn-primary" type="submit" disabled={!code}>
          Save requirement
        </button>
        <button className="btn" type="button" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export function SpecificationEditor(props: { id: number; onClose: () => void; onChanged: () => void }) {
  const detail = useApi(() => specificationApi.get(props.id), [props.id]);
  const [editing, setEditing] = useState<Requirement | "new" | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const canChange = useCanChange();

  const spec = detail.data;
  if (detail.error) return <FormError error={detail.error} />;
  if (!spec) return <p role="status">Loading…</p>;
  const archived = spec.status === "archived";
  // A viewer sees the same read-only screen as an archived specification, without the archive note.
  const readOnly = archived || !canChange;

  const changed = () => {
    detail.reload();
    props.onChanged();
  };
  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      changed();
    } catch (err) {
      setError(toError(err));
    }
  }
  const setStatus = (status: SpecStatus) => run(() => specificationApi.update(spec.id, { status }));

  return (
    <section className="card" aria-label={`Edit ${spec.name}`}>
      <div className="row">
        <h2>
          {spec.name} (version {spec.version})
        </h2>
        <StatusPill tone={STATUS_TONE[spec.status]}>{spec.status}</StatusPill>
        {spec.is_user_edited && <StatusPill tone="warn">Edited by you</StatusPill>}
        <button className="btn" type="button" onClick={props.onClose}>
          Close
        </button>
      </div>
      {spec.source.source_type === "user_estimate" && (
        <p className="muted">The source is a user estimate, not a published reference.</p>
      )}
      <FormError error={error} />
      {canChange && (
      <div className="row">
        {spec.status !== "approved" && (
          <button className="btn btn-primary" type="button" onClick={() => setStatus("approved")}>
            Approve
          </button>
        )}
        {spec.status === "approved" && (
          <button className="btn" type="button" onClick={() => setStatus("draft")}>
            Back to draft
          </button>
        )}
        {spec.status !== "archived" && (
          <button className="btn" type="button" onClick={() => setStatus("archived")}>
            Archive
          </button>
        )}
      </div>
      )}
      {archived && canChange && <p className="muted">An archived specification is read-only. Set it back to draft to edit it.</p>}

      <h3>Details</h3>
      <DetailsForm key={`${spec.id}-${spec.updated_at}`} spec={spec} disabled={readOnly} onSaved={changed} />

      <h3>Requirements</h3>
      <p className="muted">
        A nutrient without a row has no requirement. Digestible and total values are different nutrients, and a
        specification can use only one digestible basis.
        {spec.digestible_basis && ` This one uses ${basisLabel(spec.digestible_basis)}.`}
      </p>
      {spec.requirements.length === 0 ? (
        <p className="muted">No requirements yet.</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Nutrient</th>
              <th>Minimum</th>
              <th>Target</th>
              <th>Maximum</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {spec.requirements.map((r) => (
              <tr key={r.nutrient_code}>
                <td data-label="Nutrient">
                  {r.nutrient_name} ({unitLabel(r.unit)})
                  {basisLabel(r.basis) && <div className="muted">{basisLabel(r.basis)}</div>}
                  {r.notes && <div className="muted">{r.notes}</div>}
                </td>
                <td data-label="Minimum">{shown(r.minimum)}</td>
                <td data-label="Target">{shown(r.target)}</td>
                <td data-label="Maximum">{shown(r.maximum)}</td>
                <td>
                  {!readOnly && (
                    <div className="row">
                      <button className="btn" type="button" aria-label={`Edit ${r.nutrient_name}`} onClick={() => setEditing(r)}>
                        Edit
                      </button>
                      <button
                        className="btn"
                        type="button"
                        aria-label={`Remove ${r.nutrient_name}`}
                        onClick={() => run(() => specificationApi.removeRequirement(spec.id, r.nutrient_code))}
                      >
                        Remove
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editing ? (
        <RequirementForm
          key={editing === "new" ? "new" : editing.nutrient_code}
          spec={spec}
          editing={editing === "new" ? null : editing}
          onCancel={() => setEditing(null)}
          onDone={() => {
            setEditing(null);
            changed();
          }}
        />
      ) : (
        !readOnly && (
          <button className="btn" type="button" onClick={() => setEditing("new")}>
            Add requirement
          </button>
        )
      )}
    </section>
  );
}
