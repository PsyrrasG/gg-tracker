# gg-tracker-stats

The statistics engine behind [gg-tracker](https://psyrrasg.github.io/gg-tracker/). It
turns [football-data.co.uk](https://www.football-data.co.uk/) CSVs for the Premier
League, La Liga, Serie A and Bundesliga into descriptive GG/NG and goals statistics:

- **Per team:** home and away goals for and against, GG/NG counts and runs, the last
  five results, and how many matches in a row a team has gone without scoring or
  conceding.
- **Per league:** GG %, goals per match, over 2.5 %, the longest and average GG/NG runs,
  and GG % by matchday.
- **A backtest** ("Is a goal ever due?") over every completed season since 2010-11.

It also defines the Pydantic models of gg-tracker's published JSON, which the
[gg-tracker-mcp](https://pypi.org/project/gg-tracker-mcp/) server reads.

## Install

```sh
uv tool install gg-tracker-stats     # or: pip install gg-tracker-stats
gg-tracker --version
```

Python 3.13 or later.

## Command line

```sh
gg-tracker fetch --seasons 2627               # download and cache this season's CSVs
gg-tracker build --season 2627 --out site-data  # write the static JSON
gg-tracker backtest --rule rule.json --seasons 1011-2526
gg-tracker fixtures --out site-data            # this window's fixtures (football-data.org)
gg-tracker --help
```

`fetch` sets a timeout, caches each CSV and pauses between downloads, to be polite to
football-data.co.uk.

`fixtures` writes `fixtures.json` with the upcoming fixtures of the current weekend
(Friday to Monday) or midweek (Tuesday to Thursday) window, in UK time. Use `--window`
to pick one and `--now` to fix the clock. It reads a
[football-data.org](https://www.football-data.org/) API token from the
`FOOTBALL_DATA_ORG_TOKEN` environment variable and makes one request per league, at
least 7 seconds apart.

## As a library

```python
from pathlib import Path

from gg_tracker_stats.loader import load_matches
from gg_tracker_stats.models import League

# A CSV cached by `gg-tracker fetch` (data/raw/<season code>/<league>.csv).
matches = load_matches(Path("data/raw/2627/E0.csv"), League.E0, "2026-27")
```

Every function that computes statistics is pure: matches go in, results come out.

## What the backtest found

A team's recent blanks, clean sheets or NG runs made no useful difference to what
happened in its next match, so no team is ever "due" a goal. Season averages did carry
some signal. Read the full write-up at
[psyrrasg.github.io/gg-tracker](https://psyrrasg.github.io/gg-tracker/).

## Links

- **Live site:** https://psyrrasg.github.io/gg-tracker/
- **Source and issues:** https://github.com/PsyrrasG/gg-tracker
- **License:** MIT

---

*Data: [football-data.co.uk](https://www.football-data.co.uk/), which publishes it for
free, and fixtures from [football-data.org](https://www.football-data.org/)'s free API.
Many thanks. This is descriptive statistics, not betting advice. Past results,
streaks and runs do not tell you what will happen next. If you bet, only stake what you
can afford to lose. For help, visit [BeGambleAware](https://www.begambleaware.org/).*
