import type { DateGroup, Side, SideCell } from "../../data/fixtures.ts";
import { kickoffTime, sideCells } from "../../data/fixtures.ts";
import type { Fixture, TeamStats } from "../../types/generated.ts";
import { last5Direction, last5OrderWords } from "../team-table/cells.tsx";
import { CellValue, FixtureTeamName, Kickoff, longLabel, shortLabel } from "./parts.tsx";

const LIST = "grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs";

const BLOCK_NAME: Record<"all" | Side, string> = { all: "Overall", home: "Home", away: "Away" };

/**
 * One team's figures as a definition list: Pos and M, then Overall and the venue, each
 * For, Against, Run, Last 5. The cells come from the same `sideCells` as the table (the
 * away side is turned back to reading order), so Last 5 keeps the mirror rule: oldest
 * first for the home team, newest first for the away team.
 */
function TeamBlock({
  side,
  team,
  stats,
}: {
  side: Side;
  team: Fixture["home"];
  stats: TeamStats | null;
}) {
  const cells = sideCells(stats, side);
  const ordered = side === "home" ? cells : [...cells].reverse();
  const top = ordered.filter((c) => c.kind === "pos" || c.kind === "matches");
  const scoped = (scope: "all" | Side) =>
    ordered.filter(
      (c): c is Extract<SideCell, { scope: unknown }> => "scope" in c && c.scope === scope,
    );
  return (
    <div className="min-w-0 rounded-md border border-slate-200 p-2">
      <p className="text-xs text-slate-600">{side === "home" ? "Home" : "Away"}</p>
      <p className="mb-1 text-sm">
        <FixtureTeamName side={team} stats={stats} />
      </p>
      <dl className={LIST}>
        {top.map((cell) => (
          <Item key={cell.id} cell={cell} />
        ))}
      </dl>
      {(["all", side] as const).map((scope) => (
        <div key={scope} className="mt-1.5">
          <p className="text-[11px] font-semibold tracking-wide text-slate-700 uppercase">
            {BLOCK_NAME[scope]}
          </p>
          <dl className={LIST}>
            {scoped(scope).map((cell) => (
              <Item key={cell.id} cell={cell} />
            ))}
          </dl>
        </div>
      ))}
    </div>
  );
}

function Item({ cell }: { cell: SideCell }) {
  return (
    <div className="col-span-2 grid grid-cols-subgrid items-center">
      <dt className="text-slate-600" title={longLabel(cell)}>
        {shortLabel(cell)}
        {cell.kind === "last5" && (
          <>
            <span aria-hidden="true" className="whitespace-nowrap">
              {" "}
              · {last5Direction(cell.order)}
            </span>
            <span className="sr-only">, {last5OrderWords(cell.order)}</span>
          </>
        )}
        <span className="sr-only"> ({longLabel(cell)})</span>
      </dt>
      <dd className="tabular-nums">
        <CellValue cell={cell} />
      </dd>
    </div>
  );
}

type Props = {
  groups: DateGroup[];
  /** Undefined: the visitor's time zone. */
  timeZone?: string;
};

/** The narrow layout: a heading per date and a card per fixture with the same figures. */
export function FixtureCards({ groups, timeZone }: Props) {
  const zone = timeZone ? { timeZone } : {};
  return (
    <div className="space-y-6">
      {groups.map((group) => (
        <section key={group.key} aria-labelledby={`day-${group.key}`} className="space-y-3">
          <h2 id={`day-${group.key}`} className="text-lg font-semibold">
            {group.heading}
          </h2>
          {group.rows.map(({ fixture, home, away }) => {
            const time =
              fixture.status === "postponed" ? "postponed" : kickoffTime(fixture.kickoff, timeZone);
            return (
              <article
                key={`${fixture.kickoff}-${fixture.home.slug}-${fixture.away.slug}`}
                aria-label={`${fixture.home.name} vs ${fixture.away.name}, ${time}`}
                className="rounded-lg border border-slate-200 bg-white p-3"
              >
                <h3 className="text-base font-semibold">
                  {fixture.home.name} <span className="font-normal text-slate-500">vs</span>{" "}
                  {fixture.away.name}
                </h3>
                <p className="mb-2 text-sm text-slate-700">
                  <Kickoff fixture={fixture} {...zone} />
                </p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <TeamBlock side="home" team={fixture.home} stats={home} />
                  <TeamBlock side="away" team={fixture.away} stats={away} />
                </div>
              </article>
            );
          })}
        </section>
      ))}
    </div>
  );
}
