/**
 * Pieces shared by the fixtures table and the fixture cards: one stat cell's content,
 * column labels, the team name and the kick-off line. Both layouts read the same
 * `sideCells`, so they always show the same figures in the same mirror order.
 */
import { useState } from "react";
import { Link } from "react-router";
import { kickoffTime, type Scope, type Side, type SideCell } from "../../data/fixtures.ts";
import { MISSING, perMatch } from "../../format.ts";
import type { Fixture, TeamStats } from "../../types/generated.ts";
import { Last5Chips, RunPill } from "../team-table/cells.tsx";

const SCOPE_NAME: Record<Scope, string> = { all: "overall", home: "at home", away: "away" };

/** The short column name shown in headers and card labels. */
export function shortLabel(cell: SideCell): string {
  switch (cell.kind) {
    case "matches":
      return "Matches";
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

const NAME_LINK =
  "font-medium underline decoration-slate-300 underline-offset-2 hover:decoration-slate-900 focus-visible:rounded-sm focus-visible:outline-2 focus-visible:outline-sky-600";

// In the wide table: no underline, and a long name ends in an ellipsis. The classes are on
// the link itself, so nothing clips its focus ring.
const TABLE_NAME = "max-w-full truncate rounded-sm px-0.5 font-medium";
const TABLE_LINK = `${TABLE_NAME} hover:bg-sky-100 hover:text-sky-800 focus-visible:bg-sky-100 focus-visible:text-sky-800 focus-visible:outline-2 focus-visible:outline-sky-600`;

/**
 * A team's name, linked to its team page when the league file has it. A team missing
 * from the file has no page to link to, so its name is plain text. `inTable` is the wide
 * table's style.
 */
export function FixtureTeamName({
  side,
  stats,
  inTable = false,
}: {
  side: Fixture["home"];
  stats: TeamStats | null;
  inTable?: boolean;
}) {
  if (stats === null) return <span className={inTable ? TABLE_NAME : ""}>{side.name}</span>;
  return (
    <Link
      to={`/league/${side.league}/team/${side.slug}`}
      className={inTable ? TABLE_LINK : NAME_LINK}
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

/** "Saturday 19 December, 12:30 (provisional)": the match cell's date and time in words. */
export function whenText(fixture: Fixture, day: string, timeZone?: string): string {
  if (fixture.status === "postponed") return `${day}, postponed`;
  const time = kickoffTime(fixture.kickoff, timeZone);
  return `${day}, ${time}${fixture.time_confirmed ? "" : " (provisional)"}`;
}

/**
 * The wide table's match cell: home name | "vs" | away name. The width is fixed and the
 * sides are equal, so every "vs" sits on the same centreline; a name too long for its side
 * is truncated. The full names, the date and the kick-off time are in a tooltip that shows on hover, on keyboard focus (the cell or a team link in it) and on
 * tap, and goes on Escape, on losing focus or when the pointer leaves (WCAG 1.4.13). Screen readers get the
 * same words in the cell's own text, so the tooltip itself is hidden from them.
 */
export function MatchCell({
  fixture,
  home,
  away,
  day,
  timeZone,
}: {
  fixture: Fixture;
  home: TeamStats | null;
  away: TeamStats | null;
  /** The date group's heading, e.g. "Saturday 19 December". */
  day: string;
  timeZone?: string;
}) {
  const [open, setOpen] = useState(false);
  const when = whenText(fixture, day, timeZone);
  return (
    // A row header that takes focus, so keyboard and touch users can open the tooltip;
    // the links inside stay separately focusable.
    <th
      scope="row"
      tabIndex={0}
      data-tooltip-open={open ? "true" : undefined}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") setOpen(false);
      }}
      onClick={() => setOpen(true)}
      className="relative border-x-2 border-x-slate-300 px-2 py-0.5 text-center align-middle font-normal whitespace-nowrap focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-sky-600"
    >
      <span className="sr-only">{when}, </span>
      <span className="mx-auto grid w-56 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-x-1 text-[13px]">
        <span className="flex min-w-0 justify-end">
          <FixtureTeamName side={fixture.home} stats={home} inTable />
        </span>{" "}
        <span className="text-slate-500">vs</span>{" "}
        <span className="flex min-w-0 justify-start">
          <FixtureTeamName side={fixture.away} stats={away} inTable />
        </span>
        {fixture.status === "postponed" && (
          <span
            className="col-span-3 justify-self-center rounded-full bg-amber-100 px-1.5 text-[11px] leading-3.5 font-semibold text-amber-900"
            aria-hidden="true"
          >
            Postponed
          </span>
        )}
      </span>
      {open && (
        <span
          aria-hidden="true"
          data-testid="kickoff-tooltip"
          className="absolute -inset-x-24 bottom-full z-20 mx-auto mb-1 w-max rounded-md bg-slate-900 px-2 py-1 text-xs font-medium whitespace-nowrap text-white"
        >
          <span className="block">
            {fixture.home.name} vs {fixture.away.name}
          </span>{" "}
          <span className="block font-normal">{when}</span>
        </span>
      )}
    </th>
  );
}
