import { useState } from "react";
import { Link } from "react-router-dom";
import { userApi } from "../../api/endpoints";
import { ROLES, ROLE_LABELS } from "../../auth/roles";
import { SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { Pagination } from "../../components/Pagination";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { UserRecord } from "../../types/api";
import { formatDateTime } from "../../utils/format";
import { AccountRequests } from "./AccountRequests";
import { NewUserForm } from "./NewUserForm";

const PAGE_SIZE = 50;

/** The pills that say what is special about an account (shared with the person's own page). */
export function UserPills({ user }: { user: UserRecord }) {
  return (
    <>
      <StatusPill tone={user.role === "admin" ? "warn" : "muted"}>{ROLE_LABELS[user.role]}</StatusPill>{" "}
      {!user.is_active && <StatusPill tone="bad">Inactive</StatusPill>}{" "}
      {user.is_locked && <StatusPill tone="bad">Locked</StatusPill>}{" "}
      {user.must_change_password && <StatusPill tone="warn">Temporary password</StatusPill>}
    </>
  );
}

export function UsersPage() {
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<UserRecord | null>(null);
  const list = useApi(() => userApi.list({ q, role, status, page, page_size: PAGE_SIZE }), [q, role, status, page]);

  return (
    <>
      <div className="page-head">
        <h1>Users</h1>
        {!creating && (
          <button className="btn btn-primary" type="button" onClick={() => { setCreating(true); setCreated(null); }}>
            New user
          </button>
        )}
      </div>

      {created && (
        <p className="notice" role="status">
          {created.display_name} ({created.username}) was created. Give them their temporary password yourself; they will be
          asked to choose their own.
        </p>
      )}

      {creating && (
        <NewUserForm
          onCancel={() => setCreating(false)}
          onCreated={(user) => {
            setCreating(false);
            setCreated(user);
            list.reload();
          }}
        />
      )}

      <AccountRequests onApproved={list.reload} />

      <section className="card">
        <div className="filters">
          <TextField label="Search" value={q} onChange={(v) => { setQ(v); setPage(1); }} hint="Name or username" />
          <SelectField
            label="Role"
            value={role}
            placeholder="All roles"
            onChange={(v) => { setRole(v); setPage(1); }}
            options={ROLES.map((r) => ({ value: r, label: ROLE_LABELS[r] }))}
          />
          <SelectField
            label="Show"
            value={status}
            onChange={(v) => { setStatus(v); setPage(1); }}
            options={[
              { value: "all", label: "Everyone" },
              { value: "active", label: "Active" },
              { value: "inactive", label: "Inactive" },
            ]}
          />
        </div>
      </section>

      {list.error && <FormError error={list.error} />}
      {list.data && (
        <section className="card" aria-label="Users">
          {list.data.items.length === 0 ? (
            <p className="muted">No users found.</p>
          ) : (
            <ul className="plain-list">
              {list.data.items.map((u) => (
                <li key={u.id}>
                  <Link to={`/users/${u.id}`}>
                    <strong>{u.display_name}</strong>
                  </Link>{" "}
                  <span className="muted">@{u.username}</span>
                  <div>
                    <UserPills user={u} />
                  </div>
                  <div className="muted">Last signed in: {u.last_login_at ? formatDateTime(u.last_login_at) : "never"}</div>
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
