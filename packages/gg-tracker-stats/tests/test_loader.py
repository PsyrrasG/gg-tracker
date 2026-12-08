"""Tests for gg_tracker_stats.loader: reading football-data.co.uk CSVs."""

import csv
import tempfile
from datetime import date, time
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gg_tracker_stats.loader import MatchDataError, load_matches
from gg_tracker_stats.models import League, Match

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = FIXTURES / "E0_sample.csv"
MALFORMED = FIXTURES / "E0_malformed.csv"

HEADER = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG"


def write_csv(directory: Path, *lines: str, name: str = "E0.csv") -> Path:
    path = directory / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --- The hand-made sample -----------------------------------------------------


def test_sample_loads_played_matches_in_file_order() -> None:
    matches = load_matches(SAMPLE, League.E0, "2024-25")
    assert [(m.home_team, m.away_team) for m in matches] == [
        ("Man United", "Fulham"),
        ("Ipswich", "Liverpool"),
        ("Arsenal", "Wolves"),
        ("Everton", "Brighton"),
        ("Bournemouth", "Newcastle"),
    ]


def test_sample_first_row_is_fully_parsed() -> None:
    first = load_matches(SAMPLE, League.E0, "2024-25")[0]
    assert first == Match(
        league=League.E0,
        season="2024-25",
        date=date(2024, 8, 16),
        kickoff=time(20, 0),
        home_team="Man United",
        away_team="Fulham",
        home_goals=1,
        away_goals=0,
        home_ht_goals=0,
        away_ht_goals=0,
    )


def test_unplayed_match_is_skipped() -> None:
    matches = load_matches(SAMPLE, League.E0, "2024-25")
    assert all(m.home_team != "Nott'm Forest" for m in matches)


def test_two_digit_year_is_parsed() -> None:
    arsenal = load_matches(SAMPLE, League.E0, "2024-25")[2]
    assert arsenal.date == date(2024, 8, 17)


def test_missing_kickoff_time_is_none() -> None:
    arsenal = load_matches(SAMPLE, League.E0, "2024-25")[2]
    assert arsenal.kickoff is None


def test_missing_half_time_score_is_none() -> None:
    bournemouth = load_matches(SAMPLE, League.E0, "2024-25")[-1]
    assert bournemouth.home_ht_goals is None
    assert bournemouth.away_ht_goals is None
    assert bournemouth.is_gg


def test_league_and_season_come_from_the_arguments() -> None:
    matches = load_matches(SAMPLE, League.E0, "2024-25")
    assert {(m.league, m.season) for m in matches} == {(League.E0, "2024-25")}


def test_path_may_be_a_string() -> None:
    assert len(load_matches(str(SAMPLE), League.E0, "2024-25")) == 5


# --- Malformed data fails loudly, naming the row ------------------------------


def test_malformed_fixture_names_file_line_and_value() -> None:
    with pytest.raises(MatchDataError) as exc_info:
        load_matches(MALFORMED, League.E0, "2024-25")
    error = exc_info.value
    assert error.line == 3
    message = str(error)
    assert "E0_malformed.csv" in message
    assert "line 3" in message
    assert "FTHG" in message
    assert "'two'" in message


def test_match_data_error_is_a_value_error() -> None:
    assert issubclass(MatchDataError, ValueError)


@pytest.mark.parametrize(
    ("row", "fragment"),
    [
        pytest.param("E0,2024-08-16,20:00,A,B,1,0,0,0", "Date", id="iso-date"),
        pytest.param("E0,31/02/2024,20:00,A,B,1,0,0,0", "Date", id="impossible-date"),
        pytest.param("E0,16/08/2024,8pm,A,B,1,0,0,0", "Time", id="bad-time"),
        pytest.param("E0,16/08/2024,25:00,A,B,1,0,0,0", "Time", id="impossible-time"),
        pytest.param("E0,16/08/2024,20:00,A,B,1.5,0,0,0", "FTHG", id="fractional-goals"),
        pytest.param("E0,16/08/2024,20:00,A,B,-1,0,0,0", "FTHG", id="negative-goals"),
        pytest.param("E0,16/08/2024,20:00,A,B,1,,0,0", "FTAG", id="half-a-score"),
        pytest.param("E0,16/08/2024,20:00,A,B,1,0,x,0", "HTHG", id="bad-ht-goals"),
        pytest.param("E0,16/08/2024,20:00,,B,1,0,0,0", "HomeTeam", id="empty-home-team"),
        pytest.param("SP1,16/08/2024,20:00,A,B,1,0,0,0", "Div", id="wrong-league"),
        pytest.param("E0,16/08/2024,20:00,A,A,1,0,0,0", "line 2", id="team-plays-itself"),
        pytest.param("E0,16/08/2024,20:00,A,B,1,0,2,0", "line 2", id="ht-exceeds-ft"),
    ],
)
def test_malformed_row_raises_with_row_details(tmp_path: Path, row: str, fragment: str) -> None:
    path = write_csv(tmp_path, HEADER, row)
    with pytest.raises(MatchDataError) as exc_info:
        load_matches(path, League.E0, "2024-25")
    assert exc_info.value.line == 2
    assert "line 2" in str(exc_info.value)
    assert fragment in str(exc_info.value)


