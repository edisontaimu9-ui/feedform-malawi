import type { ReactNode } from "react";
import { useAuth } from "../auth/AuthContext";
import { ROLE_LABELS } from "../auth/roles";
import type { Role } from "../types/api";

/**
 * Shows its children only to a person with at least this role (the nutritionist role by
 * default, which is "may change data"). This only tidies the screen: the server refuses a
 * change from anyone whose role is too low, whatever the screen shows.
 */
export function Can({ role = "nutritionist", children }: { role?: Role; children: ReactNode }) {
  return useAuth().can(role) ? <>{children}</> : null;
}

/** A whole page that needs a role; anyone else is told so instead of seeing a broken screen. */
export function RequireRole({ role, children }: { role: Role; children: ReactNode }) {
  const auth = useAuth();
  if (auth.can(role)) return <>{children}</>;
  return (
    <section className="card" aria-labelledby="denied-heading">
      <h1 id="denied-heading">No access</h1>
      <p>
        This page needs the {ROLE_LABELS[role]} role{auth.user ? `; you are signed in as ${ROLE_LABELS[auth.user.role]}` : ""}.
        Ask an administrator if you need it.
      </p>
    </section>
  );
}
