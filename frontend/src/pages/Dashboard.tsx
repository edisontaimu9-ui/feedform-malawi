import { Link } from "react-router-dom";
import { SystemStatus } from "../features/system/SystemStatus";
import { NAV_ITEMS } from "../navigation";

export function Dashboard() {
  const modules = NAV_ITEMS.filter((item) => item.phase !== null);
  return (
    <>
      <h1>Dashboard</h1>
      <SystemStatus />
      <section className="card" aria-labelledby="modules-heading">
        <h2 id="modules-heading">Modules</h2>
        <p className="muted">Phase 1 provides the foundation only. No nutritional data has been loaded.</p>
        <ul className="module-list">
          {modules.map((m) => (
            <li key={m.path}>
              <Link to={m.path}>{m.label}</Link>
              <span className="muted"> — planned, Phase {m.phase}</span>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
