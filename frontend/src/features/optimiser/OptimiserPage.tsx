import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { ingredientApi, optimisationApi, referenceApi, specificationApi } from "../../api/endpoints";
import { SelectField, TextField } from "../../components/Field";
import { DownloadButtons } from "../../components/DownloadButtons";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { OptimiseRequest, RunDetail } from "../../types/api";
import { unitLabel } from "../../utils/format";
import { OptimiserResult } from "./OptimiserResult";
import { useCanChange } from "../../auth/AuthContext";

interface Line {
  key: number;
  id: string;
  min: string;
  max: string;
  available: string;
}
interface TargetRow {
  key: number;
  code: string;
  minimum: string;
  maximum: string;
}

const toApiError = (err: unknown) => (err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));

/** A blank box means "use the recorded default"; anything else must be a number. */
function parsed(text: string): { value: number | undefined; bad: boolean } {
  const t = text.trim();
  if (!t) return { value: undefined, bad: false };
  const n = Number(t);
  return Number.isFinite(n) ? { value: n, bad: false } : { value: undefined, bad: true };
}

/** The request for what is filled in, or the reason there is none yet. */
function toRequest(lines: Line[], batch: string, targets: TargetRow[], specId: string): { request?: OptimiseRequest; problem?: string } {
  const chosen = lines.filter((l) => l.id);
  if (!batch.trim()) return { problem: "Enter a batch size." };
  if (chosen.length === 0) return { problem: "Choose at least one ingredient." };
  const wanted: OptimiseRequest["targets"] = {};
  for (const t of targets) {
    const minimum = t.minimum.trim();
    const maximum = t.maximum.trim();
    if (t.code && (minimum || maximum)) wanted[t.code] = { ...(minimum && { minimum }), ...(maximum && { maximum }) };
  }
  if (!specId && Object.keys(wanted).length === 0) return { problem: "Choose a specification or add at least one target." };
  const ingredients: OptimiseRequest["ingredients"] = [];
  for (const l of chosen) {
    const min = parsed(l.min);
    const max = parsed(l.max);
    if (min.bad || max.bad) return { problem: "Inclusion limits must be numbers." };
    const available = l.available.trim();
    ingredients.push({
      ingredient_id: Number(l.id),
      ...(min.value !== undefined && { min_inclusion_pct: min.value }),
      ...(max.value !== undefined && { max_inclusion_pct: max.value }),
      ...(available && { available_kg: available }),
    });
  }
  return { request: { ingredients, batch_kg: batch.trim(), ...(specId && { specification_id: Number(specId) }), targets: wanted } };
}

