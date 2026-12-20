import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ingredientApi, referenceApi } from "../../api/endpoints";
import { SelectField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { Pagination } from "../../components/Pagination";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import { formatValue } from "../../utils/format";
import { Can } from "../../components/Can";
import { useCanChange } from "../../auth/AuthContext";

const PAGE_SIZE = 25;

export function IngredientsPage() {
  const canChange = useCanChange();
  const [params, setParams] = useSearchParams();
  const get = (k: string, d = "") => params.get(k) ?? d;
  const page = Number(get("page", "1"));
  const [search, setSearch] = useState(get("q"));

  useEffect(() => setSearch(get("q")), [params]); // eslint-disable-line react-hooks/exhaustive-deps

  function set(patch: Record<string, string>) {
    const next = new URLSearchParams(params);
    Object.entries({ page: "1", ...patch }).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    setParams(next);
  }

  const categories = useApi(referenceApi.categories);
  const list = useApi(
    () =>
      ingredientApi.list({
        q: get("q"),
        category_id: get("category"),
        availability_status: get("availability"),
        status: get("status", "active"),
        incomplete: get("incomplete"),
        sort: get("sort", "name"),
        page,
        page_size: PAGE_SIZE,
      }),
    [params.toString()],
  );

  return (
    <>
      <div className="page-head">
        <h1>Ingredients</h1>
        <div className="row">
          <Can>
            <Link className="btn btn-primary" to="/ingredients/new">
              Add ingredient
            </Link>
          </Can>
          <Link className="btn" to="/ingredients/import">
            {canChange ? "Import / export" : "Export"}
          </Link>
        </div>
      </div>

      <section className="card">
        <form
          className="filters"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            set({ q: search.trim() });
          }}
        >
          <label className="field">
            <span className="field-label">Search by name</span>
            <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          <button className="btn" type="submit">
            Search
          </button>
        </form>
        <div className="filters">
          <SelectField
            label="Category"
            value={get("category")}
            placeholder="All categories"
            onChange={(v) => set({ category: v })}
            options={(categories.data ?? []).map((c) => ({ value: String(c.id), label: c.name }))}
          />
          <SelectField
            label="Availability"
            value={get("availability")}
            placeholder="Any"
            onChange={(v) => set({ availability: v })}
            options={[
              { value: "available", label: "Available" },
              { value: "limited", label: "Limited" },
              { value: "unavailable", label: "Unavailable" },
            ]}
          />
          <SelectField
            label="Nutrient data"
            value={get("incomplete")}
            placeholder="Any"
            onChange={(v) => set({ incomplete: v })}
            options={[
              { value: "true", label: "Missing core nutrients" },
              { value: "false", label: "Core nutrients complete" },
            ]}
          />
          <SelectField
            label="Show"
            value={get("status", "active")}
            onChange={(v) => set({ status: v })}
            options={[
              { value: "active", label: "Active" },
              { value: "inactive", label: "Inactive" },
              { value: "all", label: "All" },
            ]}
          />
          <SelectField
            label="Sort"
            value={get("sort", "name")}
            onChange={(v) => set({ sort: v })}
            options={[
              { value: "name", label: "Name A–Z" },
              { value: "-name", label: "Name Z–A" },
              { value: "category", label: "Category" },
              { value: "-updated", label: "Recently updated" },
            ]}
          />
        </div>
      </section>

      {list.loading && <p role="status">Loading…</p>}
      <FormError error={list.error} />
      {list.data && (
        <section className="card">
          {list.data.items.length === 0 ? (
            <p>
              No ingredients found.
              {canChange && (
                <>
                  {" "}
                  <Link to="/ingredients/new">Add one</Link> or <Link to="/ingredients/import">import a CSV file</Link>.
                </>
              )}
            </p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Category</th>
                  <th>Availability</th>
                  <th>Crude protein</th>
                  <th>ME (poultry)</th>
                  <th>Core nutrient data</th>
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((i) => (
                  <tr key={i.id}>
                    <td data-label="Name">
                      <Link to={`/ingredients/${i.id}`}>{i.name}</Link>
                      {!i.is_active && <> <StatusPill tone="muted">Inactive</StatusPill></>}
                    </td>
                    <td data-label="Category">{i.category.name}</td>
                    <td data-label="Availability">{i.availability_status}</td>
                    <td data-label="Crude protein">{i.cp === null ? <span className="muted">Missing</span> : formatValue(i.cp, "pct")}</td>
                    <td data-label="ME (poultry)">
                      {i.me_poultry === null ? <span className="muted">Missing</span> : formatValue(i.me_poultry, "kcal_per_kg")}
                    </td>
                    <td data-label="Core nutrient data">
                      {i.missing_core_count === 0 ? (
                        <StatusPill tone="ok">Complete</StatusPill>
                      ) : (
                        <StatusPill tone="warn">{`${i.missing_core_count} missing`}</StatusPill>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={(p) => set({ page: String(p) })} />
        </section>
      )}
    </>
  );
}
