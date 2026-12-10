import { isRouteErrorResponse, useRevalidator, useRouteError } from "react-router";
import { DataError, type DataErrorKind } from "../data/loader.ts";
import { PageTitle } from "./PageTitle.tsx";

const MESSAGES: Record<DataErrorKind, string> = {
  network: "We couldn't reach the data. Check your connection and try again.",
  http: "The data isn't available right now. It may be updating; try again in a minute.",
  unpublished:
    "This data hasn't been published yet. It appears after the next scheduled data update.",
  parse: "The data we received looks damaged. Try again in a minute.",
  version:
    "The data is a newer version than this page understands. Reload the page in a minute to get the latest site.",
};

/** A friendly message for a failed loader, with the technical detail tucked away. */
export function DataErrorView() {
  const error = useRouteError();
  const revalidator = useRevalidator();
  let message = "Something went wrong while loading this page.";
  let detail: string | undefined;
  let title = "Couldn't load the stats";
  if (error instanceof DataError) {
    message = MESSAGES[error.kind];
    detail = error.message;
  } else if (isRouteErrorResponse(error)) {
    if (error.status === 404) {
      message = "There's no league with that code. Pick one of the leagues above.";
      title = "League not found";
    }
    detail = `${error.status} ${error.statusText}`;
  } else if (error instanceof Error) {
    detail = error.message;
  }
  return (
    <section role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-6">
      <PageTitle parts={[title]} />
      <h2 className="text-lg font-semibold">Couldn&apos;t load the stats</h2>
      <p className="mt-2">{message}</p>
      <button
        type="button"
        className="mt-4 rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700 disabled:opacity-50"
        disabled={revalidator.state === "loading"}
        onClick={() => {
          void revalidator.revalidate();
        }}
      >
        Try again
      </button>
      {detail && (
        <details className="mt-4 text-sm text-slate-600">
          <summary>Details</summary>
          <p className="mt-1 font-mono">{detail}</p>
        </details>
      )}
    </section>
  );
}
