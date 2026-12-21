import { useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { RequestAccountForm } from "./RequestAccountForm";

/** Shown instead of the application until somebody signs in. */
export function SignInPage() {
  const auth = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [requesting, setRequesting] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await auth.signIn(username, password);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <section className="card auth-card" aria-labelledby="signin-heading">
        <p className="brand-line">FeedForm Malawi</p>
        {requesting ? (
          <RequestAccountForm onBack={() => setRequesting(false)} />
        ) : (
          <>
            <h1 id="signin-heading">Sign in</h1>
            {auth.notice && (
              <p className="notice" role="status">
                {auth.notice}
              </p>
            )}
            <form className="form" onSubmit={submit}>
              <TextField label="Username" required value={username} onChange={setUsername} autoComplete="username" />
              <TextField
                label="Password"
                required
                type="password"
                value={password}
                onChange={setPassword}
                autoComplete="current-password"
              />
              <FormError error={error} />
              <button className="btn btn-primary" type="submit" disabled={busy || !username || !password}>
                {busy ? "Signing in…" : "Sign in"}
              </button>
            </form>
            <p className="muted">
              No account yet?{" "}
              <button className="btn" type="button" onClick={() => setRequesting(true)}>
                Request an account
              </button>
            </p>
            <p className="muted">An administrator approves every account. If you cannot sign in, ask them.</p>
          </>
        )}
      </section>
    </div>
  );
}
