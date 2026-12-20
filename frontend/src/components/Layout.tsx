import { Link, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ROLE_LABELS } from "../auth/roles";
import { NAV_ITEMS } from "../navigation";

export function Layout() {
  const auth = useAuth();
  const items = NAV_ITEMS.filter((item) => item.minRole === undefined || auth.can(item.minRole));
  return (
    <div className="shell">
      <header className="topbar">
        <span className="brand">FeedForm Malawi</span>
        <span className="tagline">Poultry feed formulation</span>
        {auth.user && (
          <span className="whoami">
            <Link to="/account" className="whoami-name">
              {auth.user.display_name}
            </Link>
            <span className="whoami-role">{ROLE_LABELS[auth.user.role]}</span>
            <button type="button" className="btn btn-small" onClick={() => void auth.signOut()}>
              Sign out
            </button>
          </span>
        )}
      </header>
      <nav className="nav" aria-label="Main">
        {items.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === "/"}
            className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")}
          >
            <span className="label-long">{item.label}</span>
            <span className="label-short">{item.short}</span>
          </NavLink>
        ))}
      </nav>
      <main className="content">
        <Outlet />
      </main>
      <footer className="footer">
        A mathematically feasible formulation is not automatically safe. Professional review is
        required before commercial feeding.
      </footer>
    </div>
  );
}
