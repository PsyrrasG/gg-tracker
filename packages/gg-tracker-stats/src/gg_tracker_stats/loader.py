"""Load football-data.co.uk season CSVs into validated Match models.

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

import csv
import datetime as dt
import os
import re
from pathlib import Path

from pydantic import ValidationError

from gg_tracker_stats.models import League, Match

__all__ = ["OPTIONAL_COLUMNS", "REQUIRED_COLUMNS", "MatchDataError", "load_matches"]

REQUIRED_COLUMNS: tuple[str, ...] = ("Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG")
OPTIONAL_COLUMNS: tuple[str, ...] = ("Time", "HTHG", "HTAG")

_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$")
_TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")
_GOALS_RE = re.compile(r"^\d+$")


class MatchDataError(ValueError):
    """A CSV could not be read into matches. Names the file and line at fault."""

    def __init__(self, path: Path, line: int, detail: str) -> None:
        self.path = path
        self.line = line
        self.detail = detail
        super().__init__(f"{path}, line {line}: {detail}")


def load_matches(path: str | os.PathLike[str], league: League, season: str) -> list[Match]:
    """Read one league-season CSV and return its played matches in file order.

    Rows with no full-time score (unplayed matches, blank padding rows) are skipped.
    Any other problem raises MatchDataError naming the file, line, column and value.
    """
    csv_path = Path(path)
    # utf-8-sig tolerates a leading byte-order mark.
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise MatchDataError(csv_path, 1, "file is empty, expected a header row")
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
        missing = [c for c in REQUIRED_COLUMNS if c not in reader.fieldnames]
        if missing:
            raise MatchDataError(csv_path, 1, f"missing required column(s): {', '.join(missing)}")

        matches: list[Match] = []
        for raw in reader:
            row = {key: (value or "").strip() for key, value in raw.items() if key is not None}
            if not row["FTHG"] and not row["FTAG"]:
                continue
            try:
                matches.append(_parse_row(row, league, season))
            except ValueError as exc:
                raise MatchDataError(csv_path, reader.line_num, _describe(row, exc)) from exc
    return matches


def _parse_row(row: dict[str, str], league: League, season: str) -> Match:
    if row["Div"] != league.value:
        raise ValueError(f"Div is {row['Div']!r}, expected {league.value!r}")
    for column in ("HomeTeam", "AwayTeam"):
        if not row[column]:
            raise ValueError(f"{column} is empty")
    time_text = row.get("Time", "")
    return Match(
        league=league,
        season=season,
        date=_parse_date(row["Date"]),
        kickoff=_parse_time(time_text) if time_text else None,
        home_team=row["HomeTeam"],
        away_team=row["AwayTeam"],
        home_goals=_parse_goals("FTHG", row["FTHG"]),
        away_goals=_parse_goals("FTAG", row["FTAG"]),
        home_ht_goals=_parse_optional_goals("HTHG", row.get("HTHG", "")),
        away_ht_goals=_parse_optional_goals("HTAG", row.get("HTAG", "")),
    )


def _parse_date(text: str) -> dt.date:
    """Parse dd/mm/yyyy or dd/mm/yy (two-digit years follow strptime's %y rules)."""
    found = _DATE_RE.fullmatch(text)
    if found is not None:
        year_format = "%Y" if len(found[3]) == 4 else "%y"
        try:
            return dt.datetime.strptime(text, f"%d/%m/{year_format}").date()
        except ValueError:
            pass
    raise ValueError(f"Date must be a real date as dd/mm/yyyy or dd/mm/yy, got {text!r}")


def _parse_time(text: str) -> dt.time:
    if _TIME_RE.fullmatch(text):
        try:
            return dt.datetime.strptime(text, "%H:%M").time()
        except ValueError:
            pass
    raise ValueError(f"Time must be HH:MM, got {text!r}")


def _parse_goals(column: str, text: str) -> int:
    if not text:
        raise ValueError(f"{column} is empty but the other full-time score is present")
    if not _GOALS_RE.fullmatch(text):
        raise ValueError(f"{column} must be a non-negative whole number, got {text!r}")
    return int(text)


def _parse_optional_goals(column: str, text: str) -> int | None:
    if not text:
        return None
    if not _GOALS_RE.fullmatch(text):
        raise ValueError(f"{column} must be a non-negative whole number, got {text!r}")
    return int(text)


def _describe(row: dict[str, str], exc: ValueError) -> str:
    fixture = f"{row.get('HomeTeam') or '?'} v {row.get('AwayTeam') or '?'}"
    if isinstance(exc, ValidationError):
        reasons = "; ".join(error["msg"] for error in exc.errors())
        return f"invalid match ({fixture}): {reasons}"
    return f"{exc} ({fixture})"
