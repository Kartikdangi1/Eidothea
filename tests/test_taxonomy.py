"""The taggers lowercase the text and match without re.I (about 3x faster). That is only
equivalent to a case-insensitive match while every pattern is lowercase ASCII."""

import pytest

from eidothea import taxonomy
from eidothea.analysis import body_map


@pytest.mark.parametrize("name", taxonomy.BUILTIN)
def test_patterns_are_lowercase_ascii(name):
    for sid, _group, _label, rx in taxonomy.load(name).SUBFIELDS:
        assert rx.isascii() and rx == rx.lower(), f"{name}:{sid} must stay lowercase"


def test_body_map_patterns_are_lowercase_ascii():
    for sid, _human, _robot, rx in body_map.SYSTEMS:
        assert rx.isascii() and rx == rx.lower(), f"body_map:{sid} must stay lowercase"


def test_load_accepts_short_and_full_names():
    assert taxonomy.load("robotics") is taxonomy.load("robotics_taxonomy")


def test_tagging_is_case_insensitive():
    rob = taxonomy.load("robotics")
    assert rob.tag("Reinforcement Learning for LEGGED Robots", "") == rob.tag("reinforcement learning for legged robots", "")
    assert rob.tag("Reinforcement Learning for Legged Robots", "")
