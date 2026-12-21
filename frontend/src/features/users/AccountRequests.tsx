import { useState } from "react";
import { ApiError } from "../../api/client";
import { accountRequestApi } from "../../api/endpoints";
import { ROLES, ROLE_LABELS, ROLE_SUMMARY } from "../../auth/roles";
import { ConfirmAction } from "../../components/ConfirmAction";
import { SelectField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import type { AccountRequest, Role } from "../../types/api";
import { formatDateTime } from "../../utils/format";

/**
 * People who asked for an account and are waiting. The administrator chooses the role, which
 * starts at the smallest, and decides. The person already chose their own password.
 */
export function AccountRequests({ onApproved }: { onApproved: () => void }) {
  const waiting = useApi(() => accountRequestApi.list("pending"));
  const [roles, setRoles] = useState<Record<number, Role>>({});
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function decide(request: AccountRequest, action: () => Promise<unknown>, done: string) {
    setBusy(request.id);
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(done);
      waiting.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Unexpected error"));
      waiting.reload();
    } finally {
      setBusy(null);
    }
  }

  const items = waiting.data?.items ?? [];
  if (!waiting.error && waiting.data && items.length === 0 && !notice && !error) return null;

  return (
    <section className="card" aria-labelledby="requests-heading">
      <h2 id="requests-heading">
        Account requests{waiting.data ? ` (${waiting.data.total})` : ""}
      </h2>
      <p className="muted">
        These people asked for an account and cannot sign in until you approve. Choose the role they start with; they
        sign in with the password they chose.
      </p>
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      <FormError error={waiting.error} />
      <FormError error={error} />
      <ul className="plain-list">
        {items.map((r) => {
          const role = roles[r.id] ?? "viewer";
          const disabled = busy !== null;
          return (
            <li key={r.id}>
              <strong>{r.display_name}</strong> <span className="muted">@{r.username}</span>
              <div className="muted">Asked {formatDateTime(r.requested_at)}</div>
              <SelectField
                label={`Role for ${r.display_name}`}
                value={role}
                onChange={(v) => setRoles((m) => ({ ...m, [r.id]: v as Role }))}
                options={ROLES.map((x) => ({ value: x, label: ROLE_LABELS[x] }))}
                hint={ROLE_SUMMARY[role]}
              />
              <div className="row">
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={disabled}
                  aria-label={`Approve ${r.display_name}`}
                  onClick={() =>
                    decide(
                      r,
                      () => accountRequestApi.approve(r.id, role).then(onApproved),
                      `${r.display_name} (${r.username}) was approved as ${ROLE_LABELS[role]}.`,
                    )
                  }
                >
                  {busy === r.id ? "Working…" : "Approve"}
                </button>
                <ConfirmAction
                  label={`Reject ${r.display_name}`}
                  prompt={`Reject the request from ${r.display_name}? They can ask again.`}
                  confirmLabel="Reject"
                  danger
                  disabled={disabled}
                  onConfirm={() =>
                    decide(r, () => accountRequestApi.reject(r.id), `The request from ${r.display_name} was rejected.`)
                  }
                />
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
