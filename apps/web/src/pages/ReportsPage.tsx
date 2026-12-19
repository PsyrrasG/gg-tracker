import { Link } from "react-router";
import { PageTitle } from "../components/PageTitle.tsx";
import { listReports, weekLabel, weekRange } from "../data/reports.ts";

/** #/reports: every weekly report, newest first. */
export function ReportsPage() {
  const reports = listReports();
  return (
    <div className="max-w-3xl space-y-6">
      <PageTitle
        parts={["Weekly reports"]}
        description="Weekly round-ups of GG/NG and goals figures in the top four leagues, written from the published data. Descriptive statistics, not betting advice."
      />
      <header className="space-y-3">
        <h1 className="text-3xl font-semibold">Weekly reports</h1>
        <p className="text-slate-700">
          A short round-up of each week's results in the four leagues. An AI agent drafts it from
          the published data. A script then checks every number, team name and link against that
          data, and the report is published only after a person has read it.
        </p>
        <p className="text-sm text-slate-600">
          The reports describe what happened. Runs and droughts don't tell you what happens next:
          see{" "}
          <Link to="/findings" className="underline">
            Is a goal ever due?
          </Link>
        </p>
      </header>
      {reports.length === 0 ? (
        <p className="text-slate-700">No reports yet. The first one appears after a Tuesday run.</p>
      ) : (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {reports.map((entry) => (
            <li key={entry.week}>
              <Link
                to={`/reports/${entry.week}`}
                className="flex flex-wrap items-baseline justify-between gap-2 px-4 py-3 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-sky-600"
              >
                <span className="font-medium">{weekLabel(entry)}</span>
                <span className="text-sm text-slate-600">{weekRange(entry)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
