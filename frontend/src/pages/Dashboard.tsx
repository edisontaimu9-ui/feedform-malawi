import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ROLE_LABELS, ROLE_SUMMARY } from "../auth/roles";
import { SystemStatus } from "../features/system/SystemStatus";
import { NAV_ITEMS } from "../navigation";

/**
 * A welcome for everyone, with links to the pages their role can use. The system status card
 * (backend version, database, schema revision) is for whoever runs the system, so only an
 * administrator sees it, and for anyone else the status requests are never made.
 */
export function Dashboard() {
  const auth = useAuth();
  const pages = NAV_ITEMS.filter(
    (item) => item.path !== "/" && (item.minRole === undefined || auth.can(item.minRole)),
  );
  return (
    <>
      <h1>Dashboard</h1>
      {auth.user && (
        <section className="card" aria-labelledby="welcome-heading">
          <h2 id="welcome-heading">Welcome, {auth.user.display_name}</h2>
          <p>
            You are signed in as {ROLE_LABELS[auth.user.role]}. {ROLE_SUMMARY[auth.user.role]}
          </p>
        </section>
      )}
      {auth.can("admin") && <SystemStatus />}
      <section className="card" aria-labelledby="pages-heading">
        <h2 id="pages-heading">Where to go</h2>
        <ul className="module-list">
          {pages.map((item) => (
            <li key={item.path}>
              <Link to={item.path}>{item.label}</Link>
              <span className="muted"> {item.summary}</span>
            </li>
          ))}
        </ul>
        <p className="muted">
          No nutritional data is pre-loaded. Every value you enter needs a source, so nothing is mistaken for validated
          data.
        </p>
      </section>
    </>
  );
}
