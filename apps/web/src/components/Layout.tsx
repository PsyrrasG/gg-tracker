import { Link, Outlet } from "react-router";

/**
 * Header and footer for every page. The footer is static text, not read from the
 * data, so the credit and the responsible-gambling note show even when data fails.
 */
export function Layout() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-screen-2xl px-4 py-4">
          <Link to="/" className="text-xl font-semibold tracking-tight">
            gg-tracker
          </Link>
          <p className="text-sm text-slate-600">
            GG/NG and goals statistics for Europe&apos;s top four leagues
          </p>
        </div>
      </header>
      <main className="mx-auto w-full max-w-screen-2xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <Footer />
    </div>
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
