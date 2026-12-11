import { lazy, Suspense } from "react";
import { Link, useLoaderData } from "react-router";
import { PageTitle } from "../components/PageTitle.tsx";
import type { loadReport } from "../data/reports.ts";
import { weekLabel, weekRange } from "../data/reports.ts";

/** The Markdown renderer is its own chunk: only report pages need it. */
const ReportMarkdown = lazy(() => import("../components/reports/ReportMarkdown.tsx"));

/** #/reports/:week: one weekly report. */
export function ReportPage() {
  const report = useLoaderData<Awaited<ReturnType<typeof loadReport>>>();
  if (report === null) {
    return (
      <div className="space-y-3">
        <PageTitle parts={["Report not found", "Weekly reports"]} />
        <h1 className="text-2xl font-semibold">Report not found</h1>
        <p>
          There's no report for that week.{" "}
          <Link to="/reports" className="underline">
            See all weekly reports
          </Link>
          .
        </p>
      </div>
    );
  }
  const { entry, markdown } = report;
  return (
    <div className="max-w-3xl">
      <PageTitle parts={[weekLabel(entry), "Weekly reports"]} />
      <p className="text-sm text-slate-600">
        <Link to="/reports" className="underline">
          Weekly reports
        </Link>{" "}
        · {weekLabel(entry)} · {weekRange(entry)}
      </p>
      <article className="mt-4">
        <Suspense fallback={<p className="text-slate-600">Loading…</p>}>
          <ReportMarkdown markdown={markdown} />
        </Suspense>
      </article>
      <p className="mt-8 border-t border-slate-200 pt-4 text-sm text-slate-600">
        Drafted by an AI agent from the published data and checked by a script: every number, bold
        team name and link matches the data. A person reviewed it before publishing.
      </p>
    </div>
  );
}
