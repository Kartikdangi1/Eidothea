"""Offline tests for the shared layers: config, HTTP helpers, registries, taxonomy tagging, the CLI
table, the Python API and the build pipeline (stages faked, no network)."""

import importlib
import json

import pytest

from eidothea import api, cli, config, http, pipeline
from eidothea.discover import feeds, venues
from eidothea.probes import sets
from eidothea.registry import Registry
from eidothea.taxonomy import BUILTIN as TAXONOMIES
from eidothea.taxonomy import load as load_taxonomy
from eidothea.taxonomy.base import groups, tagger


def test_config_reads_settings_and_hides_secrets(monkeypatch):
    monkeypatch.setenv("EIDOTHEA_CONTACT", "Lab <lab@example.org>")
    monkeypatch.setenv("S2_API_KEY", "s3cret")
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    assert config.contact_email() == "lab@example.org"
    assert config.s2_headers() == {"x-api-key": "s3cret"} and not config.has("OPENALEX_API_KEY")
    rows = {r["name"]: r for r in config.status()}
    assert rows["S2_API_KEY"]["set"] and rows["S2_API_KEY"]["value"] == ""          # secret: never shown
    assert rows["EIDOTHEA_CONTACT"]["value"] == "Lab <lab@example.org>"
    assert config.get("EIDOTHEA_DATA") or rows["EIDOTHEA_DATA"]["value"] == "data"
    assert "s3cret" not in pipeline.format_doctor(pipeline.doctor())


def test_http_response_helpers():
    ok = http.Response(200, b'{"a": 1}', "https://x")
    assert ok.json() == {"a": 1} and ok.raise_for_status() is ok
    with pytest.raises(http.HttpError, match="http 429"):
        http.Response(429, b"", "https://x", retry_after=30).raise_for_status()
    assert http.pace_key("https://oaipmh.arxiv.org/oai?verb=x") in http.EXCLUSIVE


def test_registry_overlay_add_and_remove(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    builtin = tmp_path / "builtin.json"
    builtin.write_text(json.dumps([{"name": "a", "url": "1"}, {"name": "b", "url": "2"}]))
    reg = Registry(builtin, "things.json", "thing")
    reg.add({"name": "b", "url": "mine"})
    reg.add({"name": "c", "url": "3"})
    assert {k: v["url"] for k, v in reg.entries().items()} == {"a": "1", "b": "mine", "c": "3"}
    assert reg.remove("c") and not reg.remove("a")                  # built-in entries stay
    with pytest.raises(KeyError, match="eidothea things list"):
        reg["zzz"]
    assert venues.REGISTRY.user_path == tmp_path / "venues.json" and feeds.REGISTRY.user_path == tmp_path / "feeds.json"


@pytest.mark.parametrize("name", TAXONOMIES)
def test_every_taxonomy_uses_the_shared_tagger(name):
    mod = load_taxonomy(name)
    _first_id, _g, _l, _rx = mod.SUBFIELDS[0]
    assert callable(mod.tag) and callable(mod.tag_title)
    assert mod.tag("", "") == [] or isinstance(mod.tag("", ""), list)
    assert set(groups(mod.SUBFIELDS)) == {g for _i, g, _l, _r in mod.SUBFIELDS}
    tag, tag_title = tagger([("x", "g", "X", r"gripper")])
    assert tag("A Gripper", "") == ["x"] and tag_title("no") == set()


def test_every_cli_command_resolves_to_a_function():
    assert set(cli.COMMANDS) == {c for cmds in cli.GROUPS.values() for c in cmds}
    for name, (target, _text) in cli.COMMANDS.items():
        module, _, func = target.partition(":")
        assert callable(getattr(importlib.import_module(f"eidothea.{module}"), func or "main")), name
    assert "start here:" in cli.usage() and "build" in cli.GROUPS["start here"]


def test_probe_set_venues_are_registered():
    reg = venues.registry()
    for name in sets.BUILTIN:
        for v in sets.venues(sets.load(name)):
            assert v in reg, f"{name} lists unknown venue {v}"
    assert "miccai-2025" in sets.venues(sets.load("medical_robotics"))


def test_api_search_and_get_paper(tmp_path):
    store = api.open_store(tmp_path / "p.db")
    _pid, _ = store.upsert({"title": "Diffusion Policy for Robots", "arxiv": "2501.00002", "year": 2025},
                          "arxiv", "robot_learning/flow")
    assert [p["title"] for p in api.search(store, tag="robot_learning")] == ["Diffusion Policy for Robots"]
    paper = api.get_paper(store, "arXiv:2501.00002")
    assert paper["tags"] == ["robot_learning/flow"] and paper["seen"][0]["source"] == "arxiv"
    assert api.get_paper(store, "10.1/none") is None


def test_build_runs_stages_reports_failures_and_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    calls = []

    def fake_discover(store, set_name, **kw):
        calls.append("discover")
        store.upsert({"title": "Autonomous suturing", "doi": "10.1/a"}, "arxiv", f"{set_name}/x")
        return {"run_status": "OK", "from": "2025-01", "to": "2025-12",
                "health": {"arxiv": {"status": "OK", "fetched": 1, "kept": 1, "added": 1, "errors": 0}}}

    def broken_feeds(store, names=None, **kw):
        raise RuntimeError("feed host down")

    monkeypatch.setattr(api, "discover", fake_discover)
    monkeypatch.setattr(api, "scan_venues", lambda store, names, **kw: calls.append(("venues", names)) or
                        {n: {"added": 2} for n in names})
    monkeypatch.setattr(api, "scan_feeds", broken_feeds)
    monkeypatch.setattr(api, "snowball", lambda store, set_name, **kw: calls.append("snowball") or
                        {"seeds": 1, "candidates": 0, "kept": 0, "added": 0, "dropped": 0, "cost_usd": 0})
    monkeypatch.setattr(api, "recommend", lambda store, set_name, **kw: {"recommended": 3, "kept": 1, "added": 1})
    monkeypatch.setattr(api, "enrich", lambda store, tag, **kw: {"abstracts": {"missing": 0, "filled": 0}})
    store = api.open_store(tmp_path / "p.db")
    report = pipeline.build(store, "medical_robotics", venues=["tmrb-2025"])
    st = report["stages"]
    assert list(st) == ["discover", "venues", "feeds", "snowball", "recommend", "enrich", "catalog", "fulltext",
                               "summarize"]
    assert st["recommend"]["added"] == 1
    assert st["discover"]["added"] == 1 and st["venues"]["added"] == 2
    assert st["feeds"]["status"] == "FAIL" and "feed host down" in st["feeds"]["result"]["error"]
    assert st["catalog"]["status"] == "OK" and st["fulltext"]["status"] == "skipped"
    assert report["status"] == "FAIL" and report["tagged"] == 1 and ("venues", ["tmrb-2025"]) in calls
    assert json.loads(open(report["report"]).read())["set"] == "medical_robotics"
    assert "feeds" in pipeline.format_build(report)


def test_configuration_page_lists_every_setting():
    from pathlib import Path
    page = (Path(__file__).parent.parent / "docs" / "guide" / "configuration.md").read_text()
    missing = [s.name for s in config.SETTINGS if f"`{s.name}`" not in page]
    assert not missing, f"regenerate docs/guide/configuration.md: {missing}"
