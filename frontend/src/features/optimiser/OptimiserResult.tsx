import { StatusPill, type PillTone } from "../../components/StatusPill";
import type { Diagnosis, OptimisationStatus, RunDetail } from "../../types/api";
import { formatMoney, unitLabel } from "../../utils/format";

export const STATUS: Record<OptimisationStatus, { text: string; tone: PillTone }> = {
  optimal: { text: "Least-cost mix found", tone: "ok" },
  infeasible: { text: "No mix meets every limit", tone: "bad" },
  unbounded: { text: "Problem is not bounded", tone: "bad" },
  missing_data: { text: "Cannot solve: missing data", tone: "warn" },
  solver_error: { text: "The solver did not give a usable answer", tone: "bad" },
  rounding_failed: { text: "Could not round to whole grams", tone: "bad" },
};

const LIMIT_TEXT = {
  minimum_inclusion: "held at its minimum inclusion",
  maximum_inclusion: "held at its maximum inclusion",
  available_quantity: "limited by the quantity available",
} as const;

/** Amounts arrive as exact strings; show them without trailing zeros. */
function num(value: string | number, digits = 4): string {
  return new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(Number(value));
}
const kg = (value: string | number) => `${num(value, 3)} kg`;

export function OptimiserResult({ run }: { run: RunDetail }) {
  const { result } = run;
  const status = STATUS[result.status];
  const nutrient = (code: string) => run.nutrients.find((n) => n.code === code);
  const withUnit = (code: string, value: string) => `${num(value)} ${unitLabel(nutrient(code)?.unit ?? "")}`.trim();
  const nameOf = (code: string) => nutrient(code)?.name ?? code;
  const money = (value: string) => formatMoney(value, run.currency);
  const spec = run.specification;

  return (
    <>
      <section className="card" aria-label="Optimisation result">
        <h2>Result</h2>
        <p>
          <StatusPill tone={status.tone}>{status.text}</StatusPill>
        </p>
        <p>{result.message}</p>
        <p className="muted">
          Run {run.id} · {kg(run.batch_size_kg)} batch · prices of {run.price_date}
          {spec ? ` · ${spec.name} (version ${spec.version}), source: ${spec.source_title}` : ""}
        </p>
        {result.tightened_for_rounding && (
          <p className="muted">
            Limits were tightened very slightly so that whole-gram quantities still meet them. The cost can be marginally higher
            as a result.
          </p>
        )}
        {run.warnings.length > 0 && (
          <ul className="notice" aria-label="Warnings">
            {run.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}
        <p className="notice">{run.notice}</p>
      </section>

      {result.status === "optimal" && <Optimal run={run} money={money} withUnit={withUnit} nameOf={nameOf} />}
      {result.status === "missing_data" && <Missing run={run} nameOf={nameOf} />}
      {result.status === "infeasible" && result.diagnosis && (
        <Diagnosed diagnosis={result.diagnosis} run={run} withUnit={withUnit} nameOf={nameOf} />
      )}
      {result.status === "infeasible" && !result.diagnosis && (
        <section className="card">
          <p className="muted">The reason could not be worked out automatically. Check the limits and ingredient list.</p>
        </section>
      )}
    </>
  );
}

interface Helpers {
  run: RunDetail;
  withUnit: (code: string, value: string) => string;
  nameOf: (code: string) => string;
}

function Optimal({ run, money, withUnit, nameOf }: Helpers & { money: (v: string) => string }) {
  const { result } = run;
  const used = result.ingredients.filter((i) => Number(i.quantity_kg) > 0);
  const unused = result.ingredients.length - used.length;
  return (
    <>
      <section className="card" aria-label="Ingredients and cost">
        <h2>Ingredients and cost</h2>
        <ul className="plain-list">
          {used.map((i) => (
            <li key={i.key}>
              <strong>{i.name}</strong>
              <div className="muted">
                {kg(i.quantity_kg)} · {num(i.inclusion_pct, 2)} % · {money(i.cost)}
              </div>
            </li>
          ))}
        </ul>
        {unused > 0 && <p className="muted">{unused} selected ingredient(s) were not needed.</p>}
        {result.total_cost !== null && result.cost_per_kg !== null && result.cost_per_50kg !== null && result.cost_per_100kg !== null && (
          <dl className="facts">
            <dt>Total</dt>
            <dd>{money(result.total_cost)}</dd>
            <dt>Per kg</dt>
            <dd>{money(result.cost_per_kg)}</dd>
            <dt>Per 50 kg bag</dt>
            <dd>{money(result.cost_per_50kg)}</dd>
            <dt>Per 100 kg</dt>
            <dd>{money(result.cost_per_100kg)}</dd>
          </dl>
        )}
      </section>

      <section className="card" aria-label="Nutrient margins">
        <h2>Nutrient margins</h2>
        <p className="muted">
          A limit marked “Binding” is what stops the cost falling further. Relaxing it is the way to make the feed cheaper.
        </p>
        <ul className="plain-list">
          {result.nutrient_margins.map((m) => (
            <li key={m.code}>
              <strong>{nameOf(m.code)}</strong>: {withUnit(m.code, m.value)}
              <div className="muted">
                {m.minimum !== null && m.margin_to_minimum !== null && (
                  <>
                    minimum {withUnit(m.code, m.minimum)} · {withUnit(m.code, m.margin_to_minimum)} above it{" "}
                    {m.minimum_binding && <StatusPill tone="warn">Binding</StatusPill>}
                  </>
                )}
                {m.minimum !== null && m.maximum !== null && " · "}
                {m.maximum !== null && m.margin_to_maximum !== null && (
                  <>
                    maximum {withUnit(m.code, m.maximum)} · {withUnit(m.code, m.margin_to_maximum)} below it{" "}
                    {m.maximum_binding && <StatusPill tone="warn">Binding</StatusPill>}
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>

      {result.ingredient_limits.length > 0 && (
        <section className="card" aria-label="Ingredient limits reached">
          <h2>Ingredient limits reached</h2>
          <ul className="plain-list">
            {result.ingredient_limits.map((l) => (
              <li key={`${l.key}-${l.limit}`}>
                <strong>{l.name}</strong> {LIMIT_TEXT[l.limit]} ({kg(l.quantity_kg)})
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function Missing({ run, nameOf }: { run: RunDetail; nameOf: (code: string) => string }) {
  return (
    <section className="card" aria-label="Missing data">
      <h2>Missing data</h2>
      <p className="muted">Nothing was assumed. Add these values or remove the ingredient, then run again.</p>
      <ul className="plain-list">
        {run.result.missing.map((m) => (
          <li key={`${m.ingredient_key}-${m.item}`}>
            <strong>{m.ingredient_name}</strong>: no {m.item === "price" ? "price" : `value for ${nameOf(m.item)}`}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Diagnosed({ diagnosis, run, withUnit, nameOf }: Omit<Helpers, "run"> & { diagnosis: Diagnosis; run: RunDetail }) {
  const batch = run.batch_size_kg;
  const describe = (c: Diagnosis["conflict"][number]["limit"]) => {
    const value = c.nutrient_code ? withUnit(c.nutrient_code, c.value) : kg(c.value);
    switch (c.kind) {
      case "nutrient_minimum":
        return `the minimum ${nameOf(c.nutrient_code ?? "")} (${value})`;
      case "nutrient_maximum":
        return `the maximum ${nameOf(c.nutrient_code ?? "")} (${value})`;
      case "minimum_inclusion":
        return `the minimum inclusion of ${c.ingredient_name} (${value})`;
      case "maximum_inclusion":
        return `the maximum inclusion of ${c.ingredient_name} (${value})`;
      default:
        return `the available quantity of ${c.ingredient_name} (${value})`;
    }
  };
  const unreachable = diagnosis.nutrient_reach.filter((r) => r.minimum_unreachable || r.maximum_unreachable);
  return (
    <section className="card" aria-label="Why no mix exists">
      <h2>Why no mix exists</h2>
      {diagnosis.batch_problem === "minimums_exceed_batch" && (
        <p>
          The minimum inclusions add up to {kg(diagnosis.total_minimum_kg)}, which is more than the {kg(batch)} batch.
        </p>
      )}
      {diagnosis.batch_problem === "cannot_fill_batch" && (
        <p>
          The most these ingredients can supply is {kg(diagnosis.total_maximum_kg)}, which is less than the {kg(batch)} batch.
        </p>
      )}
      {unreachable.length > 0 && (
        <ul className="plain-list" aria-label="Limits out of reach">
          {unreachable.map((r) => (
            <li key={r.code}>
              <strong>{nameOf(r.code)}</strong>
              {r.minimum_unreachable && r.minimum !== null && (
                <div>
                  The minimum of {withUnit(r.code, r.minimum)} cannot be reached. The most these ingredients can give is{" "}
                  {withUnit(r.code, r.attainable_maximum)}.
                </div>
              )}
              {r.maximum_unreachable && r.maximum !== null && (
                <div>
                  The maximum of {withUnit(r.code, r.maximum)} cannot be met. The least these ingredients can give is{" "}
                  {withUnit(r.code, r.attainable_minimum)}.
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {diagnosis.conflict.length > 0 && (
        <>
          <p>These limits cannot all be met together. Other limits may also be involved.</p>
          <ul className="plain-list" aria-label="Conflicting limits">
            {diagnosis.conflict.map((c, i) => (
              <li key={i}>
                {describe(c.limit)}
                <div className="muted">
                  {c.relaxed_to === null
                    ? "Changing this alone is not enough."
                    : `Changing it to ${c.limit.nutrient_code ? withUnit(c.limit.nutrient_code, c.relaxed_to) : kg(c.relaxed_to)} would allow a mix, with every other limit unchanged.`}
                </div>
              </li>
            ))}
          </ul>
          {diagnosis.conflict.some((c) => c.relaxed_to !== null) && (
            <p className="muted">
              These values are the exact limits. Quantities are made in whole grams, so a mix may
              need a little more room than shown.
            </p>
          )}
        </>
      )}
    </section>
  );
}
