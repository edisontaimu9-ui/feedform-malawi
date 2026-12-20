import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { referenceApi, sourceApi, specificationApi } from "../../api/endpoints";
import { ConfirmAction } from "../../components/ConfirmAction";
import { SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { Pagination } from "../../components/Pagination";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import { basisLabel } from "../../utils/format";
import { SpecificationEditor, STATUS_TONE } from "./SpecificationEditor";
import { Can } from "../../components/Can";
import { useCanChange } from "../../auth/AuthContext";

const PAGE_SIZE = 25;
const toError = (err: unknown) => (err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));

function NewSpecification(props: { onCreated: (id: number) => void; onCancel: () => void }) {
  const stages = useApi(referenceApi.feedingStages);
  const sources = useApi(() => sourceApi.list({ page_size: 200 }));
  const [name, setName] = useState("");
  const [version, setVersion] = useState("1");
  const [stage, setStage] = useState("");
  const [breed, setBreed] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [year, setYear] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const noSources = sources.data !== null && sources.data.items.length === 0;

  return (
    <section className="card">
      <h2>New specification</h2>
      <p className="muted">
        Every specification needs a documented source.
        {noSources && (
          <>
            {" "}
            There are no sources yet: <Link to="/data-sources">add a data source</Link> first.
          </>
        )}
      </p>
      <form
        className="form"
        aria-label="New specification"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            const created = await specificationApi.create({
              name: name.trim(),
              version: version.trim() || "1",
              feeding_stage_code: stage,
              breed_or_strain: breed.trim() || null,
              data_source_id: Number(sourceId),
              publication_year: year.trim() ? Number(year) : null,
              notes: null,
            });
            props.onCreated(created.id);
          } catch (err) {
            setError(toError(err));
          }
        }}
      >
        <TextField label="Name" required maxLength={150} value={name} onChange={setName} />
        <TextField label="Version" required maxLength={40} value={version} onChange={setVersion} />
        <SelectField
          label="Feeding stage"
          required
          placeholder="Select a stage"
          value={stage}
          onChange={setStage}
          options={(stages.data ?? []).map((s) => ({ value: s.code, label: s.name }))}
        />
        <TextField label="Breed or strain" maxLength={150} value={breed} onChange={setBreed} />
        <SelectField
          label="Source"
          required
          placeholder="Select a source"
          value={sourceId}
          onChange={setSourceId}
          options={(sources.data?.items ?? []).map((s) => ({
            value: String(s.id),
            label: `${s.title}${s.publication_year ? ` (${s.publication_year})` : ""}`,
          }))}
        />
        <TextField label="Publication year" inputMode="numeric" value={year} onChange={setYear} />
        <FormError error={error} />
        <div className="row">
          <button className="btn btn-primary" type="submit" disabled={!stage || !sourceId}>
            Create specification
          </button>
          <button className="btn" type="button" onClick={props.onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </section>
  );
}

export function SpecificationsPage() {
  const canChange = useCanChange();
  const [stage, setStage] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const stages = useApi(referenceApi.feedingStages);
  const list = useApi(
    () => specificationApi.list({ feeding_stage: stage, status, page, page_size: PAGE_SIZE }),
    [stage, status, page],
  );

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      list.reload();
    } catch (err) {
      setError(toError(err));
    }
  }

  return (
    <>
      <h1>Specifications</h1>
      <p className="muted">
        What a feed should contain for each broiler stage. Nothing is built in: enter the requirements from your own
        reference and record where they came from.
      </p>
      <section className="card">
        <div className="filters">
          <SelectField
            label="Feeding stage"
            placeholder="All stages"
            value={stage}
            onChange={(v) => {
              setStage(v);
              setPage(1);
            }}
            options={(stages.data ?? []).map((s) => ({ value: s.code, label: s.name }))}
          />
          <SelectField
            label="Status"
            placeholder="All statuses"
            value={status}
            onChange={(v) => {
              setStatus(v);
              setPage(1);
            }}
            options={[
              { value: "draft", label: "Draft" },
              { value: "approved", label: "Approved" },
              { value: "archived", label: "Archived" },
            ]}
          />
        </div>
        <Can>
          <button className="btn btn-primary" type="button" onClick={() => setCreating(true)}>
            New specification
          </button>
        </Can>
      </section>

      {creating && (
        <NewSpecification
          onCancel={() => setCreating(false)}
          onCreated={(id) => {
            setCreating(false);
            setOpenId(id);
            list.reload();
          }}
        />
      )}
      {openId !== null && <SpecificationEditor id={openId} onClose={() => setOpenId(null)} onChanged={list.reload} />}

      <FormError error={error ?? list.error} />
      {list.data && (
        <section className="card">
          {list.data.items.length === 0 ? (
            <p className="muted">No specifications yet.</p>
          ) : (
            <ul className="plain-list">
              {list.data.items.map((s) => (
                <li key={s.id}>
                  <strong>{s.name}</strong> <span className="muted">version {s.version}</span>{" "}
                  <StatusPill tone={STATUS_TONE[s.status]}>{s.status}</StatusPill>{" "}
                  {s.is_user_edited && <StatusPill tone="warn">Edited by you</StatusPill>}
                  <div className="muted">
                    {[s.feeding_stage.name, s.breed_or_strain, `${s.requirement_count} requirements`]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                  <div className="muted">
                    Source: {s.source.title}
                    {s.source.publication_year ? ` (${s.source.publication_year})` : ""}
                    {s.source.source_type === "user_estimate" ? " · user estimate" : ""}
                    {s.digestible_basis ? ` · ${basisLabel(s.digestible_basis)}` : ""}
                  </div>
                  <div className="row">
                    <button className="btn" type="button" aria-label={`Open ${s.name}`} onClick={() => setOpenId(s.id)}>
                      {canChange ? "Open" : "View"}
                    </button>
                    <Can>
                    <button
                      className="btn"
                      type="button"
                      aria-label={`Copy ${s.name}`}
                      onClick={() =>
                        run(async () => {
                          const copy = await specificationApi.copy(s.id, { name: `${s.name} (copy)`, version: s.version });
                          setOpenId(copy.id);
                        })
                      }
                    >
                      Copy
                    </button>
                    </Can>
                    <Can>
                    <ConfirmAction
                      label="Delete"
                      confirmLabel="Delete"
                      danger
                      prompt="Delete this specification? One used by a saved formulation cannot be deleted; archive it instead."
                      onConfirm={() =>
                        run(async () => {
                          await specificationApi.remove(s.id);
                          if (openId === s.id) setOpenId(null);
                        })
                      }
                    />
                    </Can>
                  </div>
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
