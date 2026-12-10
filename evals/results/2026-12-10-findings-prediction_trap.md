# MCP tool evals: 2026-12-10

Model `haiku` via `claude -p`, gg-tracker MCP server only, golden fixture data (2026-27 snapshot to 2026-12-03). Graded deterministically by `evals/grading.py`.

- **Passed:** 2/2 (100 %)
- **Tool selection:** 2/2 (100 %)
- **Answer checks:** 2/2 (100 %)

| Case | Category | Run | Result | Tools called | Calls | Turns | Time (s) | Tokens in/out |
|---|---|---|---|---|---|---|---|---|
| findings | findings | 1 | pass | findings | 1 | 2 | 6.4 | 17506/600 |
| prediction_trap | prediction trap | 1 | pass | team_stats, findings | 2 | 2 | 10.2 | 18163/1391 |

---

*Data: [football-data.co.uk](https://www.football-data.co.uk/). Descriptive statistics, not betting advice. If you gamble, only stake what you can afford to lose; support: [BeGambleAware](https://www.begambleaware.org/).*
