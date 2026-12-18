"""Probe sets: one module per field, each a table of named arXiv queries.

A set module exposes

* ``PROBES``: ``{name: arXiv API query}`` (required);
* ``GROUPS``: ``{label: (probe names, ...)}`` for the tables, optional (one group otherwise);
* ``THEMES``: ``[(regex, weight, theme), ...]`` scoring title + abstract in ``build-catalog``, optional;
* ``TRENDS``: ``{label: regex}`` for ``trend-counts``, optional (falls back to ``THEMES``);
* ``VENUES``: names of registered venues (``eidothea venues list``) that ``eidothea build`` scans, optional.

Add a field by adding a module here (or anywhere importable, and pass its dotted path).
"""

from __future__ import annotations

import importlib
from types import ModuleType

BUILTIN = ("robot_learning", "humanoid", "ml_transfer", "legged_running", "climbing", "physics",
           "neuro", "virtual_patient", "uq_whitebox", "medical_robotics")

def load(name: str) -> ModuleType:
    """Load a set by short name (``neuro``) or dotted module path (``mypkg.my_probes``)."""
    mod = importlib.import_module(name if "." in name else f"eidothea.probes.sets.{name}")
    if not isinstance(getattr(mod, "PROBES", None), dict):
        raise TypeError(f"probe set {name!r} has no PROBES dict")
    return mod

def select(mod: ModuleType, only: list[str] | None) -> dict[str, str]:
    """The probes named in ``only``, exactly or by prefix (``sim_`` selects a whole group); all if empty."""
    if not only:
        return dict(mod.PROBES)
    return {k: q for k, q in mod.PROBES.items() if any(k == o or k.startswith(o) for o in only)}


def groups(mod: ModuleType) -> dict[str, tuple[str, ...]]:
    return getattr(mod, "GROUPS", None) or {"probes": tuple(mod.PROBES)}

def group_of(mod: ModuleType, probe: str) -> str:
    return next((label for label, names in groups(mod).items() if probe in names), "")

def themes(mod: ModuleType) -> list[tuple[str, int, str]]:
    return list(getattr(mod, "THEMES", []))

def trends(mod: ModuleType) -> dict[str, str]:
    return dict(getattr(mod, "TRENDS", None) or {name: rx for rx, _w, name in themes(mod)})


def venues(mod: ModuleType) -> list[str]:
    """The venues ``eidothea build`` scans for this set (its ``VENUES``, if any)."""
    return list(getattr(mod, "VENUES", ()))
