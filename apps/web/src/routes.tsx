import type { RouteObject } from "react-router";
import { DataErrorView } from "./components/DataErrorView.tsx";
import { Layout } from "./components/Layout.tsx";
import { loadIndex } from "./data/loader.ts";
import { LeaguesPage } from "./pages/LeaguesPage.tsx";

function NotFound() {
  return <p>That page doesn&apos;t exist. Pick a league from the home page.</p>;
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
      {
        index: true,
        element: <LeaguesPage />,
        loader: ({ request }) => loadIndex(request.signal),
        errorElement: <DataErrorView />,
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];
