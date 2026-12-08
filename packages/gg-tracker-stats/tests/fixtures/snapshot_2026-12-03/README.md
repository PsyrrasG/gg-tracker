# Snapshot: 2026-27 season up to 2026-12-03

Real match data for the four leagues gg-tracker covers, frozen at one point in the
season so tests have stable inputs.

| File      | League         | Matches |
|-----------|----------------|--------:|
| `E0.csv`  | Premier League |     130 |
| `SP1.csv` | La Liga        |     141 |
| `I1.csv`  | Serie A        |     130 |
| `D1.csv`  | Bundesliga     |      99 |

## Source and credit

All data comes from **[football-data.co.uk](https://www.football-data.co.uk/)**, which
publishes these CSVs for free. Many thanks to them. The files were downloaded on
2026-12-08 with `gg_tracker_stats.fetch.fetch_season("2627")` from
`https://football-data.co.uk/mmz4281/2627/{E0,SP1,I1,D1}.csv`.

## What it is for

The live CSVs change every matchday, so tests can't depend on them. This snapshot gives:

- **Regression tests on real data:** the loader, stats and backtest can be checked
  against known numbers that won't move.
- **Realistic edge cases:** real team names, a UTF-8 byte-order mark, CRLF line endings,
  and the full set of columns, including ones we ignore (odds, shots, cards).

## How it was made

Each file keeps the header and every row whose `Date` is **on or before 2026-12-03**.
Rows dated later were dropped. Kept lines are byte-for-byte copies of the download,
with nothing reformatted or edited. Because the source rows are in date order, each
file is an exact prefix of the downloaded file.

**Do not edit these files by hand.** If you need a newer snapshot, add a new
`snapshot_YYYY-MM-DD/` folder rather than changing this one, because tests pin its
contents.

---

*This is descriptive statistics data, not betting advice. Past results, streaks and
runs do not tell you what will happen next. If you bet, only stake what you can afford
to lose. For help, visit [BeGambleAware](https://www.begambleaware.org/).*
