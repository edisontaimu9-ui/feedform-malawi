import type { ReactNode } from "react";

interface Base {
  label: string;
  hint?: string;
  required?: boolean;
}

export function TextField(
  props: Base & {
    value: string;
    onChange: (v: string) => void;
    type?: string;
    inputMode?: "decimal" | "numeric" | "text" | "email" | "tel";
    maxLength?: number;
    autoComplete?: string;
  },
) {
  const { label, hint, required, value, onChange, type = "text", inputMode, maxLength, autoComplete } = props;
  return (
    <label className="field">
      <span className="field-label">
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </span>
      <input
        type={type}
        inputMode={inputMode}
        value={value}
        required={required}
        maxLength={maxLength}
        autoComplete={autoComplete}
        onChange={(e) => onChange(e.target.value)}
      />
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function TextAreaField(props: Base & { value: string; onChange: (v: string) => void }) {
  const { label, hint, required, value, onChange } = props;
  return (
    <label className="field">
      <span className="field-label">
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </span>
      <textarea rows={3} value={value} required={required} onChange={(e) => onChange(e.target.value)} />
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function SelectField(
  props: Base & {
    value: string;
    onChange: (v: string) => void;
    options: { value: string; label: string }[];
    placeholder?: string;
  },
) {
  const { label, hint, required, value, onChange, options, placeholder } = props;
  return (
    <label className="field">
      <span className="field-label">
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </span>
      <select value={value} required={required} onChange={(e) => onChange(e.target.value)}>
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function CheckField(props: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  hint?: ReactNode;
  disabled?: boolean;
}) {
  return (
    <label className="field check">
      <input type="checkbox" checked={props.checked} disabled={props.disabled} onChange={(e) => props.onChange(e.target.checked)} />
      <span>
        {props.label}
        {props.hint && <span className="field-hint"> {props.hint}</span>}
      </span>
    </label>
  );
}
