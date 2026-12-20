import { useState } from "react";
import { ApiError } from "../../api/client";
import { supplierApi } from "../../api/endpoints";
import { ConfirmAction } from "../../components/ConfirmAction";
import { SelectField, TextAreaField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { Pagination } from "../../components/Pagination";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { Supplier, SupplierInput } from "../../types/api";
import { Can } from "../../components/Can";

const PAGE_SIZE = 25;
const clean = (s: string): string | null => (s.trim() === "" ? null : s.trim());

function SupplierForm(props: {
  initial?: Supplier;
  onSubmit: (d: SupplierInput) => Promise<void>;
  onCancel: () => void;
}) {
  const i = props.initial;
  const [name, setName] = useState(i?.name ?? "");
  const [contact, setContact] = useState(i?.contact_person ?? "");
  const [phone, setPhone] = useState(i?.phone ?? "");
  const [email, setEmail] = useState(i?.email ?? "");
  const [district, setDistrict] = useState(i?.district ?? "");
  const [address, setAddress] = useState(i?.address ?? "");
  const [notes, setNotes] = useState(i?.notes ?? "");
  const [error, setError] = useState<ApiError | null>(null);

  return (
    <form
      className="form"
      aria-label="Supplier"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        try {
          await props.onSubmit({
            name: name.trim(),
            contact_person: clean(contact),
            phone: clean(phone),
            email: clean(email),
            district: clean(district),
            address: clean(address),
            notes: clean(notes),
          });
        } catch (err) {
          setError(err instanceof ApiError ? err : null);
        }
      }}
    >
      <TextField label="Supplier name" required value={name} onChange={setName} />
      <TextField label="Contact person" value={contact} onChange={setContact} />
      <TextField label="Phone" value={phone} onChange={setPhone} inputMode="tel" />
      <TextField label="Email" value={email} onChange={setEmail} inputMode="email" />
      <TextField label="District" value={district} onChange={setDistrict} />
      <TextAreaField label="Address" value={address} onChange={setAddress} />
      <TextAreaField label="Notes" value={notes} onChange={setNotes} />
      <FormError error={error} />
      <div className="row">
        <button className="btn btn-primary" type="submit">
          Save supplier
        </button>
        <button className="btn" type="button" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export function SuppliersPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("active");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Supplier | "new" | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const list = useApi(() => supplierApi.list({ q, status, page, page_size: PAGE_SIZE }), [q, status, page]);

  async function run(action: () => Promise<unknown>) {
    setActionError(null);
    try {
      await action();
      list.reload();
    } catch (err) {
      setActionError(err instanceof ApiError ? err : null);
    }
  }

  return (
    <>
      <h1>Suppliers</h1>
      <section className="card">
        <div className="filters">
          <TextField label="Search" value={q} onChange={(v) => { setQ(v); setPage(1); }} />
          <SelectField
            label="Show"
            value={status}
            onChange={(v) => { setStatus(v); setPage(1); }}
            options={[
              { value: "active", label: "Active" },
              { value: "inactive", label: "Inactive" },
              { value: "all", label: "All" },
            ]}
          />
        </div>
        <Can>
          <button className="btn btn-primary" type="button" onClick={() => setEditing("new")}>
            Add supplier
          </button>
        </Can>
      </section>

      {editing && (
        <section className="card">
          <h2>{editing === "new" ? "New supplier" : "Edit supplier"}</h2>
          <SupplierForm
            initial={editing === "new" ? undefined : editing}
            onCancel={() => setEditing(null)}
            onSubmit={async (data) => {
              if (editing === "new") await supplierApi.create(data);
              else await supplierApi.update(editing.id, data);
              setEditing(null);
              list.reload();
            }}
          />
        </section>
      )}

      <FormError error={actionError} />
      {list.error && <FormError error={list.error} />}
      {list.data && (
        <section className="card">
          {list.data.items.length === 0 ? (
            <p className="muted">No suppliers found.</p>
          ) : (
            <ul className="plain-list">
              {list.data.items.map((s) => (
                <li key={s.id}>
                  <strong>{s.name}</strong> {!s.is_active && <StatusPill tone="muted">Inactive</StatusPill>}
                  <div className="muted">
                    {[s.district, s.phone, s.email].filter(Boolean).join(" · ") || "No contact details"}
                  </div>
                  <Can>
                  <div className="row">
                    <button className="btn" type="button" onClick={() => setEditing(s)}>
                      Edit
                    </button>
                    {s.is_active ? (
                      <button className="btn" type="button" onClick={() => run(() => supplierApi.deactivate(s.id))}>
                        Deactivate
                      </button>
                    ) : (
                      <button className="btn" type="button" onClick={() => run(() => supplierApi.reactivate(s.id))}>
                        Reactivate
                      </button>
                    )}
                    <ConfirmAction
                      label="Delete"
                      danger
                      prompt="Delete this supplier? Suppliers with price records cannot be deleted; deactivate them instead."
                      onConfirm={() => run(() => supplierApi.remove(s.id))}
                    />
                  </div>
                  </Can>
                </li>
              ))}
            </ul>
          )}
          <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={setPage} />
        </section>
      )}
    </>
  );
}
