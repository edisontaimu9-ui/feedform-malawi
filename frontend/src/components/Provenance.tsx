import type { DataSource, VerificationStatus } from "../types/api";
import { provenanceLabel } from "../utils/format";
import { StatusPill } from "./StatusPill";

export function Provenance(props: { source: DataSource; status: VerificationStatus; date?: string | null }) {
  const label = provenanceLabel(props.source.source_type, props.status);
  return (
    <span className="provenance">
      <StatusPill tone={label.tone}>{label.text}</StatusPill>{" "}
      <span className="muted">
        {props.source.title}
        {props.source.publication_year ? ` (${props.source.publication_year})` : ""}
        {props.date ? ` · analysed ${props.date}` : ""}
      </span>
    </span>
  );
}
