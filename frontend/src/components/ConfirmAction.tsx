import { useState } from "react";

/**
 * Two-step action. When `typeToConfirm` is given the user must type that text exactly,
 * which is used for irreversible actions.
 */
export function ConfirmAction(props: {
  label: string;
  prompt: string;
  confirmLabel?: string;
  typeToConfirm?: string;
  danger?: boolean;
  disabled?: boolean;
  onConfirm: () => void | Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const ready = props.typeToConfirm === undefined || typed === props.typeToConfirm;

  if (!open) {
    return (
      <button
        type="button"
        className={props.danger ? "btn btn-danger" : "btn"}
        disabled={props.disabled}
        onClick={() => setOpen(true)}
      >
        {props.label}
      </button>
    );
  }
  return (
    <div className="confirm" role="group" aria-label={props.label}>
      <p>{props.prompt}</p>
      {props.typeToConfirm !== undefined && (
        <label className="field">
          <span className="field-label">Type “{props.typeToConfirm}” to confirm</span>
          <input value={typed} onChange={(e) => setTyped(e.target.value)} />
        </label>
      )}
      <div className="row">
        <button
          type="button"
          className="btn btn-danger"
          disabled={!ready}
          onClick={async () => {
            await props.onConfirm();
            setOpen(false);
            setTyped("");
          }}
        >
          {props.confirmLabel ?? "Confirm"}
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => {
            setOpen(false);
            setTyped("");
          }}
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
