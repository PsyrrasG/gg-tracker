"""The console script's command line (it serves over stdio when given no arguments)."""

from importlib.metadata import version

import pytest

from gg_tracker_mcp.server import main


def test_version_prints_the_distribution_version_and_exits(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--version"])
    assert info.value.code == 0
    assert capsys.readouterr().out.strip() == f"gg-tracker-mcp {version('gg-tracker-mcp')}"


def test_unknown_arguments_are_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--serve-http"])
    assert info.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err
