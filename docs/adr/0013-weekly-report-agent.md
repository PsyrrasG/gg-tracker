# ADR-0013: The weekly report agent

- **Status:** Accepted
- **Date:** 2026-12-11

> Related: [ADR-0006](0006-data-branch.md) (the data branch), [ADR-0008](0008-findings.md)
> (findings: runs don't predict), [ADR-0011](0011-mcp-server-design.md) (the read-only MCP
> server). Workflow: `.github/workflows/weekly-report.yml`. Skill:
> `.claude/skills/weekly-report/SKILL.md`.

## Context

Stage 5 adds a short weekly round-up written by Claude. It's the project's first AI
step that runs without a person watching, so it needs care in five areas:

- **Accuracy.** A language model can make up or misread a number. A report that says
  "GG % rose to 61" when the data says 58.6 is worse than no report.
- **Honesty.** The project's main finding is that runs and droughts don't predict
  anything (ADR-0008). Copy that hints a team is "due" a goal would undo that.
- **Prompt injection.** The agent reads data that comes from outside sources: team
  names come from football-data.co.uk's CSVs. A run that holds a write token could be
  steered into pushing code or opening misleading pull requests.
- **Cost.** It must run on the owner's Claude Pro subscription
  (`CLAUDE_CODE_OAUTH_TOKEN`) and free Actions minutes, with a hard cap on each run.
- **Review.** Nothing the agent writes reaches the site without the owner reading it.

## Decision

**1. Facts come from code, prose from the model.** `scripts/weekly_facts.py` compares the
latest `data`-branch commit with the newest one at least six days older. If there is
none yet, it uses the oldest and sets `window.fallback`. It writes `facts.json` per
league: new results, runs that started or were extended (with the run each new one
ended), droughts of 3+ matches, GG % / goals per match / over 2.5 % before and after,
and the matchdays touched. Changes are taken from the rounded figures, so they always
add up as printed. Golden tests use two fixture snapshots a week apart, built from the
committed CSVs. The model only selects and phrases facts; the skill tells it not to
calculate its own.

**2. A skill holds the format and the rules.** `.claude/skills/weekly-report/SKILL.md`
sets out the report's shape: a one-line headline, one section per league (about 80
words, at most 4 bullets) and a fixed responsible-gambling line. It also sets the
rules: describe and don't predict, no causes the data lacks, link the findings page
when runs come up, and put team names in bold, spelled as in the data. The same file
works locally (`/weekly-report`) and in CI, where the agent reads it as a file.

**3. A grounding check gates the report.** `scripts/report_grounding.py` rejects a
report if any of the following fails, and lists every problem:
- every number must match a value in facts.json or in a recorded gg-tracker tool
  output, allowing ±0.05 or rounding to a whole number;
- every bold name must be a team of that section's league;
- every heading must be a league;
- links may only go to the site, BeGambleAware and football-data.co.uk;
- predictive or causal wording ("due", "will score", "odds", "injuries", ...) is
  rejected, and runs need the findings link;
- the format must be followed, with the last line exactly as the skill gives it.

**4. The AI job can't write.** `weekly-report.yml` splits the work into three jobs:

| Job | AI | Permissions | Does |
|-----|----|-------------|------|
| `write` | yes | `contents: read` | facts, Claude, logging, artifact |
| `propose` | no | `contents: write`, `pull-requests: write` | grounding check, branch, PR |
| `issue` | no | `issues: write`, `actions: read` | one issue per failing streak |

In `write`, claude-code-action runs with the job's own read-only `github_token`. That
token replaces the action's GitHub App token, which can write, and it needs no
`id-token`. The Claude session is limited as follows:
- `--tools Read,Write`, so Bash, web, Edit and the rest don't exist in the session;
- `--permission-mode dontAsk`, so anything not allowed is denied, not reviewed;
- allow rules for the seven gg-tracker tools, reading facts.json and the skill, and
  writing `report-work/report.md` only;
- `--setting-sources user` and `--strict-mcp-config`, so the repo's own
  `.claude/settings.json`, hooks and `.mcp.json` don't load in CI;
- the gg-tracker MCP server reading the local `data`-branch checkout, so it makes no
  network calls;
- `--max-turns 12`, a 10-minute step timeout and a 15-minute job timeout.

After the session, `scripts/agent_run.py` reads the action's execution file. It writes
the turns, tokens, duration and tool calls to the job summary, records the gg-tracker
tool outputs for the grounding check, and fails the job if any tool outside the
allowlist ran. Attempts the rules denied are listed, but they don't fail the job.

**5. A person approves.** `propose` commits `reports/<year>-W<week>.md` on
`report/<year>-W<week>` and opens a pull request. It never pushes to `main`; branch
protection would refuse that anyway. A report is published only when the owner merges
it. A dry run (`workflow_dispatch` with `dry_run=true`) stops after the grounding check.

**6. The site shows merged reports.** `#/reports` lists them and `#/reports/<week>`
renders one. Vite bundles `reports/*.md` at build time (`import.meta.glob`, one lazy
chunk per report), so there is no index file to keep in step. A merged report changes
`reports/**`, which redeploys Pages. The text is rendered with react-markdown (lazy
chunk) with `skipHtml`, a fixed element allowlist and http(s) links only, because it
is model output. Development and the e2e build also list the check's fixture report.

**7. Smallest model by default.** `claude-haiku-5-5`. You can change it per run (input
`model`) or for every run (repo variable `WEEKLY_REPORT_MODEL`). The name is checked
against a strict pattern before it reaches the command line.

**Schedule.** Tuesday 07:43 UTC, after the Tuesday 06:17 data update (Monday's games),
and off the hour.

## Consequences

- **What a bad report can do:** at worst, it opens a pull request that fails the check
  or that the owner closes. It can't change code, data or the site. Prompt injection
  through team names could at most change the wording of a draft. The grounding check
  and the owner's review stand between that draft and the site.
- **Limits of the check.** Small whole numbers (1 to 10) nearly always match some
  value, so they are effectively unchecked. A whole number is also accepted if any
  decimal in the data rounds to it. Team names that aren't in bold aren't checked.
  The check catches invented figures and names, wrong leagues and predictive wording.
  It doesn't prove every sentence is right. That's why the owner still reviews each
  report.
- **First runs:** the `data` branch only goes back to 2026-12-09, so until 2026-12-15
  the facts fall back to the oldest snapshot. Those snapshots have no `matches/` files,
  so new results are taken as the matches dated after the old `last_date`.
- **CI on report PRs.** A pull request opened with `GITHUB_TOKEN` doesn't trigger
  workflows. The owner closes and reopens it once so the required checks run. Opening
  it needs the repository setting "Allow GitHub Actions to create and approve pull
  requests". If that's off, the job pushes the branch and prints a compare link.
- **Cost.** One Haiku session a week of at most 12 turns, on the Pro plan. The job
  summary records turns, tokens and duration, so usage is visible on every run.
- **Changing the action:** it's pinned to a commit (v1.0.296), and Dependabot proposes
  updates. Its permission and option handling (`--setting-sources`, `--tools`,
  `--max-turns`) was checked against that commit's source. Re-check it when upgrading.

## Amendment 1 (2026-12-20): league cards on the site

The site groups a report's `##` sections into cards when it renders them, with the league's
flag where the heading is a league name from `index.json`. The Markdown, the skill and the
grounding check are unchanged, and so are the safety rules in decision 6: the renderer adds
only its own wrapper elements, which a report can't write because raw HTML is dropped.
