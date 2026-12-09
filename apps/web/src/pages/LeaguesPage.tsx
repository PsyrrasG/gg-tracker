import { useLoaderData } from "react-router";
import type { loadIndex } from "../data/loader.ts";

const updatedFormat = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

function formatUpdated(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : `${updatedFormat.format(date)} UTC`;
}

/** Placeholder home page: the leagues in index.json. League pages come in later steps. */
export function LeaguesPage() {
  const index = useLoaderData<typeof loadIndex>();
  return (
    <section>
      <h1 className="text-2xl font-semibold">Season {index.season}</h1>
      <p className="mt-1 text-sm text-slate-600">
        Data updated {formatUpdated(index.generated_at)}
      </p>
      <ul className="mt-6 grid gap-4 sm:grid-cols-2">
        {index.leagues.map((league) => (
          <li key={league.code} className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="text-lg font-medium">{league.name}</h2>
            <p className="text-sm text-slate-600">
              {league.code} · {league.matches} matches · last match {league.last_date}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