@pytest.mark.parametrize("column", ["Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
def test_missing_required_column_is_schema_drift(tmp_path: Path, column: str) -> None:
    header = ",".join(c for c in HEADER.split(",") if c != column)
    path = write_csv(tmp_path, header)
    with pytest.raises(MatchDataError, match=column):
        load_matches(path, League.E0, "2024-25")


def test_optional_columns_may_be_absent(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path,
        "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG",
        "E0,16/08/2024,A,B,2,1",
    )
    [match] = load_matches(path, League.E0, "2024-25")
    assert match.kickoff is None
    assert match.home_ht_goals is None


def test_empty_file_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "E0.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(MatchDataError, match="header"):
        load_matches(path, League.E0, "2024-25")


def test_header_only_file_gives_no_matches(tmp_path: Path) -> None:
    assert load_matches(write_csv(tmp_path, HEADER), League.E0, "2024-25") == []


def test_utf8_byte_order_mark_is_tolerated(tmp_path: Path) -> None:
    path = tmp_path / "E0.csv"
    path.write_text(f"{HEADER}\nE0,16/08/2024,20:00,Köln,B,1,0,0,0\n", encoding="utf-8-sig")
    [match] = load_matches(path, League.E0, "2024-25")
    assert match.home_team == "Köln"


def test_whitespace_around_values_is_stripped(tmp_path: Path) -> None:
    path = write_csv(tmp_path, HEADER, "E0, 16/08/2024 , 20:00 , Arsenal , Wolves , 2 , 0 , , ")
    [match] = load_matches(path, League.E0, "2024-25")
    assert (match.home_team, match.home_goals, match.home_ht_goals) == ("Arsenal", 2, None)


# --- Property: writing matches out and loading them back is lossless ----------

TEAMS = ["Arsenal", "Nott'm Forest", "Ath Madrid", "Köln", "Inter", "Man City", "Verona"]


@st.composite
def matches(draw: st.DrawFn) -> Match:
    home_team, away_team = draw(
        st.lists(st.sampled_from(TEAMS), min_size=2, max_size=2, unique=True)
    )
    home_goals = draw(st.integers(0, 9))
    away_goals = draw(st.integers(0, 9))
    has_ht = draw(st.booleans())
    return Match(
        league=League.E0,
        season="2024-25",
        date=draw(st.dates(min_value=date(1993, 1, 1), max_value=date(2099, 12, 31))),
        kickoff=draw(st.none() | st.builds(time, st.integers(0, 23), st.integers(0, 59))),
        home_team=home_team,
        away_team=away_team,
        home_goals=home_goals,
        away_goals=away_goals,
        home_ht_goals=draw(st.integers(0, home_goals)) if has_ht else None,
        away_ht_goals=draw(st.integers(0, away_goals)) if has_ht else None,
    )


def to_row(match: Match) -> list[str]:
    def opt(value: int | None) -> str:
        return "" if value is None else str(value)

    return [
        match.league.value,
        match.date.strftime("%d/%m/%Y"),
        "" if match.kickoff is None else match.kickoff.strftime("%H:%M"),
        match.home_team,
        match.away_team,
        str(match.home_goals),
        str(match.away_goals),
        opt(match.home_ht_goals),
        opt(match.away_ht_goals),
    ]


@given(st.lists(matches(), max_size=20))
def test_csv_round_trip_is_lossless(original: list[Match]) -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "E0.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(HEADER.split(","))
            writer.writerows(to_row(m) for m in original)
        assert load_matches(path, League.E0, "2024-25") == original
