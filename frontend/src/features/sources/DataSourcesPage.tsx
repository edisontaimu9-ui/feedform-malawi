import { useState } from "react";
import { ApiError } from "../../api/client";
import { sourceApi } from "../../api/endpoints";
import { ConfirmAction } from "../../components/ConfirmAction";
import { SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { Pagination } from "../../components/Pagination";
import { useApi } from "../../hooks/useApi";
import type { DataSource } from "../../types/api";
import { SOURCE_TYPE_LABELS } from "../../utils/format";
import { SourceForm } from "./SourceForm";
import { Can } from "../../components/Can";

const PAGE_SIZE = 25;

export function DataSourcesPage() {
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<DataSource | "new" | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const list = useApi(
    () => sourceApi.list({ q, source_type: type, page, page_size: PAGE_SIZE }),
    [q, type, page],
  );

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
      <h1>Data sources</h1>
      <p className="muted">
        Every nutrient value must cite a source. Laboratory reports, published tables, supplier sheets and your own
        estimates are kept apart so they are never mistaken for one another.
      </p>
      <section className="card">
        <div className="filters">
          <TextField label="Search" value={q} onChange={(v) => { setQ(v); setPage(1); }} />
          <SelectField
            label="Type"
            value={type}
            placeholder="All types"
            onChange={(v) => { setType(v); setPage(1); }}
            options={Object.entries(SOURCE_TYPE_LABELS).map(([value, label]) => ({ value, label }))}
          />
        </div>
        <Can>
          <button className="btn btn-primary" type="button" onClick={() => setEditing("new")}>
            Add data source
          </button>
        </Can>
      </section>

      {editing && (
        <section className="card">
          <h2>{editing === "new" ? "New data source" : "Edit data source"}</h2>
          <SourceForm
            initial={editing === "new" ? undefined : editing}
            submitLabel="Save"
            onCancel={() => setEditing(null)}
            onSubmit={async (data) => {
              if (editing === "new") await sourceApi.create(data);
              else await sourceApi.update(editing.id, data);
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
            <p className="muted">No data sources yet.</p>
          ) : (
            <ul className="plain-list">
              {list.data.items.map((s) => (
                <li key={s.id}>
                  <strong>{s.title}</strong>
                  <div className="muted">
                    {SOURCE_TYPE_LABELS[s.source_type]}
                    {s.publisher ? ` · ${s.publisher}` : ""}
                    {s.publication_year ? ` · ${s.publication_year}` : ""}
                    {s.lab_name ? ` · ${s.lab_name}` : ""}
                  </div>
                  <Can>
                  <div className="row">
                    <button className="btn" type="button" onClick={() => setEditing(s)}>
                      Edit
                    </button>
                    <ConfirmAction
                      label="Delete"
                      danger
                      prompt="Delete this data source? This is blocked while any nutrient value uses it."
                      onConfirm={() => run(() => sourceApi.remove(s.id))}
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
