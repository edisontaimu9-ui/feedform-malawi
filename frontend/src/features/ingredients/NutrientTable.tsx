import { useState } from "react";
import { ApiError } from "../../api/client";
import { ingredientApi } from "../../api/endpoints";
import { ConfirmAction } from "../../components/ConfirmAction";
import { FormError } from "../../components/FormError";
import { Provenance } from "../../components/Provenance";
import { StatusPill } from "../../components/StatusPill";
import type { IngredientDetail, Nutrient, NutrientEntry, NutrientValue } from "../../types/api";
import { formatValue } from "../../utils/format";
import { ValueForm } from "./ValueForm";
import { Can } from "../../components/Can";

const CORE_NOTE = "Missing data is never treated as zero.";

function ValueLine(props: {
  v: NutrientValue;
  ingredientId: number;
  run: (a: () => Promise<unknown>) => void;
  onEdit: (v: NutrientValue) => void;
  selected: boolean;
}) {
  const { v } = props;
  return (
    <div className="value-line">
      <div>
        <strong>{formatValue(v.value, v.nutrient.unit)}</strong>{" "}
        {props.selected && <StatusPill tone="ok">Used in calculations</StatusPill>}
      </div>
      <Provenance source={v.data_source} status={v.verification_status} date={v.analysis_date} />
      {v.notes && <div className="muted">{v.notes}</div>}
      <Can>
        <div className="row">
          {!props.selected && (
            <button className="btn" type="button" onClick={() => props.run(() => ingredientApi.selectValue(props.ingredientId, v.id))}>
              Use this value
            </button>
          )}
          <button className="btn" type="button" onClick={() => props.onEdit(v)}>
            Edit
          </button>
          <ConfirmAction
            label="Delete"
            danger
            prompt="Delete this value? This cannot be undone."
            onConfirm={() => props.run(() => ingredientApi.deleteValue(props.ingredientId, v.id))}
          />
        </div>
      </Can>
    </div>
  );
}

export function NutrientTable(props: {
  detail: IngredientDetail;
  allNutrients: Nutrient[];
  onChanged: () => void;
}) {
  const { detail } = props;
  const [form, setForm] = useState<{ code?: string; editing?: NutrientValue } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      props.onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err : null);
    }
  }

  const entryFor = (code?: string): NutrientEntry | undefined =>
    detail.nutrients.find((e) => e.nutrient.code === code);

  return (
    <section className="card" aria-labelledby="nutrients-heading">
      <div className="card-head">
        <h2 id="nutrients-heading">Nutrient values</h2>
        <Can>
          <button className="btn btn-primary" type="button" onClick={() => setForm({})}>
            Add value
          </button>
        </Can>
      </div>
      {!detail.core_complete && (
        <div className="notice" role="status">
          <StatusPill tone="warn">Missing data</StatusPill> {detail.missing_core_nutrients.length} core nutrient(s) have no
          value used in calculations. {CORE_NOTE}
        </div>
      )}
      {form && (
        <ValueForm
          key={form.editing?.id ?? form.code ?? "new"}
          ingredientId={detail.id}
          nutrients={props.allNutrients}
          nutrientCode={form.code}
          editing={form.editing}
          hasSelected={Boolean(entryFor(form.editing?.nutrient.code ?? form.code)?.selected)}
          onCancel={() => setForm(null)}
          onDone={() => {
            setForm(null);
            props.onChanged();
          }}
        />
      )}
      <FormError error={error} />
      <ul className="plain-list">
        {detail.nutrients.map((entry) => (
          <li key={entry.nutrient.code} data-testid={`nutrient-${entry.nutrient.code}`}>
            <div className="card-head">
              <strong>{entry.nutrient.name}</strong>
              <Can>
                <button className="btn" type="button" onClick={() => setForm({ code: entry.nutrient.code })}>
                  Add value
                </button>
              </Can>
            </div>
            {entry.status === "missing" && (
              <div>
                <StatusPill tone="warn">Missing data</StatusPill> <span className="muted">No value recorded.</span>
              </div>
            )}
            {entry.status === "no_selected_value" && (
              <div>
                <StatusPill tone="warn">Missing data</StatusPill>{" "}
                <span className="muted">Values exist but none is selected for calculations.</span>
              </div>
            )}
            {entry.selected && (
              <ValueLine
                v={entry.selected}
                selected
                ingredientId={detail.id}
                run={run}
                onEdit={(v) => setForm({ editing: v })}
              />
            )}
            {entry.alternatives.length > 0 && (
              <details>
                <summary>
                  {entry.alternatives.length} other value{entry.alternatives.length > 1 ? "s" : ""}
                </summary>
                {entry.alternatives.map((v) => (
                  <ValueLine
                    key={v.id}
                    v={v}
                    selected={false}
                    ingredientId={detail.id}
                    run={run}
                    onEdit={(x) => setForm({ editing: x })}
                  />
                ))}
              </details>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
