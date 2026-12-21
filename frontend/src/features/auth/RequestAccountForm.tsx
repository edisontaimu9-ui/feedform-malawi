import { useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import { authApi } from "../../api/endpoints";
import { CheckField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";

/**
 * Ask for an account. Nothing is created until an administrator approves, and the administrator
 * chooses the role: the form never offers one.
 */
export function RequestAccountForm({ onBack }: { onBack: () => void }) {
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [received, setReceived] = useState<string | null>(null);

  const mismatch = again !== "" && again !== password;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const out = await authApi.register(username, displayName, password);
      setReceived(out.message);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
      setBusy(false);
    }
  }

  if (received !== null) {
    return (
      <>
        <h1 id="signin-heading">Request received</h1>
        <p role="status">{received}</p>
        <p className="muted">
          Sign in with the username and password you chose once the administrator has approved your request. Until then
          sign-in will say the username or password is incorrect.
        </p>
        <button className="btn btn-primary" type="button" onClick={onBack}>
          Back to sign in
        </button>
      </>
    );
  }

  return (
    <>
      <h1 id="signin-heading">Request an account</h1>
      <p className="muted">An administrator reviews every request and chooses your role before you can sign in.</p>
      <form className="form" onSubmit={submit} aria-label="Request an account">
        <TextField
          label="Username"
          required
          value={username}
          onChange={setUsername}
          maxLength={60}
          autoComplete="username"
          hint="3 to 60 characters: lower-case letters, digits, dot, underscore or hyphen."
        />
        <TextField label="Your name" required value={displayName} onChange={setDisplayName} maxLength={100} autoComplete="name" />
        <TextField
          label="Password"
          required
          type={show ? "text" : "password"}
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          hint="12 to 128 characters. You will use this password to sign in once you are approved."
        />
        <TextField
          label="Repeat the password"
          required
          type={show ? "text" : "password"}
          value={again}
          onChange={setAgain}
          autoComplete="new-password"
        />
        {mismatch && (
          <p className="notice" role="note">
            The two passwords are not the same.
          </p>
        )}
        <CheckField label="Show the password" checked={show} onChange={setShow} />
        <FormError error={error} />
        <div className="row">
          <button
            className="btn btn-primary"
            type="submit"
            disabled={busy || !username || !displayName || !password || password !== again}
          >
            {busy ? "Sending…" : "Send request"}
          </button>
          <button className="btn" type="button" onClick={onBack}>
            Back to sign in
          </button>
        </div>
      </form>
    </>
  );
}
