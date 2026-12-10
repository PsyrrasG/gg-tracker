"""The gg-tracker command line: thin wrappers over the library, with I/O at the edges.

    gg-tracker fetch    [--seasons 2627 | 1011-2526] [--league E0 ...] [--missing-only]
                        [--data-dir data/raw]
    gg-tracker build    [--season 2627] [--data-dir data/raw] [--out site-data]
                        [--require-findings]
    gg-tracker completed-seasons [--season 2627]
    gg-tracker backtest --rule rule.json [--seasons 1011-2526] [--data-dir data/raw] [--json]
    gg-tracker schemas  [--out schemas]

Data source: football-data.co.uk (https://www.football-data.co.uk/).
"""

import datetime as dt
import re
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import httpx
import typer
from pydantic import ValidationError

from gg_tracker_stats import __version__
from gg_tracker_stats.backtest import BacktestResult, Rule, Summary, run_backtest
from gg_tracker_stats.export import export_findings, export_site, write_schemas
from gg_tracker_stats.fetch import PAUSE_BETWEEN_FILES_SECONDS, FetchStatus, fetch_season
from gg_tracker_stats.findings import findings
from gg_tracker_stats.loader import MatchDataError, load_matches
from gg_tracker_stats.models import League, Match

__all__ = ["app", "current_season_code", "parse_seasons", "season_name"]

FIRST_BACKTEST_SEASON = "1011"
DEFAULT_DATA_DIR = Path("data/raw")
DEFAULT_SITE_DIR = Path("site-data")
DEFAULT_SCHEMA_DIR = Path("schemas")
SEASON_START_MONTH = 7  # a season starts in July

NOTE = (
    "Descriptive statistics from football-data.co.uk, not betting advice. Past hit rates "
    "are not predictions, and break-even odds are not the odds that were on offer. If you "
    "bet, only stake what you can afford to lose. Help: BeGambleAware, "
    "https://www.begambleaware.org/"
)

app = typer.Typer(
    name="gg-tracker",
    help="Fetch football-data.co.uk CSVs, build the site's JSON, and backtest GG rules.",
    no_args_is_help=True,
    add_completion=False,
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"gg-tracker-stats {__version__}")
        raise typer.Exit


@app.callback()
def _main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_print_version,
            is_eager=True,
            help="Print the gg-tracker-stats version and exit.",
        ),
    ] = False,
) -> None:
    """Fetch football-data.co.uk CSVs, build the site's JSON, and backtest GG rules."""


_CODE_RE = re.compile(r"^(\d{2})(\d{2})$")
_SEASONS_RE = re.compile(r"^(\d{4})(?:-(\d{4}))?$")


# --- Seams for tests: patched there, real here ------------------------------------


def _today() -> dt.date:
    return dt.date.today()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _http_client() -> httpx.Client:
    return httpx.Client()


_sleep = time.sleep


# --- Season codes ------------------------------------------------------------------


def _start_year(code: str) -> int:
    """First calendar year of a season code. football-data starts at 9394 (1993-94)."""
    found = _CODE_RE.fullmatch(code)
    if found is None or (int(found[1]) + 1) % 100 != int(found[2]):
        raise typer.BadParameter(
            f"{code!r} is not a season code: use two consecutive years, like 2627 for 2026-27"
        )
    yy = int(found[1])
    return 1900 + yy if yy >= 90 else 2000 + yy


def _code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def current_season_code(today: dt.date) -> str:
    """The season in progress (or about to start) on a date. Seasons start on 1 July."""
    return _code(today.year if today.month >= SEASON_START_MONTH else today.year - 1)


def season_name(code: str) -> str:
    """football-data's code to our season name: "1011" -> "2010-11"."""
    start = _start_year(code)
    return f"{start}-{(start + 1) % 100:02d}"


def parse_seasons(text: str) -> list[str]:
    """One season code ("2627") or an inclusive range ("1011-2526"), oldest first."""
    found = _SEASONS_RE.fullmatch(text.strip())
    if found is None:
        raise typer.BadParameter(
            f"{text!r} is not a season or range: use a code like 2627 or a range like 1011-2526"
        )
    first = _start_year(found[1])
    last = _start_year(found[2]) if found[2] else first
    if last < first:
        raise typer.BadParameter(f"range {text!r} runs backwards: put the earlier season first")
    return [_code(year) for year in range(first, last + 1)]


# --- Commands ------------------------------------------------------------------------

SeasonsOption = Annotated[
    str | None,
    typer.Option(
        "--seasons",
        help="A season code like 2627, or an inclusive range like 1011-2526.",
        show_default=False,
    ),
]
DataDirOption = Annotated[
    Path, typer.Option("--data-dir", help="Where downloaded CSVs are cached.")
]


