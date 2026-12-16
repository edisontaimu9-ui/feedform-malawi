import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { calculationApi, ingredientApi, referenceApi } from "../../api/endpoints";
import { SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import type { EvaluateRequest, EvaluateResult } from "../../types/api";
import { unitLabel } from "../../utils/format";
import { FormulationResult } from "./FormulationResult";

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
function toRequest(lines: Line[], batch: string, targets: TargetRow[]): EvaluateRequest | null {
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
  return { ingredients, batch_kg: batch.trim(), targets: wanted };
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

  const request = toRequest(lines, batch, targets);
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

  const setLine = (key: number, change: Partial<Line>) =>
    setLines((all) => all.map((l) => (l.key === key ? { ...l, ...change } : l)));
  const setTarget = (key: number, change: Partial<TargetRow>) =>
    setTargets((all) => all.map((t) => (t.key === key ? { ...t, ...change } : t)));

  return (
    <>
      <h1>Formulation</h1>
      <p className="muted">Mix ingredients by hand. The analysis updates as you type. Nothing is saved yet.</p>
      <FormError error={ingredients.error ?? nutrients.error} />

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
              options={(ingredients.data?.items ?? [])
                .filter((x) => !lines.some((o) => o.key !== line.key && o.id === String(x.id)))
                .map((x) => ({ value: String(x.id), label: x.name }))}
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

      <section className="card form" aria-label="Targets">
        <h2>Targets</h2>
        <p className="muted">Optional. Enter limits from your own reference; none are built in yet.</p>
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
