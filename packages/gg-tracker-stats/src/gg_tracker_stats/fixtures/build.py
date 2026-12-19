"""Turn provider results into the ``fixtures.json`` export model (ADR-0015).

Pure: no I/O and no clock. The same for every provider:
- keep fixtures that kick off inside the window and after ``now`` (whatever the
  provider says their status is today, so a backdated ``now`` gives the whole window);
- map each team through its provider's committed mapping, and fail with one error that
  lists every unmapped team (in every competition) so the mapping can be fixed at once;
- sort by kick-off, then home slug, then away slug, so the output is deterministic.
"""

import datetime as dt
from collections.abc import Mapping, Sequence

from gg_tracker_stats.export import (
    Fixture,
    FixtureCompetition,
    FixturesFile,
    FixtureTeam,
    FixtureWindow,
)
from gg_tracker_stats.fixtures.competitions import Competition, CompetitionKind, ProviderName
from gg_tracker_stats.fixtures.provider import ProviderFixture, ProviderTeam
from gg_tracker_stats.fixtures.teams import TeamMap
from gg_tracker_stats.fixtures.windows import Window
from gg_tracker_stats.models import League

__all__ = ["TeamMappingError", "build_fixtures"]

TEAM_MAPS_DIR = "packages/gg-tracker-stats/src/gg_tracker_stats/fixtures/team_maps"


_Problem = tuple[str, str, str, str]
"""(competition code, provider, team id, what is wrong)."""


class TeamMappingError(ValueError):
    """Teams in the window that the provider's mapping doesn't know (or places wrongly)."""


def build_fixtures(
    *,
    competitions: Sequence[Competition],
    results: Mapping[League, Sequence[ProviderFixture]],
    team_maps: Mapping[ProviderName, TeamMap],
    window: Window,
    now: dt.datetime,
    generated_at: dt.datetime | None = None,
) -> FixturesFile:
    """The fixtures file for ``window`` as seen at ``now``.

    ``generated_at`` is when the file was really made; it defaults to ``now``.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    made = now if generated_at is None else generated_at
    if made.tzinfo is None or made.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    problems: set[_Problem] = set()
    listed: list[FixtureCompetition] = []
    for competition in competitions:
        if competition.code not in results:
            raise ValueError(f"no provider results for {competition.code.value}")
        team_map = team_maps[competition.provider]
        fixtures: list[Fixture] = []
        for item in results[competition.code]:
            if item.kickoff not in window or item.kickoff <= now:
                continue
            home = _team(item.home, competition, team_map, problems)
            away = _team(item.away, competition, team_map, problems)
            if home is None or away is None:
                continue
            fixtures.append(
                Fixture(
                    kickoff=item.kickoff.astimezone(dt.UTC),
                    status=item.status,
                    time_confirmed=item.time_confirmed,
                    matchday=item.matchday,
                    home=home,
                    away=away,
                )
            )
        fixtures.sort(key=lambda f: (f.kickoff, f.home.slug, f.away.slug))
        listed.append(
            FixtureCompetition(
                code=competition.code,
                name=competition.name,
                kind=competition.kind,
                fixtures=fixtures,
            )
        )
    if problems:
        raise TeamMappingError(_describe(problems))
    return FixturesFile(
        generated_at=made.astimezone(dt.UTC),
        window=FixtureWindow(kind=window.kind, start=window.start, end=window.end),
        competitions=listed,
    )


def _team(
    team: ProviderTeam,
    competition: Competition,
    team_map: TeamMap,
    problems: set[_Problem],
) -> FixtureTeam | None:
    code, provider = competition.code.value, team_map.provider
    mapped = team_map.get(team.id)
    if mapped is None:
        problems.add((code, provider, team.id, f"{team.name!r} is not mapped"))
        return None
    if competition.kind is CompetitionKind.LEAGUE and mapped.league is not competition.code:
        wrong = f"{team.name!r} is mapped to {mapped.league.value}, not this league"
        problems.add((code, provider, team.id, wrong))
        return None
    return FixtureTeam(league=mapped.league, slug=mapped.slug, name=mapped.name)


def _describe(problems: set[_Problem]) -> str:
    providers = sorted({provider for _, provider, _, _ in problems})
    files = ", ".join(f"{TEAM_MAPS_DIR}/{p}.json" for p in providers)
    lines = [
        f"  {code} ({provider}): team id {team_id}: {what}"
        for code, provider, team_id, what in sorted(problems)
    ]
    return (
        f"{len(problems)} team(s) in the window need a mapping update in {files}:\n"
        + "\n".join(lines)
        + "\nAdd each with our football-data.co.uk name and slug (as in leagues/{code}.json)."
    )
