import { useState } from "react";
import { ApiError } from "../../api/client";
import { ingredientApi, priceApi, referenceApi, supplierApi } from "../../api/endpoints";
import { ConfirmAction } from "../../components/ConfirmAction";
import { CheckField, SelectField, TextAreaField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { Availability, Price } from "../../types/api";
import { formatMoney, todayLocal } from "../../utils/format";
import { SupplierComparison } from "./SupplierComparison";
import { Can } from "../../components/Can";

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
        options={AVAILABILITY_OPTIONS}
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

const AVAILABILITY_OPTIONS = [
  { value: "available", label: "Available" },
  { value: "limited", label: "Limited" },
  { value: "unavailable", label: "Unavailable" },
];

/** Corrects a mistake in one record. A real price change is a new record (PriceForm). */
function CorrectionForm({ row, onDone, onCancel }: { row: Price; onDone: () => void; onCancel: () => void }) {
  const [price, setPrice] = useState(String(Number(row.price_per_kg)));
  const [transport, setTransport] = useState(String(Number(row.transport_cost_per_kg)));
  const [minOrder, setMinOrder] = useState(row.min_order_kg === null ? "" : String(row.min_order_kg));
  const [quantity, setQuantity] = useState(row.available_quantity_kg === null ? "" : String(row.available_quantity_kg));
  const [availability, setAvailability] = useState<Availability>(row.availability_status);
  const [notes, setNotes] = useState(row.notes ?? "");
  const [error, setError] = useState<ApiError | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLocalError(null);
    if (!(Number(price) > 0)) return setLocalError("Enter a price above zero.");
    try {
      await priceApi.update(row.id, {
        price_per_kg: price.trim(),
        transport_cost_per_kg: transport.trim() || "0",
        min_order_kg: minOrder.trim() || null,
        available_quantity_kg: quantity.trim() || null,
        availability_status: availability,
        notes: notes.trim() || null,
      });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err : null);
    }
  }

  return (
    <form className="form card inset" onSubmit={submit} aria-label="Correct price">
      <p className="muted">
        Use this to fix a typing mistake. If the price has really changed, use “Add / update price” so the old one is
        kept.
      </p>
      <TextField label="Price per kg" required value={price} onChange={setPrice} inputMode="decimal" />
      <TextField label="Transport cost per kg" value={transport} onChange={setTransport} inputMode="decimal" />
      <TextField label="Minimum order (kg)" value={minOrder} onChange={setMinOrder} inputMode="decimal" />
      <TextField label="Quantity available (kg)" value={quantity} onChange={setQuantity} inputMode="decimal" />
      <SelectField label="Availability" value={availability} onChange={(v) => setAvailability(v as Availability)} options={AVAILABILITY_OPTIONS} />
      <TextAreaField label="Notes" value={notes} onChange={setNotes} />
      {localError && (
        <div role="alert" className="alert">
          {localError}
        </div>
      )}
      <FormError error={error} />
      <div className="row">
        <button className="btn btn-primary" type="submit">
          Save correction
        </button>
        <button className="btn" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

type Period = "current" | "upcoming" | "past";
const PERIOD = {
  current: { text: "Current", tone: "ok" },
  upcoming: { text: "Upcoming", tone: "warn" },
  past: { text: "Past", tone: "muted" },
} as const;

/** By date, not by whether the record is open: an open record can start in the future. */
function periodOf(p: Price, today: string): Period {
  if (p.effective_from > today) return "upcoming";
  return p.effective_to !== null && p.effective_to < today ? "past" : "current";
}

/** Price change against the same supplier's previous record in the same currency. */
function changeFrom(p: Price, all: Price[]): string | null {
  const earlier = all
    .filter((o) => o.supplier.id === p.supplier.id && o.currency_code === p.currency_code && o.effective_from < p.effective_from)
    .sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0];
  if (!earlier) return null;
  const pct = (Number(p.price_per_kg) / Number(earlier.price_per_kg) - 1) * 100;
  const size = new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(Math.abs(pct));
  if (size === "0") return Number(p.price_per_kg) === Number(earlier.price_per_kg) ? "same price as before" : "under 0.1% change";
  return `${pct > 0 ? "up" : "down"} ${size}%`;
}

export function PricePanel(props: { ingredientId: number; active: boolean }) {
  const [history, setHistory] = useState(false);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  // Always the full history: which price is in effect today, and each change, depend on it.
  const prices = useApi(() => ingredientApi.prices(props.ingredientId, true), [props.ingredientId]);
  const currencies = useApi(referenceApi.currencies);
  const minor = (code: string) => currencies.data?.find((c) => c.code === code)?.minor_units ?? 2;
  const today = todayLocal();
  const all = prices.data ?? [];
  const shown = all
    .filter((p) => history || periodOf(p, today) !== "past")
    .sort((a, b) => a.supplier.name.localeCompare(b.supplier.name) || b.effective_from.localeCompare(a.effective_from));

  return (
    <>
    <section className="card" aria-labelledby="prices-heading">
      <div className="card-head">
        <h2 id="prices-heading">Supplier prices</h2>
        {props.active && (
          <Can>
            <button className="btn btn-primary" type="button" onClick={() => setAdding(true)}>
              Add / update price
            </button>
          </Can>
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
      {prices.data && all.length === 0 && <p className="muted">No prices recorded yet.</p>}
      {all.length > 0 && shown.length === 0 && <p className="muted">No current price. Show price history to see past ones.</p>}
      <ul className="plain-list">
        {shown.map((p) => {
          const period = PERIOD[periodOf(p, today)];
          const change = changeFrom(p, all);
          return (
            <li key={p.id}>
              <strong>{formatMoney(p.price_per_kg, p.currency_code, minor(p.currency_code))}</strong> per kg ·{" "}
              {p.supplier.name} <StatusPill tone={period.tone}>{period.text}</StatusPill>
              <div className="muted">
                From {p.effective_from}
                {p.effective_to ? ` to ${p.effective_to}` : ""}
                {change ? ` · ${change}` : ""} · transport{" "}
                {formatMoney(p.transport_cost_per_kg, p.currency_code, minor(p.currency_code))}/kg · {p.availability_status}
                {p.min_order_kg !== null ? ` · min order ${p.min_order_kg} kg` : ""}
                {p.available_quantity_kg !== null ? ` · ${p.available_quantity_kg} kg available` : ""}
              </div>
              {editing === p.id ? (
                <CorrectionForm
                  row={p}
                  onCancel={() => setEditing(null)}
                  onDone={() => {
                    setEditing(null);
                    prices.reload();
                  }}
                />
              ) : (
                <Can>
                <div className="row">
                  <button type="button" className="btn" onClick={() => setEditing(p.id)}>
                    Fix mistake
                  </button>
                  <ConfirmAction
                    label="Delete"
                    danger
                    prompt={
                      p.effective_to === null
                        ? "Delete this price record? The price it replaced, if any, becomes current again."
                        : "Delete this past price record?"
                    }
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
                </div>
                </Can>
              )}
            </li>
          );
        })}
      </ul>
    </section>
    {all.length > 0 && <SupplierComparison ingredientId={props.ingredientId} prices={prices.data} />}
    </>
  );
}
