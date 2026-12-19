"""Which competitions we list fixtures for, and where they come from (ADR-0015).

The committed ``competitions.json`` maps our code to a provider and that provider's
competition code. Adding a league or a cup (say the Champions League), or moving one to
another provider, means changing that file and the provider's team mapping, not the code
that builds ``fixtures.json``.
"""

from enum import StrEnum
from importlib.resources import files
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gg_tracker_stats.models import League

__all__ = [
    "PACKAGE",
    "Competition",
    "CompetitionKind",
    "ProviderName",
    "load_competitions",
]

PACKAGE: Final = "gg_tracker_stats.fixtures"
"""Where the committed config and team mappings live (package data)."""

ProviderName = Literal["football-data.org"]
"""Every provider we have code for. A config naming another one fails to load."""


class CompetitionKind(StrEnum):
    LEAGUE = "league"
    CUP = "cup"


class Competition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: League = Field(description="Our code, the football-data.co.uk division code.")
    name: str = Field(min_length=1)
    kind: CompetitionKind
    provider: ProviderName
    provider_code: str = Field(min_length=1, description="The provider's code for it.")


class _CompetitionsConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competitions: list[Competition] = Field(min_length=1)

    @field_validator("competitions")
    @classmethod
    def _unique_codes(cls, value: list[Competition]) -> list[Competition]:
        codes = [c.code for c in value]
        duplicates = sorted({c.value for c in codes if codes.count(c) > 1})
        if duplicates:
            raise ValueError(f"competition codes listed more than once: {', '.join(duplicates)}")
        return value


def load_competitions(text: str | None = None) -> list[Competition]:
    """The competitions in config order: from ``text`` if given, else the committed file."""
    if text is None:
        text = files(PACKAGE).joinpath("competitions.json").read_text("utf-8")
    return _CompetitionsConfig.model_validate_json(text).competitions
