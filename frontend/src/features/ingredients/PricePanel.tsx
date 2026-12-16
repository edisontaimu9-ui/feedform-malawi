import { useState } from "react";
import { ApiError } from "../../api/client";
import { ingredientApi, priceApi, referenceApi, supplierApi } from "../../api/endpoints";
import { ConfirmAction } from "../../components/ConfirmAction";
import { CheckField, SelectField, TextAreaField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { Availability } from "../../types/api";
import { formatMoney, todayLocal } from "../../utils/format";

function PriceForm(props: { ingredientId: number; onDone: () => void; onCancel: () => void }) {
  const suppliers = useApi(() => supplierApi.list({ status: "active", page_size: 200 }));
  const currencies = useApi(referenceApi.currencies);
  const [supplierId, setSupplierId] = useState("");
  const [price, setPrice] = useState("");
  const [currency, setCurrency] = useState("");
  const [transport, setTransport] = useState("");
  const [minOrder, setMinOrder] = useState("");
  const [quantity, setQuantity] = useState("");
  const [availability, setAvailability] = useState<Availability>("available");
  const [from, setFrom] = useState(todayLocal());
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLocalError(null);
    if (!supplierId) return setLocalError("Choose a supplier. Add one on the Suppliers page if needed.");
    if (!(Number(price) > 0)) return setLocalError("Enter a price above zero.");
    try {
      await ingredientApi.addPrice(props.ingredientId, {
        supplier_id: Number(supplierId),
        price_per_kg: price.trim(),
        currency_code: currency || undefined,
        transport_cost_per_kg: transport.trim() || undefined,
        min_order_kg: minOrder.trim() ? Number(minOrder) : null,
        available_quantity_kg: quantity.trim() ? Number(quantity) : null,
        availability_status: availability,
        effective_from: from,
        notes: notes.trim() || null,
      });
      props.onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err : null);
    }
  }

  return (
    <form className="form card inset" onSubmit={submit} aria-label="Price">
      <SelectField
        label="Supplier"
        required
        value={supplierId}
        placeholder="Select a supplier"
        onChange={setSupplierId}
        options={(suppliers.data?.items ?? []).map((s) => ({ value: String(s.id), label: s.name }))}
      />
      <TextField label="Price per kg" required value={price} onChange={setPrice} inputMode="decimal" />
      <SelectField
        label="Currency"
        value={currency}
        placeholder="Default currency"
        onChange={setCurrency}
        options={(currencies.data ?? []).map((c) => ({ value: c.code, label: `${c.code} — ${c.name}` }))}
      />
      <TextField label="Transport cost per kg" value={transport} onChange={setTransport} inputMode="decimal" hint="Leave blank for none." />
      <TextField label="Minimum order (kg)" value={minOrder} onChange={setMinOrder} inputMode="decimal" />
      <TextField label="Quantity available (kg)" value={quantity} onChange={setQuantity} inputMode="decimal" />
      <SelectField
        label="Availability"
        value={availability}
        onChange={(v) => setAvailability(v as Availability)}
        options={[
          { value: "available", label: "Available" },
          { value: "limited", label: "Limited" },
          { value: "unavailable", label: "Unavailable" },
        ]}
      />
      <TextField label="Price effective from" type="date" required value={from} onChange={setFrom} />
      <TextAreaField label="Notes" value={notes} onChange={setNotes} />
      <p className="muted">
        If this supplier already has a price for this ingredient, the old price is closed the day before and kept in
        the history.
      </p>
      {localError && (
        <div role="alert" className="alert">
          {localError}
        </div>
      )}
      <FormError error={error} />
      <div className="row">
        <button className="btn btn-primary" type="submit">
          Save price
        </button>
        <button className="btn" type="button" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export function PricePanel(props: { ingredientId: number; active: boolean }) {
  const [history, setHistory] = useState(false);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const prices = useApi(() => ingredientApi.prices(props.ingredientId, history), [props.ingredientId, history]);
  const currencies = useApi(referenceApi.currencies);
  const minor = (code: string) => currencies.data?.find((c) => c.code === code)?.minor_units ?? 2;

  return (
    <section className="card" aria-labelledby="prices-heading">
      <div className="card-head">
        <h2 id="prices-heading">Supplier prices</h2>
        {props.active && (
          <button className="btn btn-primary" type="button" onClick={() => setAdding(true)}>
            Add / update price
          </button>
        )}
      </div>
      {adding && (
        <PriceForm
          ingredientId={props.ingredientId}
          onCancel={() => setAdding(false)}
          onDone={() => {
            setAdding(false);
            prices.reload();
          }}
        />
      )}
      <CheckField label="Show price history" checked={history} onChange={setHistory} />
      <FormError error={error} />
      <FormError error={prices.error} />
      {prices.data && prices.data.length === 0 && <p className="muted">No prices recorded yet.</p>}
      <ul className="plain-list">
        {prices.data?.map((p) => (
          <li key={p.id}>
            <strong>{formatMoney(p.price_per_kg, p.currency_code, minor(p.currency_code))}</strong> per kg ·{" "}
            {p.supplier.name} {p.effective_to === null ? <StatusPill tone="ok">Current</StatusPill> : <StatusPill tone="muted">Past</StatusPill>}
            <div className="muted">
              From {p.effective_from}
              {p.effective_to ? ` to ${p.effective_to}` : ""} · transport{" "}
              {formatMoney(p.transport_cost_per_kg, p.currency_code, minor(p.currency_code))}/kg · {p.availability_status}
              {p.min_order_kg !== null ? ` · min order ${p.min_order_kg} kg` : ""}
            </div>
            <ConfirmAction
              label="Delete"
              danger
              prompt="Delete this price record?"
              onConfirm={async () => {
                setError(null);
                try {
                  await priceApi.remove(p.id);
                  prices.reload();
                } catch (err) {
                  setError(err instanceof ApiError ? err : null);
                }
              }}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}
