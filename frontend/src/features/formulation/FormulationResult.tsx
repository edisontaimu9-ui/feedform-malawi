import { StatusPill, type PillTone } from "../../components/StatusPill";
import type { EvaluateResult, EvaluationStatus, NutrientCheck } from "../../types/api";
import { formatMoney, formatValue, STATUS_LABELS } from "../../utils/format";

const OVERALL: Record<EvaluationStatus, { text: string; tone: PillTone }> = {
  meets: { text: "Meets the targets set", tone: "ok" },
  fails: { text: "Outside one or more targets", tone: "bad" },
  incomplete_data: { text: "Cannot judge: missing data", tone: "warn" },
  batch_mismatch: { text: "Quantities do not match the batch", tone: "bad" },
  not_assessed: { text: "No targets set", tone: "muted" },
};

const CHECK: Record<NutrientCheck["status"], { text: string; tone: PillTone }> = {
  meets: { text: "Meets requirement", tone: "ok" },
  below_min: { text: "Below requirement", tone: "bad" },
  above_max: { text: "Above maximum", tone: "bad" },
  missing_data: { text: "Missing nutritional data", tone: "warn" },
};

const kg = (n: number) => `${n.toLocaleString("en-GB", { maximumFractionDigits: 3 })} kg`;

function limits(c: NutrientCheck): string {
  return [
    c.minimum !== null && `min ${formatValue(c.minimum, c.unit)}`,
    c.maximum !== null && `max ${formatValue(c.maximum, c.unit)}`,
  ]
    .filter(Boolean)
    .join(", ");
}

export function FormulationResult({ result }: { result: EvaluateResult }) {
  const { evaluation, cost, currency } = result;
  const { batch } = evaluation;
  const overall = OVERALL[evaluation.status];
  const money = (v: string) => formatMoney(v, currency);
  return (
    <>
      <section className="card">
        <h2>Result</h2>
        <p><StatusPill tone={overall.tone}>{overall.text}</StatusPill></p>
        <p>
          {kg(batch.total_kg)} of {kg(batch.batch_kg)}
          {!batch.balanced &&
            (batch.difference_kg < 0 ? `: ${kg(-batch.difference_kg)} still to add` : `: ${kg(batch.difference_kg)} too much`)}
        </p>
        {evaluation.checks.length > 0 && (
          <ul className="plain-list" aria-label="Target checks">
            {evaluation.checks.map((c) => (
              <li key={c.nutrient_code}>
                <strong>{c.nutrient_name}</strong>{" "}
                <StatusPill tone={CHECK[c.status].tone}>{CHECK[c.status].text}</StatusPill>
                <div className="muted">
                  {c.value === null ? "No value" : formatValue(c.value, c.unit)} ({limits(c)})
                  {c.gap !== null && ` · ${c.status === "below_min" ? "short by" : "over by"} ${formatValue(c.gap, c.unit)}`}
                </div>
              </li>
            ))}
          </ul>
        )}
        <p className="notice">{result.notice}</p>
        {result.warnings.length > 0 && (
          <ul className="notice">
            {result.warnings.map((w) => <li key={w}>{w}</li>)}
          </ul>
        )}
      </section>

      <section className="card" aria-label="Ingredients and cost">
        <h2>Ingredients and cost</h2>
        <ul className="plain-list">
          {result.ingredients.map((i) => (
            <li key={i.ingredient_id}>
              <strong>{i.name}</strong>
              <div className="muted">
                {kg(i.quantity_kg)} · {i.inclusion_pct.toLocaleString("en-GB", { maximumFractionDigits: 2 })} % ·{" "}
                {i.cost === null ? "no price" : money(i.cost)}
                {i.price.supplier && ` (${i.price.supplier.name})`}
              </div>
            </li>
          ))}
        </ul>
        {cost.total !== null && cost.per_kg !== null && cost.per_50kg !== null && cost.per_100kg !== null ? (
          <dl className="facts">
            <dt>Total</dt><dd>{money(cost.total)}</dd>
            <dt>Per kg</dt><dd>{money(cost.per_kg)}</dd>
            <dt>Per 50 kg bag</dt><dd>{money(cost.per_50kg)}</dd>
            <dt>Per 100 kg</dt><dd>{money(cost.per_100kg)}</dd>
          </dl>
        ) : (
          <p className="notice">Cost not calculated. No price for: {cost.missing_price_ingredients.join(", ")}.</p>
        )}
      </section>

      <section className="card" aria-label="Nutrient analysis">
        <h2>Nutrient analysis</h2>
        {!result.data_quality.fully_verified && (
          <p className="muted">Not every value here is complete and verified.</p>
        )}
        <ul className="plain-list">
          {result.nutrients.map((n) => (
            <li key={n.code}>
              <strong>{n.name}</strong>:{" "}
              {n.display_value === null ? (
                <>
                  <StatusPill tone="warn">Missing data</StatusPill>
                  <div className="muted">No value for {n.missing_ingredients.join(", ")}</div>
                </>
              ) : (
                <>
                  {formatValue(n.display_value, n.unit)}
                  {n.weakest_verification && n.weakest_verification !== "verified" && (
                    <span className="muted"> · {STATUS_LABELS[n.weakest_verification].toLowerCase()} data</span>
                  )}
                </>
              )}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
