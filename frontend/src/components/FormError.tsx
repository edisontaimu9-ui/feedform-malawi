import type { ApiError } from "../api/client";

export function FormError({ error }: { error: ApiError | null }) {
  if (!error) return null;
  return (
    <div role="alert" className="alert">
      <strong>{error.message}</strong>
      {error.details.length > 0 && (
        <ul>
          {error.details.map((d, i) => (
            <li key={i}>
              {d.field ? `${d.field}: ` : ""}
              {d.issue}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
