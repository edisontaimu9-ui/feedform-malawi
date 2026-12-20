import type { ReactNode } from "react";
import { FormError } from "../components/FormError";
import { ForcedPasswordChangePage } from "../features/auth/ChangePasswordPage";
import { SignInPage } from "../features/auth/SignInPage";
import { useAuth } from "./AuthContext";

/**
 * Nothing of the application shows until somebody is signed in, and nobody with a temporary
 * password sees more than the page that makes them choose their own. The server enforces both;
 * this is what the person sees.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const auth = useAuth();
  if (auth.status === "loading") {
    return (
      <div className="auth-page">
        <p className="muted" role="status">
          Loading…
        </p>
      </div>
    );
  }
  if (auth.status === "unavailable") {
    return (
      <div className="auth-page">
        <section className="card auth-card">
          <h1>Cannot reach the server</h1>
          <FormError error={auth.error} />
          <button className="btn btn-primary" type="button" onClick={auth.retry}>
            Try again
          </button>
        </section>
      </div>
    );
  }
  if (auth.status === "signed_out" || !auth.user) return <SignInPage />;
  if (auth.user.must_change_password) return <ForcedPasswordChangePage />;
  return <>{children}</>;
}
