import { useState } from "react";
import { ingredientApi } from "../../api/endpoints";
import { CheckField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import { formatMoney } from "../../utils/format";

const pct = (n: number) => new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(n);

/** Current prices side by side. Ranking, differences and totals all come from the server.
 * `prices` is the panel's price list; a new list (after an add, fix or delete) refreshes this. */
export function SupplierComparison(props: { ingredientId: number; prices: unknown }) {
  // null = use the application's transport setting until the user chooses.
  const [transport, setTransport] = useState<boolean | null>(null);
  const [quantity, setQuantity] = useState("");
  const q = quantity.trim();
  const quantityOk = q === "" || Number(q) > 0;
  const result = useApi(
    () =>
      ingredientApi.compare(props.ingredientId, {
        include_transport: transport ?? undefined,
        quantity_kg: q !== "" && quantityOk ? q : undefined,
      }),
    [props.ingredientId, transport, q, quantityOk, props.prices],
  );
  const data = result.data;
  const minor = 2;
  const money = (v: string) => (data ? formatMoney(v, data.currency_code, minor) : v);

  return (
    <section className="card" aria-labelledby="comparison-heading">
      <h2 id="comparison-heading">Compare suppliers</h2>
      <p className="muted">Prices in effect today, in one currency. Nothing is converted.</p>
      <CheckField
        label="Include transport in the comparison"
        checked={transport ?? data?.include_transport ?? false}
        onChange={setTransport}
      />
      <TextField label="Quantity to buy (kg), optional" value={quantity} onChange={setQuantity} inputMode="decimal" />
      {!quantityOk && (
        <div role="alert" className="alert">
          Enter a quantity above zero, or leave it blank.
        </div>
      )}
      <FormError error={result.error} />
      {data && data.rows.length === 0 && <p className="muted">No supplier has a price in effect today.</p>}
      {data?.notes.map((n) => (
        <p key={n} className="muted">
          {n}
        </p>
      ))}
      <ul className="plain-list">
        {data?.rows.map((r) => (
          <li key={r.price_id}>
            <strong>{r.supplier.name}</strong>{" "}
            {r.rank === null ? (
              <StatusPill tone="warn">Not ranked</StatusPill>
            ) : (
              <StatusPill tone={r.rank === 1 ? "ok" : "muted"}>{r.rank === 1 ? "Cheapest" : `Rank ${r.rank}`}</StatusPill>
            )}
            <div>
              {money(r.comparison_price_per_kg)} per kg
              {r.difference_per_kg !== null && r.rank !== 1 && r.difference_pct !== null
                ? ` · ${money(r.difference_per_kg)} (${pct(r.difference_pct)}%) more than the cheapest`
                : ""}
              {r.total_cost !== null ? ` · total ${money(r.total_cost)}` : ""}
            </div>
            <div className="muted">
              Price {money(r.price_per_kg)} + transport {money(r.transport_cost_per_kg)} ({pct(r.transport_share_pct)}% of
              delivered price) · {r.availability_status}
              {r.min_order_kg !== null ? ` · min order ${r.min_order_kg} kg` : ""}
              {r.available_quantity_kg !== null ? ` · ${r.available_quantity_kg} kg available` : ""}
              {r.supplier.phone ? ` · ${r.supplier.phone}` : ""}
            </div>
            {r.issues.map((i) => (
              <div key={i.code} className={i.blocking ? "alert" : "muted"}>
                {i.message}
              </div>
            ))}
          </li>
        ))}
      </ul>
    </section>
  );
}
