import { Navigate, type RouteObject } from "react-router";
import { DataErrorView } from "./components/DataErrorView.tsx";
import type { RouteHandle } from "./components/Layout.tsx";
import { Layout } from "./components/Layout.tsx";
import { PageTitle } from "./components/PageTitle.tsx";
import { loadFindings, loadFixturesPage, loadLeaguePage, loadTeamPage } from "./data/loader.ts";
import { loadReportPage } from "./data/reports.ts";
import { FindingsPage } from "./pages/FindingsPage.tsx";
import { FixturesPage } from "./pages/FixturesPage.tsx";
import { LeaguePage } from "./pages/LeaguePage.tsx";
import { ReportPage } from "./pages/ReportPage.tsx";
import { ReportsPage } from "./pages/ReportsPage.tsx";
import { TeamPage } from "./pages/TeamPage.tsx";

/** The league shown at #/. */
export const DEFAULT_LEAGUE = "E0";

function NotFound() {
  return (
    <>
      <PageTitle parts={["Page Not Found"]} />
      <p>That page doesn&apos;t exist. Pick a league from the home page.</p>
    </>
  );
}

/**
 * The app's routes. main.tsx mounts them in a hash router (ADR-0007), and tests mount
 * them in a memory router. Errors render inside the layout, so the footer stays.
 */
export const routes: RouteObject[] = [
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <Navigate to={`/league/${DEFAULT_LEAGUE}`} replace /> },
      {
        path: "league/:code",
        element: <LeaguePage />,
        loader: ({ params, request }) => loadLeaguePage(params.code, request.signal),
        // Sorting only changes the query: don't refetch the JSON for that.
        shouldRevalidate: ({ currentUrl, nextUrl, defaultShouldRevalidate }) =>
          currentUrl.pathname !== nextUrl.pathname && defaultShouldRevalidate,
        errorElement: <DataErrorView />,
        // Shown inside the layout while the first JSON loads.
        hydrateFallbackElement: <p className="text-slate-600">Loading…</p>,
      },
      {
        path: "league/:code/team/:slug",
        element: <TeamPage />,
        loader: ({ params, request }) => loadTeamPage(params.code, params.slug, request.signal),
        errorElement: <DataErrorView />,
        hydrateFallbackElement: <p className="text-slate-600">Loading…</p>,
      },
      { path: "fixtures", element: <Navigate to={`/fixtures/${DEFAULT_LEAGUE}`} replace /> },
      {
        path: "fixtures/:code",
        element: <FixturesPage />,
        loader: ({ params, request }) => loadFixturesPage(params.code, request.signal),
        errorElement: <DataErrorView />,
        hydrateFallbackElement: <p className="text-slate-600">Loading…</p>,
        // The mirrored table needs the whole window on a laptop.
        handle: { fullWidth: true } satisfies RouteHandle,
      },
      {
        path: "findings",
        element: <FindingsPage />,
        loader: ({ request }) => loadFindings(request.signal),
        errorElement: <DataErrorView />,
        hydrateFallbackElement: <p className="text-slate-600">Loading…</p>,
      },
      { path: "reports", element: <ReportsPage /> },
      {
        path: "reports/:week",
        element: <ReportPage />,
        loader: ({ params, request }) => loadReportPage(params.week, request.signal),
        errorElement: <DataErrorView />,
        hydrateFallbackElement: <p className="text-slate-600">Loading…</p>,
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];
