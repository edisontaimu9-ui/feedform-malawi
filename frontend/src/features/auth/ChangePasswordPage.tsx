import { useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";

const RULES = "12 to 128 characters. Not your username, and not a very common password. Length matters more than symbols.";

function ChangePasswordForm({ onDone }: { onDone?: () => void }) {
  const auth = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setDone(false);
    if (next !== again) {
      setError(
        new ApiError(422, "VALIDATION_ERROR", "The two new passwords are not the same", [
          { field: "new_password", issue: "Type the same new password twice" },
        ]),
      );
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await auth.changePassword(current, next);
      setCurrent("");
      setNext("");
      setAgain("");
      setDone(true);
      onDone?.();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit} aria-label="Change password">
      <TextField
        label="Current password"
        required
        type="password"
        value={current}
        onChange={setCurrent}
        autoComplete="current-password"
      />
      <TextField label="New password" required type="password" value={next} onChange={setNext} hint={RULES} autoComplete="new-password" />
      <TextField label="New password again" required type="password" value={again} onChange={setAgain} autoComplete="new-password" />
      <FormError error={error} />
      {done && (
        <p className="notice" role="status">
          Password changed. Your other sign-ins were ended.
        </p>
      )}
      <button className="btn btn-primary" type="submit" disabled={busy || !current || !next || !again}>
        {busy ? "Saving…" : "Change password"}
      </button>
    </form>
  );
}

/** The person's own account page: who they are and a way to change the password. */
export function AccountPage() {
  const { user } = useAuth();
  return (
    <>
      <h1>Account</h1>
      {user && (
        <section className="card">
          <dl className="facts">
            <dt>Name</dt>
            <dd>{user.display_name}</dd>
            <dt>Username</dt>
            <dd>{user.username}</dd>
            <dt>Role</dt>
            <dd>{user.role}</dd>
          </dl>
        </section>
      )}
      <section className="card">
        <h2>Change password</h2>
        <ChangePasswordForm />
      </section>
    </>
  );
}

/** Shown instead of the application while a temporary password is still in use. */
export function ForcedPasswordChangePage() {
  const auth = useAuth();
  return (
    <div className="auth-page">
      <section className="card auth-card" aria-labelledby="forced-heading">
        <p className="brand-line">FeedForm Malawi</p>
        <h1 id="forced-heading">Choose your own password</h1>
        <p>
          {auth.user ? `${auth.user.display_name}, ` : ""}you signed in with a temporary password. Choose a password of your
          own before you continue.
        </p>
        <ChangePasswordForm />
        <div className="row">
          <button className="btn" type="button" onClick={() => void auth.signOut()}>
            Sign out
          </button>
        </div>
      </section>
    </div>
  );
}
