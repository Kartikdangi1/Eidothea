"""Offline tests for the query harvester (no network)."""

import pytest

from eidothea import taxonomy
from eidothea.probes import harvest_queries as h
from eidothea.probes import sets


def test_window_covers_whole_months():
    assert h.window("2016-01", "2026-02") == "submittedDate:[201601010000 TO 202602282359]"
    assert h.window("2024-02", "2024-02") == "submittedDate:[202402010000 TO 202402292359]"


def test_merge_keeps_one_record_per_id_and_lists_queries():
    rec = {"id": "2401.00001", "title": "t"}
    merged = h.merge({"b": [rec], "a": [rec, {"id": "2401.00002", "title": "u"}]})
    by_id = {r["id"]: r for r in merged}
    assert set(by_id) == {"2401.00001", "2401.00002"}
    assert by_id["2401.00001"]["queries"] == ["a", "b"]
    assert "queries" not in rec  # inputs are not mutated


def test_parse_query_args():
    assert h.parse_query_args(["x=abs:foo AND abs:bar"]) == {"x": "abs:foo AND abs:bar"}
    with pytest.raises(ValueError):
        h.parse_query_args(["no-equals-sign"])


def test_uq_whitebox_has_queries_and_both_groups():
    assert len(sets.load("uq_whitebox").PROBES) == 42
    mod = taxonomy.load("uq_whitebox")
    groups = {g for _i, g, _l, _rx in mod.SUBFIELDS}
    assert groups == {"A uncertainty", "B white box"}
    tags = mod.tag("Shielded reinforcement learning with conformal prediction", "a safe shield for the agent")
    assert {"conformal", "rta_shield"} <= set(tags)
