"""Where a project keeps its harvests, catalogs and reports."""

from __future__ import annotations

import os
from pathlib import Path


def data_dir() -> Path:
    """``$EIDOTHEA_DATA`` if set, else ``./data`` under the current directory."""
    return Path(os.environ.get("EIDOTHEA_DATA", "data")).resolve()
