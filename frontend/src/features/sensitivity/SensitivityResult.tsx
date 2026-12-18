import { StatusPill } from "../../components/StatusPill";
import type { MixComparison, ScenarioOutcome, SensitivityResponse, ShiftStatus } from "../../types/api";
import { formatMoney } from "../../utils/format";
import { STATUS } from "../optimiser/OptimiserResult";

const num = (value: string | number, digits = 2) => new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(Number(value));

const SHIFT_TEXT: Record<ShiftStatus, string> = {
  entered: "now used",
  left: "no longer used",
  changed: "changed",
  unchanged: "unchanged",
};

/** “MWK 12.00 more”, “MWK 3.50 less” or “no change”; the figures are scenario minus base. */
function difference(value: string, currency: string): string {
  const n = Number(value);
  if (n === 0) return "no change";
  return `${formatMoney(String(Math.abs(n)), currency)} ${n > 0 ? "more" : "less"}`;
}

export function SensitivityResult({ data }: { data: SensitivityResponse }) {
  const { base } = data;
  const money = (v: string) => formatMoney(v, data.currency);
  return (
    <>
      <section className="card" aria-label="Analysis summary">
        <h2>Base mix</h2>
        <p>
          <StatusPill tone={STATUS[base.result.status].tone}>{STATUS[base.result.status].text}</StatusPill>
        </p>
        <p>{base.result.message}</p>
        {base.result.cost_per_kg !== null && base.result.cost_per_50kg !== null && base.result.cost_per_100kg !== null && (
          <dl className="facts">
            <dt>Per kg</dt>
            <dd>{money(base.result.cost_per_kg)}</dd>
            <dt>Per 50 kg bag</dt>
            <dd>{money(base.result.cost_per_50kg)}</dd>
            <dt>Per 100 kg</dt>
            <dd>{money(base.result.cost_per_100kg)}</dd>
          </dl>
        )}
        <p className="muted">
          Run {data.run_id} solved again · prices of {data.price_date} · {data.include_transport ? "transport included" : "transport not included"}
          {data.specification ? ` · ${data.specification.name} (version ${data.specification.version})` : ""}
        </p>
        {data.warnings.length > 0 && (
          <ul className="notice" aria-label="Warnings">
            {data.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        )}
        {data.notes.map((n, i) => (
          <p key={i} className="muted">
            {n}
          </p>
        ))}
      </section>

      {data.scenarios.map((s) => (
        <Scenario key={s.name} outcome={s} currency={data.currency} />
      ))}
      <p className="notice">{data.notice}</p>
    </>
  );
}

function Scenario({ outcome, currency }: { outcome: ScenarioOutcome; currency: string }) {
  const { result, comparison } = outcome;
  const status = STATUS[result.status];
  return (
    <section className="card" aria-label={`Result: ${outcome.name}`}>
      <h2>{outcome.name}</h2>
      <ul className="plain-list" aria-label="Changes made">
        {outcome.changes.map((c, i) => (
          <li key={i}>{c}</li>
        ))}
      </ul>
      <p>
        <StatusPill tone={status.tone}>{status.text}</StatusPill>
      </p>
      {outcome.warnings.length > 0 && (
        <ul className="notice" aria-label="Scenario warnings">
          {outcome.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}
      {comparison ? (
        <Comparison comparison={comparison} currency={currency} />
      ) : (
        <>
          <p>{result.message}</p>
          {outcome.not_compared_reason && <p className="muted">Not compared: {outcome.not_compared_reason}</p>}
          {result.diagnosis && result.diagnosis.explanation.length > 0 && (
            <ul className="plain-list" aria-label="Why no mix exists">
              {result.diagnosis.explanation.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

function Comparison({ comparison, currency }: { comparison: MixComparison; currency: string }) {
  const pct = comparison.cost_per_kg_change_pct;
  return (
    <>
      <p>
        <strong>Per kg: {difference(comparison.cost_per_kg_change, currency)}</strong>
        {pct !== null && Number(pct) !== 0 ? ` (${num(pct, 1)}%)` : ""}
      </p>
      <dl className="facts">
        <dt>Per 50 kg bag</dt>
        <dd>{difference(comparison.cost_per_50kg_change, currency)}</dd>
        <dt>Per 100 kg</dt>
        <dd>{difference(comparison.cost_per_100kg_change, currency)}</dd>
        <dt>Whole batch</dt>
        <dd>{difference(comparison.total_cost_change, currency)}</dd>
      </dl>
      <p className="muted">{comparison.mix_changed ? "The mix changed." : "The mix did not change."}</p>
      {comparison.ingredients.some((i) => i.status !== "unchanged") && (
        <div className="matrix-wrap">
          <table className="matrix" aria-label="Ingredient changes">
            <thead>
              <tr>
                <th scope="col">Ingredient</th>
                <th scope="col">Base</th>
                <th scope="col">Scenario</th>
                <th scope="col">Change</th>
              </tr>
            </thead>
            <tbody>
              {comparison.ingredients
                .filter((i) => i.status !== "unchanged")
                .map((i) => (
                  <tr key={i.key}>
                    <th scope="row">{i.name}</th>
                    <td>
                      {num(i.base_kg, 3)} kg
                      <div className="muted">{num(i.base_pct)} %</div>
                    </td>
                    <td>
                      {num(i.scenario_kg, 3)} kg
                      <div className="muted">{num(i.scenario_pct)} %</div>
                    </td>
                    <td>
                      {Number(i.change_kg) > 0 ? "+" : ""}
                      {num(i.change_kg, 3)} kg
                      <div className="muted">{SHIFT_TEXT[i.status]}</div>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
