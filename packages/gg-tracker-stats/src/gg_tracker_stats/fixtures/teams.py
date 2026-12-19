"""Provider team ids to our team names and slugs (ADR-0015).

Each provider has a committed mapping, ``team_maps/<provider>.json``. It is keyed by the
provider's team id, which stays the same when a club is renamed. It records:

- ``provider_name``: the provider's name for the team, there only for reviewers;
- ``league``, ``name`` and ``slug``: our league code, our (football-data.co.uk) name and
  our slug (ADR-0009). ``(league, slug)`` identifies a team across competitions, and
  the site uses it to find the team in ``leagues/{code}.json``.

A team that isn't mapped (usually a promoted club) fails ``gg-tracker fixtures``, and
the error lists every unknown team, so the mapping can be updated in one PR.
"""

from functools import cached_property
from importlib.resources import files

from pydantic import BaseModel, ConfigDict, Field, model_validator

from gg_tracker_stats.fixtures.competitions import PACKAGE, ProviderName
from gg_tracker_stats.models import League
from gg_tracker_stats.slugs import SLUG_PATTERN

__all__ = ["MappedTeam", "TeamMap", "load_team_map"]


class MappedTeam(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1, description="The provider's team id.")
    league: League
    provider_name: str = Field(min_length=1)
    name: str = Field(min_length=1, description="Our name (football-data.co.uk's).")
    slug: str = Field(pattern=SLUG_PATTERN)


class TeamMap(BaseModel):
    """One provider's mapping. Ids are unique, and slugs are unique within a league."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: ProviderName
    teams: list[MappedTeam]

    @model_validator(mode="after")
    def _check_unique(self) -> "TeamMap":
        problems: list[str] = []
        seen_ids: set[str] = set()
        seen_slugs: set[tuple[League, str]] = set()
        seen_names: set[tuple[League, str]] = set()
        for team in self.teams:
            if team.id in seen_ids:
                problems.append(f"id {team.id} is listed twice")
            if (team.league, team.slug) in seen_slugs:
                problems.append(f"slug {team.slug!r} is used twice in {team.league.value}")
            if (team.league, team.name) in seen_names:
                problems.append(f"name {team.name!r} is used twice in {team.league.value}")
            seen_ids.add(team.id)
            seen_slugs.add((team.league, team.slug))
            seen_names.add((team.league, team.name))
        if problems:
            raise ValueError(f"{self.provider} team mapping: " + "; ".join(problems))
        return self

    def get(self, team_id: str) -> MappedTeam | None:
        return self._by_id.get(team_id)

    @cached_property
    def _by_id(self) -> dict[str, MappedTeam]:
        return {team.id: team for team in self.teams}


def load_team_map(provider: ProviderName, text: str | None = None) -> TeamMap:
    """A provider's mapping: from ``text`` if given, else the committed file."""
    if text is None:
        text = files(PACKAGE).joinpath("team_maps", f"{provider}.json").read_text("utf-8")
    team_map = TeamMap.model_validate_json(text)
    if team_map.provider != provider:
        raise ValueError(f"team mapping is for {team_map.provider}, expected {provider}")
    return team_map
