/**
 * Pieces shared by the fixtures table and the fixture cards: one stat cell's content,
 * column labels, the team name and the kick-off line. Both layouts read the same
 * `sideCells`, so they always show the same figures in the same mirror order.
 */
import { Link } from "react-router";
import { kickoffTime, type Scope, type Side, type SideCell } from "../../data/fixtures.ts";
import { MISSING, perMatch } from "../../format.ts";
import type { Fixture, TeamStats } from "../../types/generated.ts";
import { Last5Chips, RunPill } from "../team-table/cells.tsx";

const SCOPE_NAME: Record<Scope, string> = { all: "overall", home: "at home", away: "away" };

/** The short column name shown in headers and card labels. */
export function shortLabel(cell: SideCell): string {
  switch (cell.kind) {
    case "pos":
      return "Pos";
    case "matches":
      return "M";
    case "for":
      return "For";
    case "against":
      return "Against";
    case "run":
      return "Run";
    case "last5":
      return "Last 5";
  }
}

/** The full meaning of a column, for tooltips and screen readers. */
export function longLabel(cell: SideCell): string {
  switch (cell.kind) {
    case "pos":
      return "League position (coming soon)";
    case "matches":
      return "Matches played";
    case "for":
      return `Goals for per match, ${SCOPE_NAME[cell.scope]}`;
    case "against":
      return `Goals against per match, ${SCOPE_NAME[cell.scope]}`;
    case "run":
      return `Current GG/NG run, ${SCOPE_NAME[cell.scope]}`;
    case "last5":
      return `Last 5 GG/NG, ${SCOPE_NAME[cell.scope]}`;
  }
}

/** Whether a cell holds a number (right-aligned on the left side, mirrored on the right). */
export function isNumeric(cell: SideCell): boolean {
  return cell.kind === "matches" || cell.kind === "for" || cell.kind === "against";
}

/**
 * One stat's content. Missing values (a team not in the league file) show "–".
 * `compact` uses the narrower chips and pills, so the table fits a laptop screen.
 */
export function CellValue({ cell, compact = false }: { cell: SideCell; compact?: boolean }) {
  switch (cell.kind) {
    case "pos":
      return (
        <span title="League position: coming soon">
          {MISSING}
          <span className="sr-only"> (not available yet)</span>
        </span>
      );
    case "matches":
      return <>{cell.value === null ? MISSING : cell.value}</>;
    case "for":
    case "against":
      return <>{perMatch(cell.value)}</>;
    case "run":
      return <RunPill run={cell.run} compact={compact} />;
    case "last5":
      return cell.missing ? (
        MISSING
      ) : (
        <Last5Chips outcomes={cell.outcomes} order={cell.order} compact={compact} />
      );
  }
}

/**
 * A team's name, linked to its team page when the league file has it. A team missing
 * from the file has no page to link to, so its name is plain text.
 */
export function FixtureTeamName({
  side,
  stats,
}: {
  side: Fixture["home"];
  stats: TeamStats | null;
}) {
  if (stats === null) return <span>{side.name}</span>;
  return (
    <Link
      to={`/league/${side.league}/team/${side.slug}`}
      className="font-medium underline decoration-slate-300 underline-offset-2 hover:decoration-slate-900 focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-sky-600"
    >
      {side.name}
    </Link>
  );
}

/**
 * The kick-off line: "12:30", "12:30 (provisional)" while the provider has no confirmed
 * time, or "Postponed". Times are in the visitor's zone (`timeZone` undefined).
 */
export function Kickoff({ fixture, timeZone }: { fixture: Fixture; timeZone?: string }) {
  if (fixture.status === "postponed") {
    return <span className="font-semibold text-amber-800">Postponed</span>;
  }
  const time = kickoffTime(fixture.kickoff, timeZone);
  return (
    <span>
      <time dateTime={fixture.kickoff} className="font-semibold tabular-nums">
        {time}
      </time>
      {!fixture.time_confirmed && <span className="text-slate-600"> (provisional)</span>}
    </span>
  );
}

/** "home team" / "away team", for screen-reader context on repeated headers. */
export function sideName(side: Side): string {
  return side === "home" ? "home team" : "away team";
}
