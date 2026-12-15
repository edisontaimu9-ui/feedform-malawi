export type PillTone = "ok" | "warn" | "bad" | "muted";

export function StatusPill({ tone, children }: { tone: PillTone; children: string }) {
  return <span className={`pill pill-${tone}`}>{children}</span>;
}
