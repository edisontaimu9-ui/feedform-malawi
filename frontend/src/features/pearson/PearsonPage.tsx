import { useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { calculationApi, ingredientApi, referenceApi } from "../../api/endpoints";
import { SelectField, TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import type { PearsonInput, PearsonResult, PearsonShare } from "../../types/api";

interface Side {
  mode: "stored" | "entered";
  id: string;
  value: string;
  name: string;
}

const EMPTY: Side = { mode: "stored", id: "", value: "", name: "" };
const UNITS: Record<string, string> = {
  pct: "%",
  kcal_per_kg: "kcal/kg",
  mj_per_kg: "MJ/kg",
  mg_per_kg: "mg/kg",
  iu_per_kg: "IU/kg",
};
const num = (n: number) => n.toLocaleString("en-GB", { maximumFractionDigits: 4 });

function toInput(side: Side): PearsonInput {
  if (side.mode === "stored") return { ingredient_id: Number(side.id) };
  const name = side.name.trim();
  return { value: side.value.trim(), ...(name && { name }) };
}

function SideFields(props: {
  letter: "A" | "B";
  side: Side;
  onChange: (s: Side) => void;
  options: { value: string; label: string }[];
}) {
  const { letter, side, onChange, options } = props;
  return (
    <section className="card form" aria-label={`Ingredient ${letter}`}>
      <h2>Ingredient {letter}</h2>
      <SelectField
        label={`Source of ${letter}`}
        value={side.mode}
        onChange={(mode) => onChange({ ...side, mode: mode as Side["mode"] })}
        options={[
          { value: "stored", label: "From my ingredients" },
          { value: "entered", label: "Type a value" },
        ]}
      />
      {side.mode === "stored" ? (
        <SelectField
          label={`Choose ingredient ${letter}`}
          required
          placeholder="Select an ingredient"
          value={side.id}
          onChange={(id) => onChange({ ...side, id })}
          options={options}
        />
      ) : (
        <>
          <TextField label={`Name of ${letter}`} maxLength={120} value={side.name} onChange={(name) => onChange({ ...side, name })} />
          <TextField label={`Value of ${letter}`} required inputMode="decimal" value={side.value} onChange={(value) => onChange({ ...side, value })} />
        </>
      )}
    </section>
  );
}

/** Concentrations on the left, target in the middle, cross-differences (parts) on the right. */
function Square({ result }: { result: PearsonResult }) {
  const unit = UNITS[result.unit] ?? result.unit;
  const cell = (col: number, row: number) => ({ "--col": col, "--row": row }) as React.CSSProperties;
  const corner = (share: PearsonShare, row: number) => (
    <>
      <div style={cell(1, row)}>
        <strong>{num(share.concentration)} {unit}</strong>
        <small>{share.name}</small>
      </div>
      {/* The parts for an ingredient sit on its own row, at the far end of the other diagonal. */}
      <div style={cell(3, row)}>
        <strong>{num(share.parts)}</strong>
        <small>parts</small>
      </div>
    </>
  );
  return (
    <div className="square" role="group" aria-label="Pearson square">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 0 L100 100 M0 100 L100 0" vectorEffect="non-scaling-stroke" />
      </svg>
      {corner(result.a, 1)}
      <div className="square-target" style={cell(2, 2)}>
        <strong>{num(result.target)} {unit}</strong>
        <small>target</small>
      </div>
      {corner(result.b, 3)}
    </div>
  );
}

function Result({ result }: { result: PearsonResult }) {
  return (
    <section className="card" aria-live="polite">
      <h2>
        {num(result.batch_kg)} kg at {num(result.target)} {UNITS[result.unit] ?? result.unit} {result.nutrient_name.toLowerCase()}
      </h2>
      <Square result={result} />
      <ul className="plain-list">
        {[result.a, result.b].map((s, i) => (
          <li key={i}>
            <strong>{num(s.quantity_kg)} kg {s.name}</strong>
            <div className="muted">
              {num(s.inclusion_pct)} % of the mix.{" "}
              {s.source === "entered" ? "Typed-in value, source not recorded." : `Stored value: ${s.verification}.`}
            </div>
          </li>
        ))}
      </ul>
      <p className="notice">{result.notice}</p>
    </section>
  );
}

export function PearsonPage() {
  const [a, setA] = useState<Side>(EMPTY);
  const [b, setB] = useState<Side>(EMPTY);
  const [nutrient, setNutrient] = useState("cp");
  const [target, setTarget] = useState("");
  const [batch, setBatch] = useState("100");
  const [result, setResult] = useState<PearsonResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  // Bumped on every edit, so an answer to older inputs is ignored when it arrives.
  const version = useRef(0);
  const ingredients = useApi(() => ingredientApi.list({ status: "active", sort: "name", page_size: 200 }));
  const nutrients = useApi(referenceApi.nutrients);
  const options = (ingredients.data?.items ?? []).map((i) => ({ value: String(i.id), label: i.name }));

  // Any edit removes the previous answer, so it can never be read against new inputs.
  const edit =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      version.current += 1;
      set(v);
      setResult(null);
      setError(null);
    };

  return (
    <>
      <h1>Pearson Square</h1>
      <p className="muted">Blend two ingredients to reach one nutrient target.</p>
      <form
        aria-label="Pearson Square"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          setResult(null);
          setBusy(true);
          const sent = version.current;
          try {
            const answer = await calculationApi.pearson({
              a: toInput(a),
              b: toInput(b),
              target: target.trim(),
              batch_kg: batch.trim(),
              nutrient_code: nutrient,
            });
            if (sent === version.current) setResult(answer);
          } catch (err) {
            if (sent === version.current) setError(err instanceof ApiError ? err : null);
          } finally {
            setBusy(false);
          }
        }}
      >
        <FormError error={ingredients.error ?? nutrients.error} />
        <SideFields letter="A" side={a} onChange={edit(setA)} options={options} />
        <SideFields letter="B" side={b} onChange={edit(setB)} options={options} />
        <section className="card form">
          <SelectField
            label="Nutrient"
            value={nutrient}
            onChange={edit(setNutrient)}
            options={(nutrients.data ?? []).map((n) => ({ value: n.code, label: `${n.name} (${UNITS[n.unit] ?? n.unit})` }))}
          />
          <TextField label="Target" required inputMode="decimal" value={target} onChange={edit(setTarget)} />
          <TextField label="Batch size (kg)" required inputMode="decimal" value={batch} onChange={edit(setBatch)} />
          <FormError error={error} />
          <button className="btn btn-primary" type="submit" disabled={busy}>
            {busy ? "Calculating…" : "Calculate"}
          </button>
        </section>
      </form>
      {result && <Result result={result} />}
    </>
  );
}
