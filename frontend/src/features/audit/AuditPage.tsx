import { useState } from "react";
import { auditApi, userApi } from "../../api/endpoints";
import { SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { Pagination } from "../../components/Pagination";
import { useApi } from "../../hooks/useApi";
import { formatDateTime } from "../../utils/format";
import { EVENT_LABELS, describeEvent, eventLabel } from "./describe";

const PAGE_SIZE = 50;

export function AuditPage() {
  const [userId, setUserId] = useState("");
  const [event, setEvent] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const people = useApi(() => userApi.list({ status: "all", page_size: 200 }), []);
  const list = useApi(
    () => auditApi.list({ user_id: userId, event, date_from: from, date_to: to, page, page_size: PAGE_SIZE }),
    [userId, event, from, to, page],
  );
  const reset = (set: (v: string) => void) => (v: string) => {
    set(v);
    setPage(1);
  };

  return (
    <>
      <h1>Audit trail</h1>
      <p className="muted">Who did what, newest first. Nothing here can be changed or deleted.</p>
      <section className="card">
        <div className="filters">
          <SelectField
            label="Person"
            value={userId}
            placeholder="Everyone"
            onChange={reset(setUserId)}
            options={(people.data?.items ?? []).map((u) => ({ value: String(u.id), label: `${u.display_name} (${u.username})` }))}
          />
          <SelectField
            label="Event"
            value={event}
            placeholder="All events"
            onChange={reset(setEvent)}
            options={Object.entries(EVENT_LABELS).map(([value, label]) => ({ value, label }))}
          />
          <TextField label="From" type="date" value={from} onChange={reset(setFrom)} hint="UTC day, included" />
          <TextField label="To" type="date" value={to} onChange={reset(setTo)} hint="UTC day, included" />
        </div>
      </section>

      {list.error && <FormError error={list.error} />}
      {list.data && (
        <section className="card" aria-label="Events">
          {list.data.items.length === 0 ? (
            <p className="muted">No events match.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Person</th>
                  <th>Event</th>
                  <th>Details</th>
                  <th>Address</th>
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((e) => (
                  <tr key={e.id}>
                    <td data-label="When">{formatDateTime(e.created_at)}</td>
                    <td data-label="Person">{e.username ?? "—"}</td>
                    <td data-label="Event">{eventLabel(e.event)}</td>
                    <td data-label="Details">{describeEvent(e) || "—"}</td>
                    <td data-label="Address">{e.ip_address ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={setPage} />
        </section>
      )}
    </>
  );
}
