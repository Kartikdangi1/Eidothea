import gzip
import json

import networkx as nx
import pytest

from eidothea import graph
from eidothea.sources import fetch_references

P = graph.PAPER
ROB = "topic:robotics/"


@pytest.fixture()
def sweep(tmp_path):
    """Four papers: A and B share 'rl', C is 'slam' only, D carries both and cites across."""
    cat = tmp_path / "catalog.tsv.gz"
    with gzip.open(cat, "wt") as f:
        f.write("id\tcreated\tcategories\ttags\tsalience\tvenue\tcode\ttitle\n")
        f.write("A\t2024-01-01\tcs.RO\trl\t1\t\t\tPaper A\n")
        f.write("B\t2025-01-01\tcs.RO\trl,legged\t0\t\t\tPaper B\n")
        f.write("C\t2025-02-01\tcs.RO\tslam\t0\t\t\tPaper C\n")
        f.write("D\t2025-03-01\tcs.RO\trl,slam\t2\t\t\tPaper D\n")
    cites = tmp_path / "citations.tsv"
    cites.write_text("id\tcitations\tinfluential\nA\t10\t1\nZ\t99\t0\n")
    refs = tmp_path / "references.tsv"
    refs.write_text("src\tdst\nB\tA\nD\tA\nD\tC\nD\tD\nD\tOUTSIDE\nNOPE\tA\n")
    abstracts = tmp_path / "abstracts.jsonl"
    abstracts.write_text(
        json.dumps({"id": "A", "title": "Spiking neural network control", "abstract": "", "authors": ["Ann", "Bo"]})
        + "\n" + json.dumps({"id": "B", "title": "x", "abstract": "", "authors": ["Bo"]}) + "\n"
    )
    return {"catalog": cat, "citations": cites, "references": refs, "abstracts": abstracts}


def test_build_nodes_and_edges(sweep):
    g = graph.build(sweep["catalog"], citations=sweep["citations"], references=sweep["references"])
    assert set(graph.nodes_of(g, "paper")) == {P + x for x in "ABCD"}
    assert set(graph.nodes_of(g, "topic")) == {ROB + "rl", ROB + "legged", ROB + "slam"}
    assert g.nodes[P + "A"]["citations"] == 10
    # self-citation, unknown source and out-of-sweep target are all dropped
    assert set(graph.edges_of(g, "cites")) == {(P + "B", P + "A"), (P + "D", P + "A"), (P + "D", P + "C")}
    assert g.nodes[ROB + "rl"]["label"]  # label comes from the taxonomy


def test_external_references_and_since(sweep):
    g = graph.build(sweep["catalog"], since="2025-01-01")
    assert P + "A" not in g
    assert graph.add_references(g, sweep["references"], external=True) == 4  # B->A, D->A, D->C, D->OUTSIDE (A is now outside the window)
    assert g.nodes[P + "OUTSIDE"]["external"] is True


def test_topic_graph_weights(sweep):
    t = graph.topic_graph(graph.build(sweep["catalog"], references=sweep["references"]))
    assert t.nodes[ROB + "rl"]["papers"] == 3
    e = t[ROB + "rl"][ROB + "slam"]
    assert e["papers"] == 1 and e["weight"] == pytest.approx(1 / (3 + 2 - 1))
    # D(rl,slam)->A(rl): slam->rl ; D->C(slam): rl->slam  => 2 cross-topic citations
    assert e["cites"] == 2


def test_rank_uses_pagerank_then_falls_back_to_counts(sweep):
    g = graph.build(sweep["catalog"], citations=sweep["citations"], references=sweep["references"])
    assert graph.rank_papers(g, 1)[0][0] == P + "A"
    assert graph.rank_papers(graph.build(sweep["catalog"], citations=sweep["citations"]), 1) == [(P + "A", 10.0)]


def test_topic_flow_and_coupling(sweep):
    g = graph.build(sweep["catalog"], references=sweep["references"])
    assert graph.topic_flow(g)[(ROB + "legged", ROB + "rl")] == 1
    c = graph.coupling_graph(g, min_shared=1)
    assert c[P + "B"][P + "D"]["weight"] == 1  # both cite A


def test_second_taxonomy_links_landscapes(sweep):
    g = graph.build(sweep["catalog"])
    assert graph.add_taxonomy(g, "neuro", sweep["abstracts"]) >= 1
    kinds = {g.nodes[t]["taxonomy"] for t in graph.topics_of(g, P + "A")}
    assert kinds == {"robotics", "neuro"} and g.graph["taxonomies"] == ["robotics", "neuro"]


def test_authors(sweep):
    g = graph.build(sweep["catalog"], abstracts=sweep["abstracts"], authors=True)
    assert set(g.successors("author:Bo")) == {P + "A", P + "B"}


@pytest.mark.parametrize("name", ["g.json", "g.json.gz"])
def test_save_load_roundtrip(sweep, tmp_path, name):
    g = graph.build(sweep["catalog"], citations=sweep["citations"], references=sweep["references"])
    graph.save(g, tmp_path / name)
    h = graph.load(tmp_path / name)
    assert nx.utils.graphs_equal(g, h)


def test_graphml_and_report_and_cli(sweep, tmp_path, capsys):
    out = tmp_path / "g.json.gz"
    assert graph.main(["build", str(sweep["catalog"]), "--out", str(out), "--references", str(sweep["references"]),
                       "--abstracts", str(sweep["abstracts"]), "--also-tag", "neuro"]) == 0
    assert graph.main(["export", str(out), "--out", str(tmp_path / "t.graphml"), "--view", "topics"]) == 0
    assert nx.read_graphml(tmp_path / "t.graphml").number_of_nodes() >= 3
    capsys.readouterr()
    assert graph.main(["report", str(out)]) == 0
    text = capsys.readouterr().out
    assert "Most central papers" in text and "Paper A" in text and "PageRank" in text


def test_report_without_citation_links_says_so(sweep):
    assert "No citation links loaded" in graph.report(graph.build(sweep["catalog"]))


def test_reference_edges_parser():
    result = [{"references": [{"externalIds": {"ArXiv": "1"}}, {"externalIds": {"DOI": "x"}}, {"externalIds": None}]},
              None]
    assert fetch_references.edges(["a", "b"], result) == ([("a", "1")], 2)


def test_group_bridges_needs_a_topic_from_each_group(tmp_path):
    cat = tmp_path / "catalog.tsv"
    cat.write_text("id\tcreated\tcategories\ttags\tsalience\tvenue\tcode\ttitle\n"
                   "U\t2024-01-01\tcs.LG\tconformal\t0\t\t\tconformal only\n"
                   "W\t2024-01-01\tcs.LG\tverif_bound\t0\t\t\tverification only\n"
                   "X\t2024-01-01\tcs.LG\tconformal,rta_shield\t0\t\t\tconformal shield\n"
                   "Y\t2024-01-01\tcs.LG\tensembles,verif_bound,mc_dropout\t0\t\t\tensembles verified\n")
    cites = tmp_path / "citations.tsv"
    cites.write_text("id\tcitations\tinfluential\nX\t5\t0\nY\t50\t0\n")
    g = graph.build(cat, taxonomy="uq_whitebox", citations=cites)
    rows = graph.group_bridges(g, "A uncertainty", "B white box")
    assert [p for p, _, _ in rows] == [P + "Y", P + "X"]  # most cited first
    assert rows[1][1] == ["topic:uq_whitebox/conformal"] and rows[1][2] == ["topic:uq_whitebox/rta_shield"]
    assert graph.group_bridges(g, "A uncertainty", "B white box", top=1) == rows[:1]
