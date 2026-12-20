import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { userApi } from "../../api/endpoints";
import { useAuth } from "../../auth/AuthContext";
import { ROLES, ROLE_LABELS, ROLE_SUMMARY } from "../../auth/roles";
import { ConfirmAction } from "../../components/ConfirmAction";
import { CheckField, SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { StatusPill } from "../../components/StatusPill";
import { useApi } from "../../hooks/useApi";
import type { Role, UserRecord, UserSession, UserUpdate } from "../../types/api";
import { deviceName } from "../../utils/device";
import { formatDateTime } from "../../utils/format";
import { UserPills } from "./UsersPage";

type Run = (action: () => Promise<unknown>, done?: string) => Promise<boolean>;

function asError(err: unknown): ApiError {
  return err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error");
}

function EditForm(props: { user: UserRecord; isSelf: boolean; run: Run }) {
  const { user } = props;
  const [name, setName] = useState(user.display_name);
  const [role, setRole] = useState<Role>(user.role);
  const changes: UserUpdate = {};
  if (name.trim() !== user.display_name) changes.display_name = name;
  if (role !== user.role) changes.role = role;
  const changed = Object.keys(changes).length > 0;

  function submit(event: FormEvent) {
    event.preventDefault();
    void props.run(() => userApi.update(user.id, changes), "Changes saved.");
  }

  return (
    <form className="form" onSubmit={submit} aria-label="Details">
      <TextField label="Display name" required value={name} onChange={setName} maxLength={100} />
      <p className="muted">
        Username: <strong>{user.username}</strong> (it cannot be changed)
      </p>
      <SelectField
        label="Role"
        value={role}
        onChange={(v) => setRole(v as Role)}
        options={ROLES.map((r) => ({ value: r, label: ROLE_LABELS[r] }))}
        hint={ROLE_SUMMARY[role]}
      />
      {props.isSelf && role !== user.role && (
        <p className="notice">This is your own account. Changing your role takes effect at once and can lock you out of this page.</p>
      )}
      <div className="row">
        <button className="btn btn-primary" type="submit" disabled={!changed || !name.trim()}>
          Save changes
        </button>
      </div>
    </form>
  );
}

function ResetPassword(props: { user: UserRecord; run: Run }) {
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const ok = await props.run(
      () => userApi.resetPassword(props.user.id, password),
      "Password reset. Give the person the temporary password yourself; they were signed out everywhere.",
    );
    if (ok) setPassword("");
  }

  return (
    <form className="form" onSubmit={submit} aria-label="Reset password">
      <TextField
        label="New temporary password"
        required
        type={show ? "text" : "password"}
        value={password}
        onChange={setPassword}
        autoComplete="new-password"
        hint="12 to 128 characters. Signs the person out everywhere and makes them choose their own at the next sign-in."
      />
      <CheckField label="Show the password" checked={show} onChange={setShow} />
      <div className="row">
        <button className="btn" type="submit" disabled={!password}>
          Reset password
        </button>
      </div>
    </form>
  );
}

function sessionStatus(s: UserSession): { label: string; tone: "ok" | "muted" } {
  if (s.revoked_at) return { label: "Ended", tone: "muted" };
  if (s.is_active) return { label: "Active", tone: "ok" };
  return { label: "Expired", tone: "muted" };
}