@app.command()
def fetch(
    seasons: SeasonsOption = None,
    league: Annotated[
        list[League] | None,
        typer.Option("--league", help="Repeat for several. Default: all four.", show_default=False),
    ] = None,
    missing_only: Annotated[
        bool,
        typer.Option(
            "--missing-only",
            help="Don't request files already cached (for completed seasons, which don't change).",
        ),
    ] = False,
    data_dir: DataDirOption = DEFAULT_DATA_DIR,
) -> None:
    """Download season CSVs from football-data.co.uk (default: the current season)."""
    codes = parse_seasons(seasons) if seasons else [current_season_code(_today())]
    leagues = league or list(League)
    counts = dict.fromkeys(FetchStatus, 0)
    requested = False  # whether any earlier season made a request
    with _http_client() as client:
        for code in codes:
            will_request = not missing_only or bool(_missing(data_dir, [code], leagues))
            if requested and will_request:
                _sleep(PAUSE_BETWEEN_FILES_SECONDS)
            results = fetch_season(
                code, leagues, data_dir, client=client, sleep=_sleep, missing_only=missing_only
            )
            for result in results:
                counts[result.status] += 1
                detail = f": {result.error}" if result.error else ""
                typer.echo(f"{code} {result.league.value} {result.status.value}{detail}")
            requested = requested or will_request
    total = sum(counts.values())
    cached = f", {counts[FetchStatus.CACHED]} cached" if counts[FetchStatus.CACHED] else ""
    typer.echo(
        f"{total} files: {counts[FetchStatus.DOWNLOADED]} downloaded, "
        f"{counts[FetchStatus.NOT_MODIFIED]} not modified{cached}, "
        f"{counts[FetchStatus.FAILED]} failed"
    )
    if counts[FetchStatus.FAILED]:
        raise typer.Exit(1)


@app.command()
def build(
    season: Annotated[
        str | None,
        typer.Option(
            "--season",
            help="One season code like 2627. Default: the current season.",
            show_default=False,
        ),
    ] = None,
    data_dir: DataDirOption = DEFAULT_DATA_DIR,
    out: Annotated[Path, typer.Option("--out", help="Where to write the site JSON.")] = (
        DEFAULT_SITE_DIR
    ),
    require_findings: Annotated[
        bool,
        typer.Option(
            "--require-findings",
            help="Fail if findings.json can't be built (any historical CSV missing).",
        ),
    ] = False,
) -> None:
    """Build the site's JSON for one season, plus findings.json from completed seasons.

    findings.json covers 2010-11 up to the season before the one built, and needs those
    CSVs in --data-dir. Without them it is skipped with a note (or, with
    --require-findings, the command fails).
    """
    if season is None:
        code = current_season_code(_today())
    else:
        codes = parse_seasons(season)
        if len(codes) != 1:
            raise typer.BadParameter("build takes one season, not a range", param_hint="--season")
        code = codes[0]
    by_league = {lg: matches for (lg, _), matches in _load(data_dir, [code], code).items()}
    paths = export_site(by_league, season_name(code), out, _now())
    for lg, matches in by_league.items():
        last = max(m.date for m in matches)
        typer.echo(f"{lg.value} {lg.display_name}: {len(matches)} matches, up to {last}")
    written = len(paths)
    history = _history_codes(code)
    if history:
        missing = _missing(data_dir, history)
        span = f"{history[0]}-{history[-1]}"
        if missing:
            message = (
                f"findings.json not written: {len(missing)} historical CSV(s) missing from "
                f"{data_dir}. Run `gg-tracker fetch --seasons {span} --missing-only` first."
            )
            if require_findings:
                raise _fail(message)
            typer.echo(f"Note: {message}")
        else:
            loaded = _load(data_dir, history, span)
            export_findings(findings(list(loaded.values())), out, _now())
            written += 1
            typer.echo(f"findings.json: {len(history)} completed seasons ({span})")
    typer.echo(f"Wrote {written} files to {out}")


@app.command("completed-seasons")
def completed_seasons(
    season: Annotated[
        str | None,
        typer.Option("--season", help="Default: the current season.", show_default=False),
    ] = None,
) -> None:
    """Print the completed seasons findings.json covers, as a range like 1011-2526."""
    code = current_season_code(_today()) if season is None else parse_seasons(season)[0]
    history = _history_codes(code)
    if not history:
        raise _fail(f"no completed season since {FIRST_BACKTEST_SEASON} before {code}")
    typer.echo(f"{history[0]}-{history[-1]}")


