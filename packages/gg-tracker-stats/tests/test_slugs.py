"""Tests for team URL slugs (ADR-0009)."""

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gg_tracker_stats.slugs import SLUG_PATTERN, slugify, team_slugs


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Arsenal", "arsenal"),
        ("Nott'm Forest", "nottm-forest"),
        ("Nott\u2019m Forest", "nottm-forest"),  # a curly apostrophe
        ("M'gladbach", "mgladbach"),
        ("Man United", "man-united"),
        ("Schalke 04", "schalke-04"),
        ("Ath Madrid", "ath-madrid"),
        ("Çorum", "corum"),
        ("Atlético  Madrid", "atletico-madrid"),
        ("FC Köln", "fc-koln"),
        ("  Brighton & Hove Albion ", "brighton-hove-albion"),
        ("St. Pauli", "st-pauli"),
        ("Ω", "team"),
    ],
)
def test_slugify(name: str, slug: str) -> None:
    assert slugify(name) == slug


def test_clashes_get_numbered_in_name_order() -> None:
    slugs = team_slugs(["Nottm Forest", "Nott'm Forest", "Nott-m Forest", "Arsenal"])
    assert slugs == {
        "Arsenal": "arsenal",
        "Nott'm Forest": "nottm-forest",
        "Nott-m Forest": "nott-m-forest",
        "Nottm Forest": "nottm-forest-2",
    }


def test_a_numbered_slug_never_takes_one_already_used() -> None:
    slugs = team_slugs(["A 2", "A", "A!"])
    assert slugs == {"A": "a", "A 2": "a-2", "A!": "a-3"}


def test_duplicates_in_the_input_are_one_team() -> None:
    assert team_slugs(["Arsenal", "Arsenal"]) == {"Arsenal": "arsenal"}


@given(st.lists(st.text(min_size=1, max_size=20), max_size=30))
def test_slugs_are_well_formed_unique_and_order_independent(names: list[str]) -> None:
    slugs = team_slugs(names)
    assert set(slugs) == set(names)
    assert len(set(slugs.values())) == len(slugs)
    assert all(re.fullmatch(SLUG_PATTERN, s) for s in slugs.values())
    assert team_slugs(reversed(names)) == slugs
