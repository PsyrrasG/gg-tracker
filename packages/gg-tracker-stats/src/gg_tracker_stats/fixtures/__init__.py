"""Upcoming fixtures for the current match window (ADR-0015).

- ``windows``: the weekend and midweek windows, in Europe/London time.
- ``competitions``: which competitions we list, and from which provider.
- ``teams``: per provider, a committed mapping from the provider's team ids to our names
  and slugs.
- ``provider``: the interface every fixture provider implements.
- ``football_data_org``: the first provider, football-data.org's v4 API.
- ``build``: turns provider results into the ``fixtures.json`` export model.

Fixtures come from football-data.org (https://www.football-data.org/).
"""
