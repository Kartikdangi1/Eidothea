import json
import re

import pytest

from eidothea import dates, scans
from eidothea.analysis import trend_counts
from eidothea.probes import sets
from eidothea.report import build_catalog


@pytest.mark.parametrize("name", sets.BUILTIN)
def test_probe_sets_are_well_formed(name):
    mod = sets.load(name)
    assert mod.PROBES and all(re.fullmatch(r"[a-z0-9_]+", k) for k in mod.PROBES)
    assert all(q.count("(") == q.count(")") and q.count('"') % 2 == 0 for q in mod.PROBES.values())
    grouped = [k for names in sets.groups(mod).values() for k in names]
    assert sorted(grouped) == sorted(mod.PROBES), "every probe sits in exactly one group"
    for rx, weight, theme in sets.themes(mod):
        re.compile(rx)
        assert rx == rx.lower() and weight > 0 and theme
    for rx in sets.trends(mod).values():
        re.compile(rx)


def test_probe_names_are_unique_across_sets():
    names = [k for n in sets.BUILTIN for k in sets.load(n).PROBES]
    assert len(names) == len(set(names))


def test_windows_cover_the_range():
    w = dates.windows("2024-10", "2026-09")
    assert next(x[0] for x in w) == "2024-10 to 2025-03" and w[-1][2] == "2026-09" and len(w) == 4
    assert dates.windows("2025-01", "2025-02") == [("2025-01 to 2025-02", "2025-01", "2025-02")]
    assert dates.shift("2025-01", -1) == "2024-12" and dates.arxiv_range("2024-02", "2024-02") == ("202402010000", "202402292359")


@pytest.fixture()
def scan(tmp_path):
    scans.write_meta(tmp_path, {"set": "robot_learning", "kind": "recent"})
    a, b = "flow_matching_diffusion_policies_manipulation", "action_chunking_qchunking_long_horizon_rl"
    rows = {a: [], b: []}
    for i in range(24):
        month = dates.shift("2024-01", i)
        r = {"id": f"x{i}", "created": f"{month}-10", "title": f"Paper {i}",
             "abstract": "action chunking with flow matching" if i >= 12 else "humanoid walking", "code": []}
        rows[a].append(r)
        if i % 2:
            rows[b].append(r)
    for k, v in rows.items():
        (tmp_path / f"{k}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in v))
    return tmp_path


def test_scan_meta_refuses_a_different_scan(scan):
    with pytest.raises(SystemExit):
        scans.write_meta(scan, {"set": "neuro"})


def test_build_catalog(scan):
    assert build_catalog.main([str(scan)]) == 0
    lines = (scan / "catalog.tsv").read_text().splitlines()
    assert len(lines) == 25
    top = lines[1].split("\t")
    assert "chunk" in top[4] and top[6].count(",") == 1  # found by both probes, ranks first
    tables = (scan / "tables.md").read_text()
    assert "2024-01 to 2024-06" in tables and "| 24 |" in tables


def test_trend_counts(scan, capsys):
    assert trend_counts.main([str(scan)]) == 0
    out = capsys.readouterr().out
    assert re.search(r"humanoid\s+100.0% ->\s+0.0%", out)


def test_select_by_name_or_group_prefix():
    mod = sets.load("legged_running")
    assert list(sets.select(mod, ["rw_"])) == [k for k in mod.PROBES if k.startswith("rw_")]
    assert list(sets.select(mod, ["sim_domain_rand"])) == ["sim_domain_rand"]
    assert sets.select(mod, None) == mod.PROBES


def test_scan_to_sweep_feeds_the_graph(scan, tmp_path):
    from eidothea import graph
    from eidothea.analysis import scan_to_sweep

    out = tmp_path / "sweep"
    assert scan_to_sweep.main([str(scan), "--taxonomy", "robotics", "--out", str(out)]) == 0
    summary = json.loads((out / "summary.json").read_text())
    assert summary["n_papers"] == 24 and (out / "abstracts.jsonl.gz").exists()
    g = graph.build(out / "catalog.tsv.gz")
    assert len(graph.nodes_of(g, "paper")) == 24


def test_build_catalog_ranks_by_citations(scan):
    (scan / "cites.tsv").write_text("id\tcitations\tinfluential\nx0\t99\t0\n")
    assert build_catalog.main([str(scan), "--citations", str(scan / "cites.tsv")]) == 0
    section = (scan / "tables.md").read_text().split("### `flow_matching_diffusion_policies_manipulation`")[1]
    assert section.split("\n- ")[1].startswith("[x0]") and "99 cites" in section
