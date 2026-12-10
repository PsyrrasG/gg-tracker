# MCP tool evals

Scripted questions for the `gg-tracker-mcp` server. Each one is answered by Claude Code
running headless, then graded by code. No model grades another model. Grading checks:

- **Tool selection:** Claude called the tools the case expects, at least the expected
  number of times. Extra calls are allowed.
- **Answer checks:** the final answer contains the expected numbers (within a tolerance),
  names or wording, and none of the forbidden phrases (for example, saying a team is "due").

| File | What it is |
|---|---|
| `cases.yaml` | 10 cases, one per category: team lookup, league overview, screening, multi-league comparison, matchday completeness, findings, a typo, an ambiguous team name, an unsupported league, and a prediction trap |
| `derive.py` | Reads every expected value from the golden fixture files. `cases.yaml` refers to the values by key and has no numbers typed in |
| `grading.py` | Deterministic grading (pure functions) |
| `run.py` | Runs the cases with `claude -p` and writes the report |
| `results/<date>.md` | Committed reports: pass/fail per case, accuracy, failures with excerpts |
| `tests/` | Unit tests for grading, derivation and transcript parsing. They make no Claude calls and run in CI with `uv run pytest` |

## Running it

> **This uses your Claude plan.** Each case is one short Claude Code session (about
> 17k input tokens, mostly cached, and under 1.5k output tokens with Haiku). A full run
> is 10 sessions. Nothing here runs in CI.

```bash
uv run python evals/derive.py                       # show the expected values (free)
uv run python evals/run.py                          # all cases once, smallest model (haiku)
uv run python evals/run.py --only typo,screening    # re-run selected cases
uv run python evals/run.py --model sonnet           # another model
uv run python evals/run.py --repeat 3               # N runs per case, for a final check
```

You need the `claude` CLI, logged in (`claude` once interactively), and `uv sync` run.
Reports go to `evals/results/<date>.md`. A run with `--only` writes
`<date>-<case ids>.md`, so it doesn't overwrite the full report. The raw stream-json
transcripts go to `evals/.transcripts/` (gitignored) for debugging.

### How a case runs

```
claude -p "<question>" --model haiku --output-format stream-json --verbose \
  --mcp-config '<gg-tracker only, GG_TRACKER_DATA_URL=<temp copy of the golden data>>' \
  --strict-mcp-config --tools "" --allowedTools mcp__gg-tracker --permission-mode dontAsk \
  --setting-sources "" --disable-slash-commands --no-session-persistence
```

- **Only the gg-tracker server is loaded.** There are no built-in tools and no other MCP
  servers, and your own settings are not loaded.
- **It runs in an empty temp directory,** so this repo's CLAUDE.md doesn't reach the model.
- **It reads the golden data, not the live site.** The server reads the 2026-27 snapshot
  up to 2026-12-03 through `GG_TRACKER_DATA_URL`, so the expected values never move.
- **Turn limit:** `claude --help` lists no max-turns flag, so `run.py` counts assistant
  turns in the transcript and stops a session after `--max-turns` (default 4). A session
  stopped this way is graded as failed.
- **No `--bare`:** it would isolate runs further, but it accepts only an API key, not a
  Claude plan login.

## Adding a case

Add an entry to `cases.yaml`. If it needs a new expected value, derive it in `derive.py`
and refer to it by key: `number: key` (with `tol`), `teams: key`, or `{key}` inside
`question`, `text` or `regex`. The test `test_the_real_cases_cover_ten_categories_and_use_only_derived_values`
checks that every key exists and every regex compiles, without calling Claude.

---

*Data: [football-data.co.uk](https://www.football-data.co.uk/), with thanks. gg-tracker
is descriptive statistics, not betting advice: streaks and droughts don't predict the next
match, and no team is ever "due". If you gamble, only stake what you can afford to lose.
For support, visit [BeGambleAware](https://www.begambleaware.org/).*
