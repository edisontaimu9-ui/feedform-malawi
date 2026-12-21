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
        <p>
          Available now: <Link to="/ingredients">Ingredients</Link>, <Link to="/suppliers">Suppliers</Link>,{" "}
          <Link to="/data-sources">Data sources</Link>, <Link to="/pearson-square">Pearson Square</Link>,{" "}
          <Link to="/formulation">Formulation</Link>, <Link to="/optimiser">Optimiser</Link> and{" "}
          <Link to="/reports">Reports</Link>.
        </p>
        <p className="muted">
          No nutritional data is pre-loaded. Every value you enter needs a source, so nothing is mistaken for validated
          data.
          {modules.length > 0 && " Modules below are not built yet."}
        </p>
        {modules.length > 0 && (
          <ul className="module-list">
            {modules.map((m) => (
              <li key={m.path}>
                <Link to={m.path}>{m.label}</Link>
                <span className="muted"> — planned, Phase {m.phase}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