@app.command()
def backtest(
    rule: Annotated[Path, typer.Option("--rule", help="A JSON rule file (see docs/examples/).")],
    seasons: SeasonsOption = None,
    data_dir: DataDirOption = DEFAULT_DATA_DIR,
    as_json: Annotated[
        bool, typer.Option("--json", help="Print the full result as JSON instead.")
    ] = False,
) -> None:
    """Backtest a GG rule on past seasons (default: 1011 to the last completed season)."""
    if seasons is None:
        current = _start_year(current_season_code(_today()))
        seasons = f"{FIRST_BACKTEST_SEASON}-{_code(current - 1)}"
    codes = parse_seasons(seasons)
    parsed_rule = _read_rule(rule)
    loaded = _load(data_dir, codes, seasons)
    result = run_backtest(list(loaded.values()), parsed_rule)
    if as_json:
        typer.echo(result.model_dump_json(indent=2))
    else:
        _print_summary(result, codes)


@app.command()
def schemas(
    out: Annotated[Path, typer.Option("--out", help="Where to write the schemas.")] = (
        DEFAULT_SCHEMA_DIR
    ),
) -> None:
    """Regenerate the JSON Schema files from the export models."""
    for path in write_schemas(out):
        typer.echo(f"wrote {path}")


# --- Helpers ----------------------------------------------------------------------------


def _fail(message: str) -> typer.Exit:
    typer.echo(f"Error: {message}", err=True)
    return typer.Exit(1)


def _history_codes(code: str) -> list[str]:
    """Completed seasons from FIRST_BACKTEST_SEASON up to the one before `code`."""
    first, last = _start_year(FIRST_BACKTEST_SEASON), _start_year(code) - 1
    return [_code(year) for year in range(first, last + 1)]


def _missing(
    data_dir: Path, codes: Sequence[str], leagues: Sequence[League] = tuple(League)
) -> list[Path]:
    paths = [data_dir / code / f"{lg.value}.csv" for code in codes for lg in leagues]
    return [path for path in paths if not path.is_file()]


def _load(data_dir: Path, codes: Sequence[str], hint: str) -> dict[tuple[League, str], list[Match]]:
    """Load every league for each season, or exit with a hint on what to fetch."""
    paths = {(lg, code): data_dir / code / f"{lg.value}.csv" for code in codes for lg in League}
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        shown = ", ".join(missing[:4]) + (
            f" and {len(missing) - 4} more" if len(missing) > 4 else ""
        )
        raise _fail(f"missing {shown}. Run `gg-tracker fetch --seasons {hint}` first.")
    try:
        return {
            (lg, code): load_matches(path, lg, season_name(code))
            for (lg, code), path in paths.items()
        }
    except MatchDataError as exc:
        raise _fail(str(exc)) from exc


def _read_rule(path: Path) -> Rule:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise _fail(f"cannot read rule file {path}: {exc.strerror}") from exc
    try:
        return Rule.model_validate_json(text)
    except ValidationError as exc:
        reasons = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or '(file)'}: {err['msg']}"
            for err in exc.errors()
        )
        raise _fail(f"invalid rule in {path}: {reasons}") from exc


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{100 * value:.1f}%"


def _row(label: str, s: Summary) -> str:
    interval = (
        "-" if s.interval is None else (f"{100 * s.interval.low:.1f}-{100 * s.interval.high:.1f}%")
    )
    odds = "-" if s.break_even_odds is None else f"{s.break_even_odds:.2f}"
    return (
        f"{label:<20} {s.eligible:>8} {s.selected:>8} {s.hits:>6} {_pct(s.hit_rate):>9} "
        f"{interval:>13} {_pct(s.baseline_rate):>9} {odds:>10}"
    )


def _print_summary(result: BacktestResult, codes: Sequence[str]) -> None:
    span = codes[0] if len(codes) == 1 else f"{codes[0]}-{codes[-1]}"
    typer.echo(f"Rule: {result.rule.model_dump_json(exclude_none=True)}")
    typer.echo(f"Seasons: {span} ({len(codes)} season(s), {len(League)} leagues)")
    typer.echo("")
    header = (
        f"{'':<20} {'eligible':>8} {'selected':>8} {'hits':>6} {'hit rate':>9} "
        f"{'Wilson 95%':>13} {'baseline':>9} {'break-even':>10}"
    )
    typer.echo(header)
    typer.echo(_row("All", result.overall))
    for lg, summary in result.by_league.items():
        typer.echo(_row(f"{lg.value} {lg.display_name}", summary))
    for season, summary in result.by_season.items():
        typer.echo(_row(season, summary))
    typer.echo("")
    typer.echo(NOTE)
