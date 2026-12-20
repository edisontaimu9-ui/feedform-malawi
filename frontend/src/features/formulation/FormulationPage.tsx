import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { calculationApi, formulationApi, ingredientApi, referenceApi, specificationApi } from "../../api/endpoints";
import { SelectField, TextField } from "../../components/Field";
import { DownloadButtons } from "../../components/DownloadButtons";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import type { EvaluateRequest, EvaluateResult } from "../../types/api";
import { basisLabel, unitLabel } from "../../utils/format";
import { FormulationResult } from "./FormulationResult";
import { SavedList } from "./SavedList";
import { Can } from "../../components/Can";

interface Line {
  key: number;
  id: string;
  quantity: string;
}
interface TargetRow {
  key: number;
  code: string;
  minimum: string;
  maximum: string;
}

/** Wait for typing to pause before asking the server. */
const DELAY_MS = 400;

/** The request for what is filled in so far, or null when there is nothing to analyse yet. */
function toRequest(lines: Line[], batch: string, targets: TargetRow[], specId: string): EvaluateRequest | null {
  const ingredients = lines
    .filter((l) => l.id && l.quantity.trim())
    .map((l) => ({ ingredient_id: Number(l.id), quantity_kg: l.quantity.trim() }));
  if (!batch.trim() || !ingredients.some((i) => Number(i.quantity_kg) !== 0)) return null;
  const wanted: EvaluateRequest["targets"] = {};
  for (const t of targets) {
    const minimum = t.minimum.trim();
    const maximum = t.maximum.trim();
    if (t.code && (minimum || maximum)) {
      wanted[t.code] = { ...(minimum && { minimum }), ...(maximum && { maximum }) };
    }
  }
  return { ingredients, batch_kg: batch.trim(), ...(specId && { specification_id: Number(specId) }), targets: wanted };
}

