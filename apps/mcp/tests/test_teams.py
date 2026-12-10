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


@pytest.mark.parametrize(
    ("code", "query", "team"),
    [
        # Full names: the football-data.co.uk name is inside what was typed.
        ("E0", "Tottenham Hotspur", "Tottenham"),
        ("E0", "Leeds United", "Leeds"),
        ("E0", "Brighton & Hove Albion", "Brighton"),
        ("E0", "AFC Bournemouth", "Bournemouth"),
        ("SP1", "Celta Vigo", "Celta"),
        ("SP1", "Real Betis", "Betis"),
        ("SP1", "Rayo Vallecano", "Vallecano"),
        ("SP1", "Deportivo La Coruña", "La Coruna"),
        ("SP1", "Racing Santander", "Santander"),
        ("SP1", "Athletic Club", "Ath Bilbao"),
        ("I1", "AC Milan", "Milan"),
        ("I1", "AS Roma", "Roma"),
        ("I1", "SSC Napoli", "Napoli"),
        ("D1", "VfB Stuttgart", "Stuttgart"),
        ("D1", "TSG Hoffenheim", "Hoffenheim"),
        ("D1", "Bayer Leverkusen", "Leverkusen"),
        ("D1", "1. FC Köln", "FC Koln"),
        ("D1", "Mainz 05", "Mainz"),
        ("D1", "Hamburger SV", "Hamburg"),
        ("D1", "Gladbach", "M'gladbach"),
    ],
)
def test_finds_teams_by_their_full_names(code: str, query: str, team: str) -> None:
    assert find(code, query) == team


@pytest.mark.parametrize(
    ("code", "query", "suggestions"),
    [
        # An abbreviation shared by two clubs suggests exactly those clubs.
        ("E0", "Manchester", ("Man City", "Man United")),
        ("SP1", "Atletico", ("Ath Bilbao", "Ath Madrid")),
        ("SP1", "Atlético", ("Ath Bilbao", "Ath Madrid")),
        # Two names inside the query: ask, don't pick.
        ("I1", "Inter Milan", ("Inter", "Milan")),
    ],
)
def test_ambiguous_abbreviations_suggest_exactly_the_matching_clubs(
    code: str, query: str, suggestions: tuple[str, ...]
) -> None:
    with pytest.raises(TeamNotFound) as info:
        find(code, query)
    assert info.value.suggestions == suggestions


@pytest.mark.parametrize(("code", "query"), [("SP1", "Real"), ("E0", "City"), ("D1", "FC")])
def test_generic_words_are_never_matched_to_one_team(code: str, query: str) -> None:
    with pytest.raises(TeamNotFound):
        find(code, query)


@pytest.mark.parametrize("code", ["E0", "SP1", "I1", "D1"])
def test_every_team_still_finds_itself(code: str) -> None:
    for t in league(code).teams:
        assert find(code, t.team) == t.team
        if t.slug:
            assert find(code, t.slug) == t.team
