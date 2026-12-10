"""Shared fixtures: the golden data laid out like the data branch, and a store over it."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from gg_tracker_mcp.data import DataStore
from gg_tracker_mcp.source import DirSource

from .mcp_golden import EXPECTED, FINDINGS


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """index.json, leagues/, matches/ from the golden export, plus the 16-season findings."""
    root = tmp_path_factory.mktemp("data")
    shutil.copytree(EXPECTED, root, dirs_exist_ok=True)
    shutil.copy(FINDINGS, root / "findings.json")
    return root


@pytest.fixture
def store(data_dir: Path) -> DataStore:
    return DataStore(DirSource(data_dir))