export function FormulationPage() {
  const nextKey = useRef(3);
  const [lines, setLines] = useState<Line[]>(() => [0, 1, 2].map((key) => ({ key, id: "", quantity: "" })));
  const [targets, setTargets] = useState<TargetRow[]>([]);
  const [batch, setBatch] = useState("100");
  const [answer, setAnswer] = useState<{ for: string; result?: EvaluateResult; error?: ApiError } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const ingredients = useApi(() => ingredientApi.list({ status: "active", sort: "name", page_size: 200 }));
  const nutrients = useApi(referenceApi.nutrients);
  // Specifications that can still be chosen. The one a saved record used may be archived since.
  const specs = useApi(() => specificationApi.list({ page_size: 200 }));
  const [specId, setSpecId] = useState("");
  const [openedSpec, setOpenedSpec] = useState<{ id: string; label: string } | null>(null);

  // The saved record being edited, and the names it was saved with (some may be inactive now).
  const [opened, setOpened] = useState<{ id: number; names: Record<string, string> } | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [savedAs, setSavedAs] = useState<{ for: string; name: string } | null>(null);
  const saved = useApi(formulationApi.list);

  const request = toRequest(lines, batch, targets, specId);
  const wanted = request ? JSON.stringify(request) : "";

  useEffect(() => {
    if (!wanted) return;
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const result = await calculationApi.evaluate(JSON.parse(wanted) as EvaluateRequest);
        if (!cancelled) setAnswer({ for: wanted, result });
      } catch (err) {
        const error = err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error");
        if (!cancelled) setAnswer({ for: wanted, error });
      }
    }, DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [wanted, attempt]);

  // An answer is only shown while it still matches what is on screen.
  const current = answer && answer.for === wanted ? answer : null;

  const toApiError = (err: unknown) =>
    err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error");

  async function save(id: number | null) {
    if (!request) return;
    setBusy(true);
    setSaveError(null);
    setSavedAs(null);
    try {
      const data = { ...request, name: name.trim() };
      const record = id === null ? await formulationApi.create(data) : await formulationApi.replace(id, data);
      setOpened((o) => ({ id: record.id, names: o?.names ?? {} }));
      setSavedAs({ for: `${record.name}\n${wanted}`, name: record.name });
      saved.reload();
    } catch (err) {
      setSaveError(toApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function open(id: number) {
    setSaveError(null);
    setSavedAs(null);
    try {
      const record = await formulationApi.get(id);
      // Limits that only repeat the specification are not the user's own targets.
      let fromSpec = new Map<string, { minimum: number | null; maximum: number | null }>();
      if (record.specification_id !== null) {
        try {
          const spec = await specificationApi.get(record.specification_id);
          fromSpec = new Map(spec.requirements.map((r) => [r.nutrient_code, { minimum: r.minimum, maximum: r.maximum }]));
        } catch {
          // Without the specification, every saved limit stays visible as a target.
        }
      }
      setOpened({ id, names: Object.fromEntries(record.ingredients.map((i) => [String(i.ingredient_id), i.name])) });
      setName(record.name);
      setSpecId(record.specification_id === null ? "" : String(record.specification_id));
      setOpenedSpec(
        record.specification_id === null
          ? null
          : { id: String(record.specification_id), label: record.specification_name ?? "Saved specification" },
      );
      setBatch(String(record.batch_size_kg));
      setLines(record.ingredients.map((i) => ({ key: nextKey.current++, id: String(i.ingredient_id), quantity: String(i.quantity_kg) })));
      setTargets(
        record.nutrients
          .filter((n) => n.minimum !== null || n.maximum !== null)
          .filter((n) => {
            const own = fromSpec.get(n.nutrient_code);
            return !own || own.minimum !== n.minimum || own.maximum !== n.maximum;
          })
          .map((n) => ({ key: nextKey.current++, code: n.nutrient_code, minimum: String(n.minimum ?? ""), maximum: String(n.maximum ?? "") })),
      );
    } catch (err) {
      setSaveError(toApiError(err));
    }
  }

  async function remove(id: number) {
    setSaveError(null);
    try {
      await formulationApi.remove(id);
      if (opened?.id === id) setOpened(null);
      setSavedAs(null);
      saved.reload();
    } catch (err) {
      setSaveError(toApiError(err));
    }
  }

  const listed = ingredients.data?.items ?? [];
  const choices = [
    ...listed.map((x) => ({ value: String(x.id), label: x.name })),
    ...Object.entries(opened?.names ?? {})
      .filter(([id]) => !listed.some((x) => String(x.id) === id))
      .map(([value, label]) => ({ value, label })),
  ];
  const specChoices = [
    ...(specs.data?.items ?? [])
      .filter((x) => x.status !== "archived")
      .map((x) => ({
        value: String(x.id),
        label: `${x.name} (version ${x.version}) · ${x.feeding_stage.name}${x.status === "draft" ? " · draft" : ""}`,
      })),
  ];
  if (openedSpec && !specChoices.some((c) => c.value === openedSpec.id)) {
    specChoices.push({ value: openedSpec.id, label: openedSpec.label });
  }
  const usedSpec = current?.result?.specification ?? null;
  const canSave = Boolean(request && name.trim() && current?.result?.evaluation.batch.balanced && !busy);
  const justSaved = savedAs !== null && savedAs.for === `${name.trim()}\n${wanted}`;

  const setLine = (key: number, change: Partial<Line>) =>
    setLines((all) => all.map((l) => (l.key === key ? { ...l, ...change } : l)));
  const setTarget = (key: number, change: Partial<TargetRow>) =>
    setTargets((all) => all.map((t) => (t.key === key ? { ...t, ...change } : t)));

  return (
    <>
      <h1>Formulation</h1>
      <p className="muted">Mix ingredients by hand. The analysis updates as you type.</p>
      <FormError error={ingredients.error ?? nutrients.error} />
      <SavedList items={saved.data?.items ?? []} total={saved.data?.total ?? 0} error={saved.error} onOpen={open} onDelete={remove} />

      <section className="card form">
        <TextField label="Batch size (kg)" inputMode="decimal" value={batch} onChange={setBatch} />
      </section>

      <section className="card form" aria-label="Ingredients">
        <h2>Ingredients</h2>
        {lines.map((line, i) => (
          <div className="line" key={line.key}>
            <SelectField
              label={`Ingredient ${i + 1}`}
              placeholder="Select an ingredient"
              value={line.id}
              onChange={(id) => setLine(line.key, { id })}
              // Each ingredient can be used once.
              options={choices.filter((x) => !lines.some((o) => o.key !== line.key && o.id === x.value))}
            />
            <TextField
              label={`Quantity ${i + 1} (kg)`}
              inputMode="decimal"
              value={line.quantity}
              onChange={(quantity) => setLine(line.key, { quantity })}
            />
            <button type="button" className="btn" aria-label={`Remove ingredient ${i + 1}`} onClick={() => setLines((all) => all.filter((l) => l.key !== line.key))}>
              Remove
            </button>
          </div>
        ))}
        <button type="button" className="btn" onClick={() => setLines((all) => [...all, { key: nextKey.current++, id: "", quantity: "" }])}>
          Add ingredient
        </button>
      </section>

      <section className="card form" aria-label="Requirements">
        <h2>Requirements</h2>
        <SelectField
          label="Nutritional specification"
          placeholder="None (use only my own targets)"
          hint="Its minimum and maximum limits are checked. Targets below override it for the same nutrient."
          value={specId}
          onChange={setSpecId}
          options={specChoices}
        />
        <FormError error={specs.error} />
        {usedSpec && (
          <p className="muted">
            {usedSpec.feeding_stage.name}
            {usedSpec.breed_or_strain ? ` · ${usedSpec.breed_or_strain}` : ""} · {usedSpec.status} · source:{" "}
            {usedSpec.source_title}
            {usedSpec.publication_year ? ` (${usedSpec.publication_year})` : ""}
            {usedSpec.digestible_basis ? ` · ${basisLabel(usedSpec.digestible_basis)} amino acids` : ""}
          </p>
        )}
      </section>

      <section className="card form" aria-label="Targets">
        <h2>Targets</h2>
        <p className="muted">Optional. Your own limits, which override the specification for the same nutrient.</p>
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

      <Can>
      <section className="card form" aria-label="Save">
        <h2>Save</h2>
        <TextField label="Formulation name" maxLength={150} value={name} onChange={setName} />
        <p className="muted">
          Saving keeps today’s values and prices. Opening it again recalculates with the current ones. Quantities must add
          up to the batch size.
        </p>
        <FormError error={saveError} />
        {justSaved && <p role="status">Saved “{savedAs.name}”.</p>}
        <div className="row">
          <button type="button" className="btn btn-primary" disabled={!canSave} onClick={() => save(opened?.id ?? null)}>
            {busy ? "Saving…" : opened ? "Save changes" : "Save"}
          </button>
          {opened && (
            <button type="button" className="btn" disabled={!canSave} onClick={() => save(null)}>
              Save as new
            </button>
          )}
        </div>
      </section>
      </Can>

      {opened && (
        <section className="card" aria-label="Report">
          <h2>Report</h2>
          <p className="muted">
            The report is built from the saved version of this formulation. Save your changes first if you have edited it.
          </p>
          <DownloadButtons
            key={opened.id}
            title="Download the report"
            options={[
              { label: "PDF", get: () => formulationApi.reportPdf(opened.id) },
              { label: "CSV", get: () => formulationApi.exportFile(opened.id, "csv") },
              { label: "Excel", get: () => formulationApi.exportFile(opened.id, "xlsx") },
            ]}
          />
        </section>
      )}

      <div aria-live="polite">
        {!request && <p className="muted">Choose an ingredient and enter its quantity to see the analysis.</p>}
        {request && !current && <p role="status">Calculating…</p>}
        {current?.error && (
          <>
            <FormError error={current.error} />
            <button
              type="button"
              className="btn"
              onClick={() => {
                setAnswer(null);
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </button>
          </>
        )}
        {current?.result && <FormulationResult result={current.result} />}
      </div>
    </>
  );
}
