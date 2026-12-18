"""Named-entry registries (venues, feeds): a packaged JSON list plus the user's own additions.

The built-in list ships with the package; ``add`` and ``remove`` only touch the user's file in
``$EIDOTHEA_DATA``, which overrides a built-in entry of the same name.
"""

from __future__ import annotations

import json
from pathlib import Path

from eidothea.paths import data_dir


class Registry:
    def __init__(self, builtin: Path, user_file: str, kind: str) -> None:
        self.builtin, self.user_file, self.kind = builtin, user_file, kind

    @property
    def user_path(self) -> Path:
        return data_dir() / self.user_file

    def _user(self) -> list[dict]:
        return json.loads(self.user_path.read_text()) if self.user_path.exists() else []

    def entries(self) -> dict[str, dict]:
        """Every entry by name; the user's file wins over the built-in list."""
        return {e["name"]: e for e in [*json.loads(self.builtin.read_text()), *self._user()]}

    def __getitem__(self, name: str) -> dict:
        try:
            return self.entries()[name]
        except KeyError:
            raise KeyError(f"unknown {self.kind} {name!r} (`eidothea {self.kind}s list` shows them)") from None

    def add(self, entry: dict) -> dict:
        """Add or replace an entry in the user's file."""
        kept = [e for e in self._user() if e["name"] != entry["name"]]
        self.user_path.parent.mkdir(parents=True, exist_ok=True)
        self.user_path.write_text(json.dumps([*kept, entry], indent=1) + "\n")
        return entry

    def remove(self, name: str) -> bool:
        """Remove an entry from the user's file; built-in entries cannot be removed."""
        entries = self._user()
        kept = [e for e in entries if e["name"] != name]
        if len(kept) == len(entries):
            return False
        self.user_path.write_text(json.dumps(kept, indent=1) + "\n")
        return True
