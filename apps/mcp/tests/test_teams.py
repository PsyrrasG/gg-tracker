import pytest

from gg_tracker_mcp.teams import TeamNotFound, match_team

from .mcp_golden import league


def find(code: str, query: str) -> str:
    teams = league(code).teams
    names = [t.team for t in teams]
    return names[match_team(query, names, [t.slug for t in teams], code)]


@pytest.mark.parametrize(
    ("code", "query", "team"),
    [
        ("E0", "Arsenal", "Arsenal"),
        ("E0", "nottm-forest", "Nott'm Forest"),
        ("E0", "nottm forest", "Nott'm Forest"),
        ("E0", "NOTT'M FOREST", "Nott'm Forest"),
        ("E0", "Nottingham Forest", "Nott'm Forest"),
        ("E0", "Manchester City", "Man City"),
        ("E0", "Manchester Utd", "Man United"),
        ("E0", "palace", "Crystal Palace"),
        ("SP1", "Atlético Madrid", "Ath Madrid"),
        ("SP1", "Athletic Bilbao", "Ath Bilbao"),
        ("SP1", "Real Sociedad", "Sociedad"),
        ("SP1", "Espanyol", "Espanol"),
        ("D1", "Borussia Mönchengladbach", "M'gladbach"),
        ("D1", "Eintracht Frankfurt", "Ein Frankfurt"),
        ("D1", "Bayern München", "Bayern Munich"),
        ("I1", "Internazionale", "Inter"),
    ],
)
def test_finds_teams(code: str, query: str, team: str) -> None:
    assert find(code, query) == team


def test_ambiguous_query_suggests_instead_of_guessing() -> None:
    with pytest.raises(TeamNotFound) as info:
        find("E0", "Man")
    assert set(info.value.suggestions) >= {"Man City", "Man United"}
    assert "Did you mean" in str(info.value)


def test_typo_suggests_the_closest_names() -> None:
    with pytest.raises(TeamNotFound) as info:
        find("E0", "Arsenul")
    assert info.value.suggestions[0] == "Arsenal"


def test_nothing_close_lists_the_teams() -> None:
    with pytest.raises(TeamNotFound) as info:
        find("I1", "zzzzzz")
    assert info.value.suggestions == ()
    assert "Teams: Atalanta, Bologna" in str(info.value)


def test_short_substrings_are_not_accepted() -> None:
    with pytest.raises(TeamNotFound):
        find("E0", "ar")
