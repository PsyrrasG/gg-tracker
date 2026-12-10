# ADR-0003: Derive matchdays from the order matches were played

- **Status:** Accepted
- **Date:** 2026-12-08

> Related: [ADR-0001](0001-static-site-build-time-computation.md) (static site,
> build-time computation).

## Context

"GG % by matchday" needs each match assigned to a matchday (round). The
[football-data.co.uk](https://www.football-data.co.uk/) CSVs have no round column, only
the date, kickoff time and teams. Leagues do publish official rounds, but using them
would mean a second data source, more fetching and another format that could change
without warning.

Grouping by calendar date or by weekend doesn't work either. Rounds often span a
Friday to a Monday, midweek rounds sit between weekend ones, and postponed games are
played weeks after the rest of their round.

## Decision

Derive matchdays from the match data alone (`gg_tracker_stats.stats.league.gg_by_matchday`):

1. Order the league-season's matches by date, then kickoff time, then home and away
   team. A missing kickoff sorts first on its day. (The team tie-break was added in
   ADR-0009, so the order no longer depends on CSV row order.)
2. Count each team's games in that order. After a match, each team's count is its
   **game number** for that match.
3. The match's **matchday** is the **later (higher) of the two teams' game numbers**.
4. A matchday is **complete** when every team has played at least that many games.
   Each matchday also reports `teams_done` out of `teams`, so a page can show how far
   an incomplete matchday has got.

Two properties follow and are tested with Hypothesis:

- **No gaps.** The first match in which any team plays its n-th game always lands on
  matchday n, because the opponent can't have played more than n games by then. So
  matchdays run 1, 2, … with at least one match each.
- **Complete matchdays come first.** Complete means "the team with the fewest games
  has played at least n", which holds for every n up to that minimum and for none
  above it. Complete matchdays are therefore always matchdays 1 to k, with any
  incomplete ones after them.

## Consequences

- **No extra data source.** The rule needs only columns we already load and validate.
- **It's an approximation, not the official round.** Derived matchdays line up with
  official rounds when every team plays in round order, as in the 2026-12-03 Premier
  League, Serie A and Bundesliga snapshots: 10, 10 and 9 matches per matchday, all
  complete.
- **Postponed and rearranged games blur it.** When a team falls behind and catches up
  later, its catch-up game is placed by game number, not by its official round.
  Neighbouring matchdays can then hold more or fewer matches than a full round. In the
  La Liga snapshot, matchdays 1 to 4 have 8, 12, 10 and 9 matches rather than 10 each.
  Totals still add up, since every match is counted exactly once.
- **The latest matchdays are often incomplete.** In the La Liga snapshot, matchday 14
  has 18 of 20 teams done and matchday 15 has 4 of 20. Pages should mark incomplete
  matchdays, or leave them out, rather than compare them with full ones.
- **It is order-sensitive.** Wrong dates or kickoff times in the source would move
  matches between matchdays. Two matches at the same date and kickoff are ordered by
  team name (ADR-0009). Before that they kept their file order.
- **It is descriptive only.** GG % by matchday shows how the season has gone. It isn't
  a signal for any future matchday.
- If an official round number becomes available in our data, we can switch to it and
  keep this rule as a fallback. The output field names wouldn't need to change.

---

*This is descriptive statistics, not betting advice. If you bet, only stake what you
can afford to lose. For help, visit [BeGambleAware](https://www.begambleaware.org/).*
