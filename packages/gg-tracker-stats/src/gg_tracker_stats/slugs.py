"""URL slugs for team names, unique within a league (ADR-0009).

Slugs are made here only, never in the site: the site reads them from the JSON. A slug
is lowercase ASCII words joined by hyphens: accents are folded (NFKD), apostrophes are
dropped ("Nott'm Forest" -> "nottm-forest") and any other run of characters that are not
letters or digits becomes one hyphen. A slug depends only on the team's name, so it is
stable for as long as football-data.co.uk keeps that name.
"""

import re
import unicodedata
from collections.abc import Iterable

__all__ = ["SLUG_PATTERN", "slugify", "team_slugs"]

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
"""What every slug matches; also enforced by the export models' schemas."""

_APOSTROPHES = re.compile(r"['\u2019\u2018`]")
_SEPARATORS = re.compile(r"[^a-z0-9]+")
_FALLBACK = "team"


def slugify(name: str) -> str:
    """The base slug for one name. Names with no ASCII letters or digits give "team"."""
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    words = _SEPARATORS.sub("-", _APOSTROPHES.sub("", folded.lower())).strip("-")
    return words or _FALLBACK


def team_slugs(names: Iterable[str]) -> dict[str, str]:
    """A unique slug for each distinct name.

    Names are taken in sorted order. When two names give the same base slug, the first
    keeps it and later ones get "-2", "-3", ... (skipping any slug already taken), so
    the result depends only on the set of names.
    """
    taken: set[str] = set()
    slugs: dict[str, str] = {}
    for name in sorted(set(names)):
        base = slugify(name)
        slug, n = base, 1
        while slug in taken:
            n += 1
            slug = f"{base}-{n}"
        taken.add(slug)
        slugs[name] = slug
    return slugs
