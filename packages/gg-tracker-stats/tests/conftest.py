"""Shared pytest setup: tests marked `slow` run only with --run-slow."""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="run tests marked slow (they download real data; never run in CI)",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-slow"):
        return
    skip = pytest.mark.skip(reason="slow: downloads real data; pass --run-slow to run")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip)