export function OptimiserPage() {
  const canChange = useCanChange();
  const nextKey = useRef(3);
  const blank = (): Line => ({ key: nextKey.current++, id: "", min: "", max: "", available: "" });
  const [lines, setLines] = useState<Line[]>(() => [blank(), blank(), blank()]);
  const [targets, setTargets] = useState<TargetRow[]>([]);
  const [batch, setBatch] = useState("100");
  const [specId, setSpecId] = useState("");

  const ingredients = useApi(() => ingredientApi.list({ status: "active", sort: "name", page_size: 200 }));
  const nutrients = useApi(referenceApi.nutrients);
  const specs = useApi(() => specificationApi.list({ page_size: 200 }));
  const runs = useApi(() => optimisationApi.list(10));

  // The run on screen. `from` is the form as it was when run; null when opened from the list.
  const [shown, setShown] = useState<{ run: RunDetail; from: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [savedName, setSavedName] = useState<string | null>(null);

  // Counts runs started and opened, so that only the latest request may change the screen.
  const latest = useRef(0);

  const { request, problem } = toRequest(lines, batch, targets, specId);
  const wanted = request ? JSON.stringify(request) : "";
  const defaults = new Map((ingredients.data?.items ?? []).map((x) => [String(x.id), x]));

  async function run() {
    if (!request) return;
    const ticket = ++latest.current;
    setBusy(true);
    setError(null);
    setSaveError(null);
    setSavedName(null);
    try {
      const result = await optimisationApi.run(request);
      // The run is recorded either way, so the list is refreshed even if it is no longer wanted here.
      runs.reload();
      if (ticket !== latest.current) return;
      setShown({ run: result, from: wanted });
      setName("");
    } catch (err) {
      if (ticket === latest.current) setError(toApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function open(id: number) {
    const ticket = ++latest.current;
    setError(null);
    setSaveError(null);
    setSavedName(null);
    try {
      const result = await optimisationApi.get(id);
      if (ticket !== latest.current) return;
      setShown({ run: result, from: null });
      setName("");
    } catch (err) {
      if (ticket === latest.current) setError(toApiError(err));
    }
  }

  async function save() {
    if (!shown) return;
    const ticket = latest.current;
    setSaving(true);
    setSaveError(null);
    try {
      const saved = await optimisationApi.save(shown.run.id, { name: name.trim() });
      runs.reload();
      if (ticket !== latest.current) return;
      setSavedName(saved.name);
      setShown({ run: { ...shown.run, formulation_id: saved.id }, from: shown.from });
    } catch (err) {
      if (ticket === latest.current) setSaveError(toApiError(err));
    } finally {
      setSaving(false);
    }
  }

  const listed = ingredients.data?.items ?? [];
  const specChoices = (specs.data?.items ?? [])
    .filter((x) => x.status !== "archived")
    .map((x) => ({
      value: String(x.id),
      label: `${x.name} (version ${x.version}) · ${x.feeding_stage.name}${x.status === "draft" ? " · draft" : ""}`,
    }));

  const setLine = (key: number, change: Partial<Line>) => setLines((all) => all.map((l) => (l.key === key ? { ...l, ...change } : l)));
  const setTarget = (key: number, change: Partial<TargetRow>) =>
    setTargets((all) => all.map((t) => (t.key === key ? { ...t, ...change } : t)));

  function addAll() {
    const have = new Set(lines.map((l) => l.id));
    const more = listed.filter((x) => x.availability_status !== "unavailable" && !have.has(String(x.id)));
    setLines((all) => [...all.filter((l) => l.id), ...more.map((x) => ({ ...blank(), id: String(x.id) }))]);
  }

  const stale = shown !== null && shown.from !== null && shown.from !== wanted;
  const canSave = Boolean(shown && shown.run.status === "optimal" && shown.run.formulation_id === null && name.trim() && !saving);

  return (
    <>
      <h1>Optimiser</h1>
      <p className="muted">
        Finds the cheapest mix that meets the limits you give it. Every run is recorded, and a successful one can be saved as a
        formulation.
      </p>
      <FormError error={ingredients.error ?? nutrients.error ?? specs.error} />

      <section className="card form">
        <TextField label="Batch size (kg)" inputMode="decimal" value={batch} onChange={setBatch} />
      </section>

      <section className="card form" aria-label="Requirements">
        <h2>Requirements</h2>
        <SelectField
          label="Nutritional specification"
          placeholder="None (use only my own targets)"
          hint="Its minimum and maximum limits are applied. Targets below override it for the same nutrient."
          value={specId}
          onChange={setSpecId}
          options={specChoices}
        />
        <h3>Targets</h3>
        <p className="muted">Optional. Your own limits for a nutrient.</p>
        {targets.map((t, i) => (
          <div className="line" key={t.key}>
            <SelectField
              label={`Nutrient ${i + 1}`}
              placeholder="Select a nutrient"
              value={t.code}
              onChange={(code) => setTarget(t.key, { code })}
              options={(nutrients.data ?? [])
                .filter((n) => !targets.some((o) => o.key !== t.key && o.code === n.code))
                .map((n) => ({ value: n.code, label: `${n.name} (${unitLabel(n.unit)})` }))}
            />
            <TextField label={`Minimum ${i + 1}`} inputMode="decimal" value={t.minimum} onChange={(minimum) => setTarget(t.key, { minimum })} />
            <TextField label={`Maximum ${i + 1}`} inputMode="decimal" value={t.maximum} onChange={(maximum) => setTarget(t.key, { maximum })} />
            <button type="button" className="btn" aria-label={`Remove target ${i + 1}`} onClick={() => setTargets((all) => all.filter((o) => o.key !== t.key))}>
              Remove
            </button>
          </div>
        ))}
        <button type="button" className="btn" onClick={() => setTargets((all) => [...all, { key: nextKey.current++, code: "", minimum: "", maximum: "" }])}>
          Add target
        </button>
      </section>

      <section className="card form" aria-label="Ingredients">
        <h2>Ingredients to choose from</h2>
        <p className="muted">
          Leave a limit blank to use the ingredient’s recorded default. Inclusion limits are % of the batch. An ingredient with no
          recorded maximum is not capped.
        </p>
        {lines.map((line, i) => {
          const d = defaults.get(line.id);
          return (
            <div className="line" key={line.key}>
              <SelectField
                label={`Ingredient ${i + 1}`}
                placeholder="Select an ingredient"
                value={line.id}
                onChange={(id) => setLine(line.key, { id })}
                options={listed
                  .filter((x) => !lines.some((o) => o.key !== line.key && o.id === String(x.id)))
                  .map((x) => ({ value: String(x.id), label: x.name }))}
              />
              <TextField
                label={`Minimum % ${i + 1}`}
                inputMode="decimal"
                hint={d ? `default ${d.default_min_inclusion_pct ?? 0}` : undefined}
                value={line.min}
                onChange={(min) => setLine(line.key, { min })}
              />
              <TextField
                label={`Maximum % ${i + 1}`}
                inputMode="decimal"
                hint={d ? `default ${d.default_max_inclusion_pct ?? "none recorded"}` : undefined}
                value={line.max}
                onChange={(max) => setLine(line.key, { max })}
              />
              <TextField
                label={`Available kg ${i + 1}`}
                inputMode="decimal"
                hint="blank = no limit"
                value={line.available}
                onChange={(available) => setLine(line.key, { available })}
              />
              <button type="button" className="btn" aria-label={`Remove ingredient ${i + 1}`} onClick={() => setLines((all) => all.filter((l) => l.key !== line.key))}>
                Remove
              </button>
            </div>
          );
        })}
        <div className="row">
          <button type="button" className="btn" onClick={() => setLines((all) => [...all, blank()])}>
            Add ingredient
          </button>
          <button type="button" className="btn" onClick={addAll} disabled={listed.length === 0}>
            Add all available ingredients
          </button>
        </div>
      </section>

      <section className="card form" aria-label="Run">
        {problem && <p className="muted">{problem}</p>}
        <FormError error={error} />
        {canChange ? (
          <div className="row">
            <button type="button" className="btn btn-primary" disabled={!request || busy} onClick={run}>
              {busy ? "Optimising…" : "Run optimiser"}
            </button>
          </div>
        ) : (
          <p className="notice" role="status">
            Every optimiser run is recorded, so running it needs the Nutritionist role. You can still look at earlier runs
            below, and use the calculators on the Pearson Square, Formulation, Compare and Sensitivity pages.
          </p>
        )}
      </section>

      <div aria-live="polite">
        {shown && (
          <>
            {stale && <p className="notice">You have changed the inputs since this run. Run it again to see the effect.</p>}
            <OptimiserResult run={shown.run} />
            <p>
              <Link to={`/sensitivity?run=${shown.run.id}`}>Test what-if changes on run {shown.run.id}</Link>
            </p>
            <section className="card" aria-label="Download">
              <h2>Download this run</h2>
              <p className="muted">The recorded run as it was solved, whatever its result.</p>
              <DownloadButtons
                key={shown.run.id}
                title="Download this run"
                options={[
                  { label: "CSV", get: () => optimisationApi.exportFile(shown.run.id, "csv") },
                  { label: "Excel", get: () => optimisationApi.exportFile(shown.run.id, "xlsx") },
                ]}
              />
            </section>
            {shown.run.status === "optimal" && canChange && (
              <section className="card form" aria-label="Save">
                <h2>Save</h2>
                {shown.run.formulation_id !== null ? (
                  <p role="status">{savedName ? `Saved “${savedName}”.` : "This run has been saved as a formulation."}</p>
                ) : (
                  <>
                    <TextField label="Formulation name" maxLength={150} value={name} onChange={setName} />
                    <p className="muted">Saving is refused if prices, nutrient values or limits have changed since this run.</p>
                    <FormError error={saveError} />
                    <div className="row">
                      <button type="button" className="btn btn-primary" disabled={!canSave} onClick={save}>
                        {saving ? "Saving…" : "Save as formulation"}
                      </button>
                    </div>
                  </>
                )}
              </section>
            )}
          </>
        )}
      </div>

      <section className="card" aria-label="Recent runs">
        <h2>Recent runs</h2>
        <FormError error={runs.error} />
        {runs.data && runs.data.items.length === 0 && <p className="muted">No runs yet.</p>}
        <ul className="plain-list">
          {(runs.data?.items ?? []).map((r) => (
            <li key={r.id}>
              <strong>Run {r.id}</strong>{" "}
              <StatusPill tone={r.status === "optimal" ? "ok" : r.status === "missing_data" ? "warn" : "bad"}>
                {r.status.replace("_", " ")}
              </StatusPill>
              <div className="muted">
                {r.batch_size_kg} kg · {new Date(r.created_at).toLocaleString("en-GB")}
                {r.formulation_id !== null && " · saved"}
              </div>
              <button type="button" className="btn" aria-label={`Open run ${r.id}`} onClick={() => open(r.id)}>
                Open
              </button>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