function Sessions(props: { sessions: UserSession[]; user: UserRecord; run: Run }) {
  const live = props.sessions.filter((s) => s.is_active).length;
  return (
    <>
      {props.sessions.length === 0 ? (
        <p className="muted">No sign-ins recorded.</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Signed in</th>
              <th>Last used</th>
              <th>Device</th>
              <th>Address</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {props.sessions.map((s) => {
              const status = sessionStatus(s);
              return (
                <tr key={s.id}>
                  <td data-label="Signed in">{formatDateTime(s.created_at)}</td>
                  <td data-label="Last used">{formatDateTime(s.last_seen_at)}</td>
                  <td data-label="Device">{deviceName(s.user_agent)}</td>
                  <td data-label="Address">{s.ip_address ?? "—"}</td>
                  <td data-label="Status">
                    <StatusPill tone={status.tone}>{status.label}</StatusPill>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <ConfirmAction
        label="Sign out everywhere"
        prompt={`End all of ${props.user.display_name}'s sign-ins? They will have to sign in again.`}
        confirmLabel="Sign out everywhere"
        danger
        disabled={live === 0}
        onConfirm={async () => {
          await props.run(() => userApi.endSessions(props.user.id), "All sign-ins ended.");
        }}
      />
    </>
  );
}

export function UserPage() {
  const params = useParams();
  const userId = Number(params.id);
  const valid = Number.isInteger(userId) && userId > 0;
  const me = useAuth().user;
  const user = useApi(() => (valid ? userApi.get(userId) : Promise.reject(new ApiError(404, "NOT_FOUND", "User not found"))), [userId]);
  const sessions = useApi(() => (valid ? userApi.sessions(userId) : Promise.resolve([])), [userId]);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const run: Run = async (action, done) => {
    setActionError(null);
    setMessage(null);
    try {
      await action();
      if (done) setMessage(done);
      user.reload();
      sessions.reload();
      return true;
    } catch (err) {
      setActionError(asError(err));
      return false;
    }
  };

  if (user.error) {
    return (
      <>
        <p>
          <Link to="/users">← Users</Link>
        </p>
        <FormError error={user.error} />
      </>
    );
  }
  const u = user.data;
  if (!u) return <p className="muted" role="status">Loading…</p>;
  const isSelf = me?.id === u.id;

  return (
    <>
      <p>
        <Link to="/users">← Users</Link>
      </p>
      <div className="page-head">
        <h1>{u.display_name}</h1>
      </div>
      <p>
        <span className="muted">@{u.username}</span> <UserPills user={u} />
      </p>
      {isSelf && <p className="muted">This is your own account.</p>}

      <FormError error={actionError} />
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}

      <section className="card" aria-labelledby="details-heading">
        <h2 id="details-heading">Details</h2>
        <EditForm key={u.updated_at} user={u} isSelf={isSelf} run={run} />
      </section>

      <section className="card" aria-labelledby="status-heading">
        <h2 id="status-heading">Access</h2>
        <dl className="facts">
          <dt>Last signed in</dt>
          <dd>{u.last_login_at ? formatDateTime(u.last_login_at) : "Never"}</dd>
          <dt>Password last set</dt>
          <dd>{formatDateTime(u.password_changed_at)}</dd>
        </dl>
        {u.is_locked && (
          <div className="notice">
            <p>Locked after too many wrong passwords until {formatDateTime(u.locked_until)}.</p>
            <button className="btn" type="button" onClick={() => void run(() => userApi.unlock(u.id), "Account unlocked.")}>
              Unlock
            </button>
          </div>
        )}
        <div className="row">
          {u.is_active ? (
            <ConfirmAction
              label="Deactivate"
              danger
              prompt={`Deactivate ${u.display_name}? They are signed out everywhere and cannot sign in until you reactivate the account.`}
              confirmLabel="Deactivate"
              onConfirm={async () => {
                await run(() => userApi.update(u.id, { is_active: false }), "Account deactivated.");
              }}
            />
          ) : (
            <button className="btn" type="button" onClick={() => void run(() => userApi.update(u.id, { is_active: true }), "Account reactivated.")}>
              Reactivate
            </button>
          )}
        </div>
      </section>

      <section className="card" aria-labelledby="reset-heading">
        <h2 id="reset-heading">Password</h2>
        {isSelf ? (
          <p className="muted">
            Change your own password from your <Link to="/account">account page</Link>.
          </p>
        ) : (
          <ResetPassword user={u} run={run} />
        )}
      </section>

      <section className="card" aria-labelledby="sessions-heading">
        <h2 id="sessions-heading">Sign-ins</h2>
        {sessions.error && <FormError error={sessions.error} />}
        {sessions.data && <Sessions sessions={sessions.data} user={u} run={run} />}
      </section>
    </>
  );
}
