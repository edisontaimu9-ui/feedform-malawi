import { NavLink, Outlet } from "react-router-dom";
import { NAV_ITEMS } from "../navigation";

export function Layout() {
  return (
    <div className="shell">
      <header className="topbar">
        <span className="brand">FeedForm Malawi</span>
        <span className="tagline">Poultry feed formulation</span>
      </header>
      <nav className="nav" aria-label="Main">
        {NAV_ITEMS.map((item) => (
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
