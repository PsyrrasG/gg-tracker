import type { ReactNode } from "react";
import { Link, Outlet, useLocation, useMatches } from "react-router";

/** A route's `handle`: `fullWidth` lets a wide page use the whole window. */
export type RouteHandle = { fullWidth?: boolean };

function isFullWidth(handle: unknown): boolean {
  return (
    typeof handle === "object" && handle !== null && (handle as RouteHandle).fullWidth === true
  );
}

/**
 * Header and footer for every page. The footer is static text, not read from the
 * data, so the credit and the responsible-gambling note show even when data fails.
 */
export function Layout() {
  const { pathname } = useLocation();
  const fullWidth = useMatches().some((match) => isFullWidth(match.handle));
  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-screen-2xl flex-wrap items-end justify-between gap-x-6 gap-y-2 px-4 py-4">
          <div>
            <Link to="/" className="text-xl font-semibold tracking-tight">
              gg-tracker
            </Link>
            <p className="text-sm text-slate-600">
              GG/NG and goals statistics for Europe&apos;s top four leagues
            </p>
          </div>
          <nav aria-label="Site">
            <ul className="flex gap-4 text-sm font-medium">
              <li>
                <NavItem to="/league/E0" current={pathname.startsWith("/league/")}>
                  Leagues
                </NavItem>
              </li>
              <li>
                <NavItem to="/fixtures/E0" current={pathname.startsWith("/fixtures")}>
                  Fixtures
                </NavItem>
              </li>
              <li>
                <NavItem to="/findings" current={pathname === "/findings"}>
                  Is a goal ever due?
                </NavItem>
              </li>
              <li>
                <NavItem to="/reports" current={pathname.startsWith("/reports")}>
                  Weekly reports
                </NavItem>
              </li>
            </ul>
          </nav>
        </div>
      </header>
      <main className={`mx-auto w-full flex-1 px-4 py-8 ${fullWidth ? "" : "max-w-screen-2xl"}`}>
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}

/**
 * A header link. Plain Link with our own "current" test, not NavLink: "Leagues" points at
 * /league/E0 but is current on every league page.
 */
function NavItem({ to, current, children }: { to: string; current: boolean; children: ReactNode }) {
  return (
    <Link
      to={to}
      aria-current={current ? "page" : undefined}
      className={`rounded px-1 py-0.5 hover:text-slate-950 focus-visible:outline-2 focus-visible:outline-sky-600 ${
        current ? "text-slate-950 underline decoration-2 underline-offset-4" : "text-slate-600"
      }`}
    >
      {children}
    </Link>
  );
}

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white text-sm text-slate-600">
      <div className="mx-auto max-w-screen-2xl space-y-2 px-4 py-6">
        <p>
          Match data comes from{" "}
          <a className="underline" href="https://www.football-data.co.uk/">
            football-data.co.uk
          </a>
          , used with thanks. Upcoming fixtures come from{" "}
          <a className="underline" href="https://www.football-data.org/">
            football-data.org
          </a>
          , used with thanks.
        </p>
        <p>
          This is descriptive statistics, not betting advice. Past results, streaks and runs do not
          tell you what will happen next. If you bet, only stake what you can afford to lose. For
          help, visit{" "}
          <a className="underline" href="https://www.begambleaware.org/">
            BeGambleAware
          </a>
          .
        </p>
      </div>
    </footer>
  );
}
