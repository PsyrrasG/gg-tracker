"""Find a team in a league from what a person (or model) typed.

Exact matches on the name or slug win, then the same after normalising (case, accents,
punctuation: "nottm forest" finds "Nott'm Forest"), then a single team whose normalised
name contains the query ("palace" finds "Crystal Palace", "atletico madrid" finds
"Ath Madrid"), then a single team whose name is inside the query ("Tottenham Hotspur"
finds "Tottenham", "AC Milan" finds "Milan"). A query made only of generic words ("City",
"Real") never picks a team. Anything else is an error that suggests the closest names
(for "Manchester": Man City, Man United), so the caller can ask again. Nothing is guessed
silently.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

__all__ = ["ABBREVIATIONS", "TeamNotFound", "expand", "match_team", "normalise"]

MAX_SUGGESTIONS: Final = 3
# Words shared by many clubs: a query of only these never picks one team.
GENERIC_WORDS: Final = frozenset(
    {"ac", "afc", "as", "city", "club", "fc", "man", "real", "sc", "ssc", "united"}
)
# A team name this short is too likely to appear inside an unrelated query.
MIN_INSIDE_QUERY: Final = 4


@dataclass(frozen=True)
class TeamNotFound(Exception):
    query: str
    league: str
    suggestions: tuple[str, ...]
    teams: tuple[str, ...]

    def __str__(self) -> str:
        if self.suggestions:
            hint = f"Did you mean: {', '.join(self.suggestions)}?"
        else:
            hint = f"Teams: {', '.join(self.teams)}."
        return f"No team matching {self.query!r} in the {self.league}. {hint}"


# football-data.co.uk abbreviates some names; map the long forms people type onto them.
# Whole words only, after accents are removed: "Manchester City" -> "man city".
ABBREVIATIONS: Final = {
    "athletic club": "ath bilbao",  # before "athletic", which also means Ath Madrid's "ath"
    "manchester": "man",
    "utd": "united",
    "nottingham": "nottm",
    "atletico": "ath",
    "athletic": "ath",
    "eintracht": "ein",
    "monchengladbach": "mgladbach",
    "borussia": "",
    "cologne": "koln",
    "munchen": "munich",
    "internazionale": "inter",
    "rayo": "",
    "deportivo": "",
    "espanyol": "espanol",
    "real sociedad": "sociedad",
    "racing": "",
}


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def normalise(text: str) -> str:
    """Lower case, no accents, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", _plain(text))


def expand(text: str) -> str:
    """normalise() after mapping long forms onto football-data.co.uk's abbreviations."""
    words = re.sub(r"[^a-z0-9 ]", "", _plain(text)).split()
    joined = " ".join(words)
    for long, short in ABBREVIATIONS.items():
        joined = re.sub(rf"\b{long}\b", short, joined)
    return normalise(joined)


def match_team(query: str, names: Sequence[str], slugs: Sequence[str | None], league: str) -> int:
    """The index of the team `query` names, or TeamNotFound with suggestions."""
    q = query.strip()
    for i, (name, slug) in enumerate(zip(names, slugs, strict=True)):
        if q in (name, slug):
            return i
    nq = normalise(q)
    keys = [normalise(n) for n in names]
    eq = expand(q)
    if eq and eq != nq:
        expanded = [i for i, k in enumerate(keys) if k == eq]
        if len(expanded) == 1:
            return expanded[0]
    slug_keys = [normalise(s) if s else "" for s in slugs]
    if nq:
        exact = [i for i, (k, s) in enumerate(zip(keys, slug_keys, strict=True)) if nq in (k, s)]
        if len(exact) == 1:
            return exact[0]
    # Candidates by containment, on the typed and the expanded query ("manchester" -> "man").
    queries = [x for x in dict.fromkeys((nq, eq)) if len(x) >= 3]
    contains = [i for i, k in enumerate(keys) if any(x in k for x in queries)]
    inside = [
        i for i, k in enumerate(keys) if len(k) >= MIN_INSIDE_QUERY and any(k in x for x in queries)
    ]
    if not _generic(q):
        if len(contains) == 1:
            return contains[0]
        if not contains and len(inside) == 1:
            return inside[0]
    hits = contains or inside
    if len(hits) > 1:
        suggestions = [names[i] for i in hits]
    else:
        close = difflib.get_close_matches(nq, keys, n=MAX_SUGGESTIONS, cutoff=0.5) if nq else []
        by_key = dict(zip(keys, names, strict=True))
        suggestions = [by_key[k] for k in close]
        suggestions += [names[i] for i in contains if names[i] not in suggestions]
    raise TeamNotFound(q, league, tuple(suggestions[:MAX_SUGGESTIONS]), tuple(names))


def _generic(query: str) -> bool:
    """The query is only words like "City" or "Real" that many clubs share."""
    words = re.sub(r"[^a-z0-9 ]", " ", _plain(query)).split()
    return bool(words) and all(w in GENERIC_WORDS for w in words)
