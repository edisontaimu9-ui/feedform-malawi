import { useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import { userApi } from "../../api/endpoints";
import { ROLES, ROLE_LABELS, ROLE_SUMMARY } from "../../auth/roles";
import { CheckField, SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import type { Role, UserRecord } from "../../types/api";

/** A new account. It starts with a temporary password that the person must replace. */
export function NewUserForm(props: { onCreated: (user: UserRecord) => void; onCancel: () => void }) {
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  // The smallest role first: an account should not start with more than it needs.
  const [role, setRole] = useState<Role>("viewer");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      props.onCreated(await userApi.create({ username, display_name: displayName, role, password }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
      setBusy(false);
    }
  }

  return (
    <form className="form card inset" onSubmit={submit} aria-label="New user">
      <h2>New user</h2>
      <TextField
        label="Username"
        required
        value={username}
        onChange={setUsername}
        maxLength={60}
        autoComplete="off"
        hint="3 to 60 characters: lower-case letters, digits, dot, underscore or hyphen. It cannot be changed later."
      />
      <TextField label="Display name" required value={displayName} onChange={setDisplayName} maxLength={100} autoComplete="off" />
      <SelectField
        label="Role"
        required
        value={role}
        onChange={(v) => setRole(v as Role)}
        options={ROLES.map((r) => ({ value: r, label: ROLE_LABELS[r] }))}
        hint={ROLE_SUMMARY[role]}
      />
      <TextField
        label="Temporary password"
        required
        type={show ? "text" : "password"}
        value={password}
        onChange={setPassword}
        autoComplete="new-password"
        hint="12 to 128 characters. Give it to the person yourself; they must choose their own when they first sign in."
      />
      <CheckField label="Show the password" checked={show} onChange={setShow} />
      <FormError error={error} />
      <div className="row">
        <button className="btn btn-primary" type="submit" disabled={busy || !username || !displayName || !password}>
          {busy ? "Creating…" : "Create user"}
        </button>
        <button className="btn" type="button" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
