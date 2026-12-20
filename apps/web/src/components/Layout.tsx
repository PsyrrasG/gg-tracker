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
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-screen-2xl flex-col gap-y-1 px-4 pt-3 sm:flex-row sm:items-center sm:justify-between sm:pt-0">
          <div className="flex items-center gap-2.5 sm:py-3">
            <Link
              to="/"
              className="flex items-center gap-2.5 rounded-md focus-visible:outline-2 focus-visible:outline-sky-500"
            >
              <span
                aria-hidden="true"
                className="grid size-9 place-items-center rounded-lg bg-sky-700 text-sm font-semibold tracking-tight text-white"
              >
                GG
              </span>
              <span className="text-lg font-semibold tracking-tight text-slate-950 dark:text-white">
                gg-tracker
              </span>
            </Link>
            <p className="hidden text-xs text-slate-600 lg:block dark:text-slate-300">
              GG/NG and goals statistics for Europe&apos;s top four leagues
            </p>
          </div>
          {/* On phones the links scroll sideways in their own strip; the page never does. */}
          <nav aria-label="Site" className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
            <ul className="flex min-w-max gap-0.5 text-sm font-medium sm:gap-1">
              {NAV_ITEMS.map((item) => (
                <li key={item.to}>
                  <NavItem to={item.to} current={item.current(pathname)}>
                    {item.label}
                  </NavItem>
                </li>
              ))}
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

/** The site's sections, in header order, and when each counts as the current page. */
export const NAV_ITEMS: { to: string; label: string; current: (pathname: string) => boolean }[] = [
  // "League Tables" points at /league/E0 but is current on every league and team page.
  { to: "/league/E0", label: "League Tables", current: (p) => p.startsWith("/league/") },
  { to: "/fixtures/E0", label: "Fixtures", current: (p) => p.startsWith("/fixtures") },
  { to: "/reports", label: "Weekly Reports", current: (p) => p.startsWith("/reports") },
  { to: "/findings", label: "Findings", current: (p) => p === "/findings" },
];

/**
 * A header tab. Plain Link with our own "current" test, not NavLink (see NAV_ITEMS).
 * The current tab is marked with aria-current and an underline, not by colour alone.
 */
function NavItem({ to, current, children }: { to: string; current: boolean; children: ReactNode }) {
  return (
    <Link
      to={to}
      aria-current={current ? "page" : undefined}
      className={`inline-flex h-11 items-center rounded-t-md border-b-2 px-2.5 whitespace-nowrap focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-sky-500 sm:h-16 sm:px-3 ${
        current
          ? "border-sky-600 text-slate-950 dark:border-sky-400 dark:text-white"
          : "border-transparent text-slate-600 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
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
