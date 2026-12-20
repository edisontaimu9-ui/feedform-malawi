import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { ingredientApi, referenceApi } from "../../api/endpoints";
import { ConfirmAction } from "../../components/ConfirmAction";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import { IngredientForm } from "./IngredientForm";
import { NutrientTable } from "./NutrientTable";
import { PricePanel } from "./PricePanel";
import { Can } from "../../components/Can";

export function IngredientPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const detail = useApi(() => ingredientApi.get(id), [id]);
  const categories = useApi(referenceApi.categories);
  const nutrients = useApi(referenceApi.nutrients);

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      detail.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err : null);
    }
  }

  if (detail.loading && !detail.data) return <p role="status">Loading…</p>;
  if (detail.error) {
    return (
      <>
        <FormError error={detail.error} />
        <p>
          <Link to="/ingredients">Back to ingredients</Link>
        </p>
      </>
    );
  }
  const d = detail.data;
  if (!d) return null;

  return (
    <>
      <p>
        <Link to="/ingredients">← Ingredients</Link>
      </p>
      <div className="page-head">
        <h1>
          {d.name} {!d.is_active && <StatusPill tone="muted">Inactive</StatusPill>}
        </h1>
      </div>

      <section className="card" aria-labelledby="overview-heading">
        <div className="card-head">
          <h2 id="overview-heading">Overview</h2>
          {!editing && (
            <Can>
              <button className="btn" type="button" onClick={() => setEditing(true)}>
                Edit
              </button>
            </Can>
          )}
        </div>
        {editing ? (
          <IngredientForm
            initial={d}
            categories={categories.data ?? []}
            submitLabel="Save changes"
            onCancel={() => setEditing(false)}
            onSubmit={async (data) => {
              await ingredientApi.update(d.id, data);
              setEditing(false);
              detail.reload();
            }}
          />
        ) : (
          <dl className="facts">
            <dt>Category</dt>
            <dd>{d.category.name}</dd>
            <dt>Availability</dt>
            <dd>{d.availability_status}</dd>
            <dt>Minimum inclusion</dt>
            <dd>{d.default_min_inclusion_pct === null ? <span className="muted">Not set</span> : `${d.default_min_inclusion_pct}%`}</dd>
            <dt>Maximum inclusion</dt>
            <dd>
              {d.default_max_inclusion_pct === null ? (
                <span className="muted">Not set — no limit has been recorded</span>
              ) : (
                `${d.default_max_inclusion_pct}%`
              )}
            </dd>
            {d.max_inclusion_rationale && (
              <>
                <dt>Reason for maximum</dt>
                <dd>{d.max_inclusion_rationale}</dd>
              </>
            )}
            {d.description && (
              <>
                <dt>Description</dt>
                <dd>{d.description}</dd>
              </>
            )}
            {d.quality_notes && (
              <>
                <dt>Quality notes</dt>
                <dd>{d.quality_notes}</dd>
              </>
            )}
          </dl>
        )}
      </section>

      <NutrientTable detail={d} allNutrients={nutrients.data ?? []} onChanged={detail.reload} />
      <PricePanel ingredientId={d.id} active={d.is_active} />

      <Can>
      <section className="card" aria-labelledby="manage-heading">
        <h2 id="manage-heading">Manage</h2>
        <FormError error={error} />
        <div className="row">
          {d.is_active ? (
            <ConfirmAction
              label="Deactivate"
              prompt="Deactivate this ingredient? It is hidden from new formulations but its data is kept."
              confirmLabel="Deactivate"
              onConfirm={() => run(() => ingredientApi.deactivate(d.id))}
            />
          ) : (
            <button className="btn" type="button" onClick={() => run(() => ingredientApi.reactivate(d.id))}>
              Reactivate
            </button>
          )}
          <ConfirmAction
            label="Delete permanently"
            danger
            typeToConfirm={d.name}
            prompt="This permanently deletes the ingredient with all its nutrient values and prices. It is blocked if the ingredient is used elsewhere. Deactivating is usually better."
            confirmLabel="Delete permanently"
            onConfirm={async () => {
              setError(null);
              try {
                await ingredientApi.remove(d.id);
                navigate("/ingredients");
              } catch (err) {
                setError(err instanceof ApiError ? err : null);
              }
            }}
          />
        </div>
      </section>
      </Can>
    </>
  );
}
