import { useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { comparisonApi, formulationApi } from "../../api/endpoints";
import { DownloadButtons } from "../../components/DownloadButtons";
import { CheckField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { FormulationComparison } from "../../types/api";
import { formatMoney } from "../../utils/format";

const MAX = 6;
const num = (n: number, digits = 2) => new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(n);
const STATUS_TEXT: Record<string, string> = {
  meets: "meets",
  below_min: "below minimum",
  above_max: "above maximum",
  no_requirement: "no limit",
  missing_data: "missing data",
};

export function ComparePage() {
  const saved = useApi(formulationApi.list);
  const [chosen, setChosen] = useState<number[]>([]);
  const [result, setResult] = useState<FormulationComparison | null>(null);
  const [resultKey, setResultKey] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);

  function toggle(id: number, on: boolean) {
    latest.current += 1; // a response for the earlier selection must not appear
    setResult(null);
    setError(null);
    setBusy(false);
    setChosen((c) => (on ? [...c, id] : c.filter((x) => x !== id)));
  }

  async function run() {
    const mine = ++latest.current;
    setBusy(true);
    setError(null);
    try {
      const out = await comparisonApi.compare(chosen);
      if (mine === latest.current) {
        setResult(out);
        setResultKey(mine);
      }
    } catch (err) {
      if (mine === latest.current) setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
    } finally {
      if (mine === latest.current) setBusy(false);
    }
  }

  const items = saved.data?.items ?? [];
  return (
    <div className="stack">
      <h1>Compare formulations</h1>
      <p className="muted">
        Choose 2 to {MAX} saved formulations. Cost is compared only between formulations that meet their nutritional
        constraints. Save an optimiser result as a formulation to compare it.
      </p>
      <section className="card" aria-labelledby="pick-heading">
        <h2 id="pick-heading">Saved formulations</h2>
        <FormError error={saved.error} />
        {saved.data && items.length < 2 && <p className="muted">Save at least two formulations to compare them.</p>}
        {items.map((f) => (
          <CheckField
            key={f.id}
            label={f.name}
            checked={chosen.includes(f.id)}
            disabled={!chosen.includes(f.id) && chosen.length >= MAX}
            onChange={(on) => toggle(f.id, on)}
            hint={`${num(f.batch_size_kg, 3)} kg${f.cost_per_kg ? ` · ${formatMoney(f.cost_per_kg, f.currency)}/kg` : ""} · ${f.adequacy_status.replace("_", " ")}`}
          />
        ))}
        {chosen.length >= MAX && <p className="muted">Six is the most that can be compared. Untick one to choose another.</p>}
        <button className="btn btn-primary" type="button" disabled={chosen.length < 2 || busy} onClick={run}>
          {busy ? "Comparing…" : "Compare"}
        </button>
        {chosen.length < 2 && <p className="muted">Choose at least two formulations.</p>}
      </section>
      <FormError error={error} />
      {result && <CompareResult key={resultKey} data={result} />}
    </div>
  );
}

function CompareResult({ data }: { data: FormulationComparison }) {
  const rows = data.formulations;
  return (
    <>
      <section className="card" aria-labelledby="cost-heading">
        <h2 id="cost-heading">Cost</h2>
        {data.notes.map((n) => (
          <p key={n} className="alert" role="note">
            {n}
          </p>
        ))}
        <ul className="plain-list">
          {rows.map((f) => (
            <li key={f.id}>
              <strong>{f.name}</strong>{" "}
              {f.rank === null ? (
                <StatusPill tone="warn">Not ranked</StatusPill>
              ) : (
                <StatusPill tone={f.rank === 1 ? "ok" : "muted"}>{f.rank === 1 ? "Cheapest" : `Rank ${f.rank}`}</StatusPill>
              )}
              <div>
                {f.cost_per_kg ? `${formatMoney(f.cost_per_kg, f.currency)} per kg` : "Cost unknown"}
                {f.cost_per_50kg && f.cost_per_100kg
                  ? ` · ${formatMoney(f.cost_per_50kg, f.currency)} per 50 kg · ${formatMoney(f.cost_per_100kg, f.currency)} per 100 kg`
                  : ""}
                {f.rank !== null && f.rank !== 1 && f.difference_per_kg !== null && f.difference_pct !== null
                  ? ` · ${formatMoney(f.difference_per_kg, f.currency)} (${num(f.difference_pct, 1)}%) more than the cheapest`
                  : ""}
              </div>
              <div className="muted">
                {f.method} · {num(f.batch_size_kg, 3)} kg batch · {f.specification_name ?? "no specification"}
                {f.feeding_stage ? ` · ${f.feeding_stage}` : ""} · prices from {f.price_date} ·{" "}
                {f.transport_included ? "transport included" : "transport not included"} · adequacy:{" "}
                {f.adequacy_status.replace("_", " ")}
              </div>
              {f.issues.map((i) => (
                <div key={i.code} className="alert">
                  {i.message}
                </div>
              ))}
            </li>
          ))}
        </ul>
      </section>

      <section className="card" aria-labelledby="ingredients-heading">
        <h2 id="ingredients-heading">Ingredients (% of batch)</h2>
        <div className="matrix-wrap">
          <table className="matrix">
            <thead>
              <tr>
                <th scope="col">Ingredient</th>
                {rows.map((f) => (
                  <th key={f.id} scope="col">
                    {f.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.ingredients.map((i) => (
                <tr key={i.ingredient_id}>
                  <th scope="row">{i.name}</th>
                  {i.entries.map((e, k) => (
                    <td key={rows[k].id}>{e ? num(e.inclusion_pct, 2) : "–"}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card" aria-labelledby="nutrients-heading">
        <h2 id="nutrients-heading">Nutrients</h2>
        <div className="matrix-wrap">
          <table className="matrix">
            <thead>
              <tr>
                <th scope="col">Nutrient</th>
                {rows.map((f) => (
                  <th key={f.id} scope="col">
                    {f.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.nutrients.map((n) => (
                <tr key={n.nutrient_code}>
                  <th scope="row">
                    {n.nutrient_name} ({n.unit})
                  </th>
                  {n.entries.map((e, k) => (
                    <td key={rows[k].id}>
                      {e === null ? "–" : e.value === null ? "no value" : num(e.value, 4)}
                      {e && e.status !== "no_requirement" && (
                        <div className="muted">{STATUS_TEXT[e.status] ?? e.status}</div>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="card" aria-label="Download">
        <h2>Download this comparison</h2>
        <DownloadButtons
          title="Download this comparison"
          options={[
            { label: "CSV", get: () => comparisonApi.exportFile(rows.map((f) => f.id), "csv") },
            { label: "Excel", get: () => comparisonApi.exportFile(rows.map((f) => f.id), "xlsx") },
          ]}
        />
      </section>
      <p className="muted">{data.notice}</p>
    </>
  );
}
