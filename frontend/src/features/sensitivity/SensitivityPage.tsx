import { useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { ingredientApi, optimisationApi, referenceApi, sensitivityApi } from "../../api/endpoints";
import { DownloadButtons } from "../../components/DownloadButtons";
import { CheckField, SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import type { ScenarioInput, SensitivityRequest, SensitivityResponse } from "../../types/api";
import { unitLabel } from "../../utils/format";
import { SensitivityResult } from "./SensitivityResult";

const MAX_SCENARIOS = 20;

interface PriceRow {
  key: number;
  id: string;
  pct: string;
}
interface AddRow {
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
interface Scenario {
  key: number;
  name: string;
  prices: PriceRow[];
  unavailable: string[];
  added: AddRow[];
  transport: "" | "yes" | "no";
  transportPct: string;
  targets: TargetRow[];
}

const toApiError = (err: unknown) => (err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));

/** A percentage change must be a number above -100 and at most 1000, the same as the server's rule. */
function percent(text: string): number | null {
  const t = text.trim();
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) && n > -100 && n <= 1000 ? n : null;
}

function plainNumber(text: string): number | null {
  const t = text.trim();
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
}

/** The request for what is filled in, or the first reason there is none yet. */
export function toRequest(runId: string, scenarios: Scenario[]): { scenarios?: ScenarioInput[]; problem?: string } {
  if (!runId) return { problem: "Choose a base run." };
  if (scenarios.length === 0) return { problem: "Add at least one scenario." };
  const names = new Set<string>();
  const out: ScenarioInput[] = [];
  for (const [i, s] of scenarios.entries()) {
    const at = `Scenario ${i + 1}: `;
    const name = s.name.trim();
    if (!name) return { problem: `${at}give it a name.` };
    if (names.has(name.toLowerCase())) return { problem: `${at}names must be different from each other.` };
    names.add(name.toLowerCase());
    const item: ScenarioInput = { name };

    const prices = s.prices.filter((p) => p.id || p.pct.trim());
    for (const p of prices) {
      if (!p.id) return { problem: `${at}choose an ingredient for each price change.` };
      if (percent(p.pct) === null) return { problem: `${at}a price change must be a number above -100 and at most 1000.` };
    }
    if (prices.length) item.price_changes = prices.map((p) => ({ ingredient_id: Number(p.id), change_pct: percent(p.pct) as number }));

    if (s.unavailable.length) item.unavailable_ingredient_ids = s.unavailable.map(Number);

    const added = s.added.filter((a) => a.id || a.min.trim() || a.max.trim() || a.available.trim());
    for (const a of added) {
      if (!a.id) return { problem: `${at}choose the ingredient to add.` };
      if ((a.min.trim() && plainNumber(a.min) === null) || (a.max.trim() && plainNumber(a.max) === null) || (a.available.trim() && plainNumber(a.available) === null))
        return { problem: `${at}limits on an added ingredient must be numbers.` };
    }
    if (added.length)
      item.added_ingredients = added.map((a) => ({
        ingredient_id: Number(a.id),
        ...(a.min.trim() && { min_inclusion_pct: Number(a.min) }),
        ...(a.max.trim() && { max_inclusion_pct: Number(a.max) }),
        ...(a.available.trim() && { available_kg: a.available.trim() }),
      }));

    if (s.transport) item.include_transport = s.transport === "yes";
    if (s.transportPct.trim()) {
      if (percent(s.transportPct) === null) return { problem: `${at}the transport change must be a number above -100 and at most 1000.` };
      if (s.transport === "no") return { problem: `${at}a transport cost change needs transport to be included.` };
      item.transport_change_pct = percent(s.transportPct) as number;
    }

    const targets = s.targets.filter((t) => t.code || t.minimum.trim() || t.maximum.trim());
    const wanted: NonNullable<ScenarioInput["target_changes"]> = {};
    for (const t of targets) {
      if (!t.code) return { problem: `${at}choose a nutrient for each limit change.` };
      if (!t.minimum.trim() && !t.maximum.trim()) return { problem: `${at}a limit change needs a minimum, a maximum or both.` };
      if ((t.minimum.trim() && plainNumber(t.minimum) === null) || (t.maximum.trim() && plainNumber(t.maximum) === null))
        return { problem: `${at}limits must be numbers.` };
      wanted[t.code] = { ...(t.minimum.trim() && { minimum: t.minimum.trim() }), ...(t.maximum.trim() && { maximum: t.maximum.trim() }) };
    }
    if (targets.length) item.target_changes = wanted;

    if (Object.keys(item).length === 1) return { problem: `${at}change at least one thing.` };
    out.push(item);
  }
  return { scenarios: out };
}

export function SensitivityPage() {
  const [params, setParams] = useSearchParams();
  const nextKey = useRef(1);
  const key = () => nextKey.current++;
  const blankScenario = (): Scenario => ({
    key: key(),
    name: "",
    prices: [],
    unavailable: [],
    added: [],
    transport: "",
    transportPct: "",
    targets: [],
  });

  const [runId, setRunId] = useState(() => (/^\d+$/.test(params.get("run") ?? "") ? (params.get("run") as string) : ""));
  const [scenarios, setScenarios] = useState<Scenario[]>(() => [blankScenario()]);

  const runs = useApi(() => optimisationApi.list(50));
  const base = useApi(() => (runId ? optimisationApi.get(Number(runId)) : Promise.resolve(null)), [runId]);
  const ingredients = useApi(() => ingredientApi.list({ status: "active", sort: "name", page_size: 200 }));
  const nutrients = useApi(referenceApi.nutrients);

  const [shown, setShown] = useState<{
    data: SensitivityResponse;
    from: string;
    request: SensitivityRequest;
    ticket: number;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const latest = useRef(0);

  const { scenarios: wanted, problem } = toRequest(runId, scenarios);
  const wantedText = wanted ? JSON.stringify({ runId, wanted }) : "";

  // The ingredients the base run chose from; when it has none (it was not solved), any active ingredient.
  const active = (ingredients.data?.items ?? []).map((x) => ({ value: String(x.id), label: x.name }));
  const inRun = (base.data?.result.ingredients ?? []).map((x) => ({ value: x.key, label: x.name }));
  const candidates = inRun.length > 0 ? inRun : active;
  const addable = inRun.length > 0 ? active.filter((a) => !inRun.some((r) => r.value === a.value)) : active;

  function chooseRun(id: string) {
    latest.current += 1; // an answer for the earlier base must not appear
    setShown(null);
    setError(null);
    setBusy(false);
    // Ingredient picks belong to the old run's ingredients, so they are cleared; everything else is kept.
    if (runId !== id) setScenarios((all) => all.map((s) => ({ ...s, prices: [], unavailable: [], added: [] })));
    setRunId(id);
    setParams(id ? { run: id } : {}, { replace: true });
  }

  async function run() {
    if (!wanted) return;
    const ticket = ++latest.current;
    setBusy(true);
    setError(null);
    try {
      const sent: SensitivityRequest = { run_id: Number(runId), scenarios: wanted };
      const data = await sensitivityApi.analyse(sent);
      if (ticket === latest.current) setShown({ data, from: wantedText, request: sent, ticket });
    } catch (err) {
      if (ticket === latest.current) setError(toApiError(err));
    } finally {
      if (ticket === latest.current) setBusy(false);
    }
  }

  const change = (k: number, patch: Partial<Scenario>) => setScenarios((all) => all.map((s) => (s.key === k ? { ...s, ...patch } : s)));
  const stale = shown !== null && shown.from !== wantedText;

  return (
    <>
      <h1>Sensitivity</h1>
      <p className="muted">
        Asks “what if?” of an earlier optimiser run. Each scenario changes the run’s inputs and solves it again, then shows what
        happens to the cost and the mix. Nothing is saved.
      </p>
      <FormError error={runs.error ?? ingredients.error ?? nutrients.error} />

      <section className="card form" aria-label="Base of the analysis">
        <h2>Base run</h2>
        <SelectField
          label="Base run"
          placeholder="Choose a run"
          hint="Scenarios are compared with this run, solved again with today’s data."
          value={runId}
          onChange={chooseRun}
          options={[
            ...(runs.data?.items ?? []).map((r) => ({
              value: String(r.id),
              label: `Run ${r.id} · ${r.status.replace("_", " ")} · ${r.batch_size_kg} kg · ${new Date(r.created_at).toLocaleDateString("en-GB")}`,
            })),
            // A run named in the address may be older than the 50 listed; it must still show as chosen.
            ...(runId && runs.data && !runs.data.items.some((r) => String(r.id) === runId) ? [{ value: runId, label: `Run ${runId}` }] : []),
          ]}
        />
        {runs.data && runs.data.items.length === 0 && <p className="muted">There are no runs yet. Run the optimiser first.</p>}
        <FormError error={base.error} />
        {base.data && base.data.status !== "optimal" && (
          <p className="notice">This run did not give a mix, so scenarios cannot be compared with it.</p>
        )}
      </section>

      {scenarios.map((s, n) => (
        <section className="card form" key={s.key} aria-label={`Scenario ${n + 1}`}>
          <h2>Scenario {n + 1}</h2>
          <TextField label={`Scenario name ${n + 1}`} maxLength={100} value={s.name} onChange={(name) => change(s.key, { name })} />

          <h3>Price changes</h3>
          <p className="muted">For example, soybean meal up 20%. A negative number is a fall.</p>
          {s.prices.map((p, i) => (
            <div className="line" key={p.key}>
              <SelectField
                label={`Price ingredient ${n + 1}.${i + 1}`}
                placeholder="Select an ingredient"
                value={p.id}
                onChange={(id) => change(s.key, { prices: s.prices.map((o) => (o.key === p.key ? { ...o, id } : o)) })}
                options={candidates.filter((c) => !s.prices.some((o) => o.key !== p.key && o.id === c.value))}
              />
              <TextField
                label={`Price change % ${n + 1}.${i + 1}`}
                inputMode="decimal"
                value={p.pct}
                onChange={(pct) => change(s.key, { prices: s.prices.map((o) => (o.key === p.key ? { ...o, pct } : o)) })}
              />
              <button type="button" className="btn" aria-label={`Remove price change ${n + 1}.${i + 1}`} onClick={() => change(s.key, { prices: s.prices.filter((o) => o.key !== p.key) })}>
                Remove
              </button>
            </div>
          ))}
          <button type="button" className="btn" onClick={() => change(s.key, { prices: [...s.prices, { key: key(), id: "", pct: "" }] })}>
            Add price change
          </button>

          <h3>Ingredients that become unavailable</h3>
          <p className="muted">For example, fish meal cannot be bought.</p>
          {candidates.length === 0 && <p className="muted">Choose a base run to see its ingredients.</p>}
          {candidates.map((c) => (
            <CheckField
              key={c.value}
              label={`${c.label} unavailable (scenario ${n + 1})`}
              checked={s.unavailable.includes(c.value)}
              onChange={(on) => change(s.key, { unavailable: on ? [...s.unavailable, c.value] : s.unavailable.filter((v) => v !== c.value) })}
            />
          ))}

          <h3>Ingredients to add</h3>
          <p className="muted">Can another ingredient make the feed cheaper? Leave a limit blank to use the recorded default.</p>
          {s.added.map((a, i) => (
            <div className="line" key={a.key}>
              <SelectField
                label={`Added ingredient ${n + 1}.${i + 1}`}
                placeholder="Select an ingredient"
                value={a.id}
                onChange={(id) => change(s.key, { added: s.added.map((o) => (o.key === a.key ? { ...o, id } : o)) })}
                options={addable.filter((c) => !s.added.some((o) => o.key !== a.key && o.id === c.value))}
              />
              <TextField label={`Added minimum % ${n + 1}.${i + 1}`} inputMode="decimal" value={a.min} onChange={(min) => change(s.key, { added: s.added.map((o) => (o.key === a.key ? { ...o, min } : o)) })} />
              <TextField label={`Added maximum % ${n + 1}.${i + 1}`} inputMode="decimal" value={a.max} onChange={(max) => change(s.key, { added: s.added.map((o) => (o.key === a.key ? { ...o, max } : o)) })} />
              <TextField label={`Added available kg ${n + 1}.${i + 1}`} inputMode="decimal" value={a.available} onChange={(available) => change(s.key, { added: s.added.map((o) => (o.key === a.key ? { ...o, available } : o)) })} />
              <button type="button" className="btn" aria-label={`Remove added ingredient ${n + 1}.${i + 1}`} onClick={() => change(s.key, { added: s.added.filter((o) => o.key !== a.key) })}>
                Remove
              </button>
            </div>
          ))}
          <button type="button" className="btn" onClick={() => change(s.key, { added: [...s.added, { key: key(), id: "", min: "", max: "", available: "" }] })}>
            Add ingredient
          </button>

          <h3>Transport</h3>
          <p className="muted">How does transport cost affect the price of the feed?</p>
          <SelectField
            label={`Transport in prices ${n + 1}`}
            value={s.transport}
            onChange={(transport) => change(s.key, { transport: transport as Scenario["transport"] })}
            options={[
              { value: "", label: "Leave as in the base run" },
              { value: "yes", label: "Include transport in prices" },
              { value: "no", label: "Leave transport out of prices" },
            ]}
          />
          <TextField label={`Transport cost change % ${n + 1}`} inputMode="decimal" hint="Needs transport to be included." value={s.transportPct} onChange={(transportPct) => change(s.key, { transportPct })} />

          <h3>Nutrient limits</h3>
          <p className="muted">Replaces both limits of a nutrient. A limit you leave blank is removed for this scenario.</p>
          {s.targets.map((t, i) => (
            <div className="line" key={t.key}>
              <SelectField
                label={`Limit nutrient ${n + 1}.${i + 1}`}
                placeholder="Select a nutrient"
                value={t.code}
                onChange={(code) => change(s.key, { targets: s.targets.map((o) => (o.key === t.key ? { ...o, code } : o)) })}
                options={(nutrients.data ?? [])
                  .filter((x) => !s.targets.some((o) => o.key !== t.key && o.code === x.code))
                  .map((x) => ({ value: x.code, label: `${x.name} (${unitLabel(x.unit)})` }))}
              />
              <TextField label={`Limit minimum ${n + 1}.${i + 1}`} inputMode="decimal" value={t.minimum} onChange={(minimum) => change(s.key, { targets: s.targets.map((o) => (o.key === t.key ? { ...o, minimum } : o)) })} />
              <TextField label={`Limit maximum ${n + 1}.${i + 1}`} inputMode="decimal" value={t.maximum} onChange={(maximum) => change(s.key, { targets: s.targets.map((o) => (o.key === t.key ? { ...o, maximum } : o)) })} />
              <button type="button" className="btn" aria-label={`Remove limit change ${n + 1}.${i + 1}`} onClick={() => change(s.key, { targets: s.targets.filter((o) => o.key !== t.key) })}>
                Remove
              </button>
            </div>
          ))}
          <button type="button" className="btn" onClick={() => change(s.key, { targets: [...s.targets, { key: key(), code: "", minimum: "", maximum: "" }] })}>
            Add limit change
          </button>

          <div className="row">
            <button type="button" className="btn" aria-label={`Remove scenario ${n + 1}`} onClick={() => setScenarios((all) => all.filter((o) => o.key !== s.key))}>
              Remove scenario
            </button>
          </div>
        </section>
      ))}

      <section className="card form" aria-label="Run scenarios">
        <div className="row">
          <button type="button" className="btn" disabled={scenarios.length >= MAX_SCENARIOS} onClick={() => setScenarios((all) => [...all, blankScenario()])}>
            Add scenario
          </button>
        </div>
        {problem && <p className="muted">{problem}</p>}
        <FormError error={error} />
        <div className="row">
          <button type="button" className="btn btn-primary" disabled={!wanted || busy} onClick={run}>
            {busy ? "Analysing…" : "Run analysis"}
          </button>
        </div>
      </section>

      <div aria-live="polite">
        {shown && (
          <>
            {stale && <p className="notice">You have changed the inputs since this analysis. Run it again to see the effect.</p>}
            <SensitivityResult data={shown.data} />
            <section className="card" aria-label="Download">
              <h2>Download this analysis</h2>
              <p className="muted">
                The analysis is solved again on the data stored now, so the file can differ from the screen if prices or values
                have changed in between.
              </p>
              <DownloadButtons
                key={shown.ticket}
                title="Download this analysis"
                options={[
                  { label: "CSV", get: () => sensitivityApi.exportFile(shown.request, "csv") },
                  { label: "Excel", get: () => sensitivityApi.exportFile(shown.request, "xlsx") },
                ]}
              />
            </section>
          </>
        )}
      </div>
    </>
  );
}
