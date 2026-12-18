"""Where a project keeps its harvests, catalogs and reports."""

from __future__ import annotations

from pathlib import Path

from eidothea import config


def data_dir() -> Path:
    """``$EIDOTHEA_DATA`` if set, else ``./data`` under the current directory."""
    return Path(config.get("EIDOTHEA_DATA")).resolve()
