import type { ApiError } from "../../api/client";
import { ConfirmAction } from "../../components/ConfirmAction";
import { FormError } from "../../components/FormError";
import type { FormulationSummary } from "../../types/api";
import { formatMoney } from "../../utils/format";
import { Can } from "../../components/Can";

const STATUS: Record<FormulationSummary["adequacy_status"], string> = {
  meets: "Met its targets",
  fails: "Outside targets",
  incomplete_data: "Missing data",
  not_assessed: "No targets",
};

export function SavedList(props: {
  items: FormulationSummary[];
  total: number;
  error: ApiError | null;
  onOpen: (id: number) => void;
  onDelete: (id: number) => Promise<void>;
}) {
  return (
    <section className="card" aria-label="Saved formulations">
      <details>
        <summary>Saved formulations ({props.total})</summary>
        <FormError error={props.error} />
        {props.items.length === 0 && <p className="muted">Nothing saved yet.</p>}
        <ul className="plain-list">
          {props.items.map((f) => (
            <li key={f.id}>
              <strong>{f.name}</strong>
              <div className="muted">
                {f.batch_size_kg.toLocaleString("en-GB")} kg · {STATUS[f.adequacy_status]} ·{" "}
                {f.cost_per_kg === null ? "cost not known" : `${formatMoney(f.cost_per_kg, f.currency)} per kg`} · saved{" "}
                {new Date(f.updated_at).toLocaleDateString("en-GB")}
              </div>
              {f.specification_name && (
                <div className="muted">
                  Specification: {f.specification_name}
                  {f.feeding_stage ? ` · ${f.feeding_stage}` : ""}
                </div>
              )}
              <div className="row">
                <button type="button" className="btn" aria-label={`Open ${f.name}`} onClick={() => props.onOpen(f.id)}>
                  Open
                </button>
                <Can>
                  <ConfirmAction label="Delete" danger prompt={`Delete “${f.name}” permanently?`} confirmLabel="Delete" onConfirm={() => props.onDelete(f.id)} />
                </Can>
              </div>
            </li>
          ))}
        </ul>
        {props.total > props.items.length && <p className="muted">Showing the {props.items.length} most recent.</p>}
      </details>
    </section>
  );
}
