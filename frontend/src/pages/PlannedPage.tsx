import { useLocation } from "react-router-dom";
import { NAV_ITEMS } from "../navigation";
import { StatusPill } from "../components/StatusPill";

export function PlannedPage() {
  const { pathname } = useLocation();
  const item = NAV_ITEMS.find((n) => n.path === pathname);
  if (!item) return null;
  return (
    <>
      <h1>{item.label}</h1>
      <section className="card">
        <StatusPill tone="muted">{`Planned — Phase ${item.phase}`}</StatusPill>
        <p>{item.summary}</p>
        <p className="muted">This module has not been built yet.</p>
      </section>
    </>
  );
}
