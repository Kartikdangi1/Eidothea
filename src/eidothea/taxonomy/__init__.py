"""Field taxonomies: each module exposes ``SUBFIELDS`` as ``(id, group, label, regex)`` rows."""

from __future__ import annotations

import importlib
from types import ModuleType

BUILTIN = ("robotics_taxonomy", "neuro_taxonomy", "humanoid_taxonomy", "actuator_taxonomy",
           "legged_running_taxonomy", "physics_taxonomy", "virtual_patient_taxonomy", "uq_whitebox_taxonomy",
           "medical_robotics_taxonomy")


def load(name: str) -> ModuleType:
    """Load a taxonomy by short name (``robotics_taxonomy`` or ``robotics``) or dotted module path."""
    if "." in name:
        return importlib.import_module(name)
    if not name.endswith("_taxonomy"):
        name += "_taxonomy"
    return importlib.import_module(f"eidothea.taxonomy.{name}")
