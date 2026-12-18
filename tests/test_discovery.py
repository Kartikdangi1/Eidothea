"""Offline tests for the query language, paper store, page metadata, imports, discovery runs, venues,
recall and the MCP server (no network: sources and pages are faked)."""

import asyncio
import json

import pytest

from eidothea import pagemeta, querylang, recall
from eidothea.discover import ingest, run, venues
from eidothea.discover.sources import Blocked, Source, openalex_record
from eidothea.store import Store, norm_arxiv, norm_doi, parse_id
from eidothea.store_cli import export

Q = '((abs:"flow matching" OR abs:"diffusion policy") AND (abs:robot OR abs:manipulat*) ANDNOT abs:LLM)'


# ------------------------------------------------------------------------------------------- query language

def test_parse_translate_and_match():
    assert querylang.to_semantic_scholar(Q) == '(("flow matching" | "diffusion policy") + (robot | manipulat*) + -llm)'
    oa = querylang.to_openalex(Q)
    assert "manipulation" in oa and "manipulat*" not in oa and "NOT llm" in oa
    assert querylang.matches(Q, "Diffusion Policy for Robots")            # plural, case
    assert querylang.matches(Q, "flow-matching policies for manipulators")   # hyphenated phrase, wildcard
    assert not querylang.matches(Q, "matching flows for manipulators")      # phrase words in order
    assert querylang.matches(Q, "Flow matching for manipulation") and not querylang.matches(Q, "flow matching robot LLM")
    assert querylang.to_openalex("(cat:cs.LG OR cat:cs.AI) AND abs:robot") == "robot"
    assert querylang.matches("cat:cs.RO AND abs:robot", "a robot", "cs.RO cs.LG")
    assert querylang.keywords(Q) == '"flow matching" "diffusion policy" robot manipulat'


# ---------------------------------------------------------------------------------------------------- store

def test_ids_normalize():
    assert norm_arxiv("https://arxiv.org/abs/2501.00001v3") == "2501.00001" and norm_arxiv("arXiv:hep-th/9901001") == "hep-th/9901001"
    assert norm_doi("https://doi.org/10.1109/ICRA.2025.1") == "10.1109/icra.2025.1" and norm_doi("nope") == ""
    assert parse_id("10.48550/arXiv.2501.00001") == ["doi:10.48550/arxiv.2501.00001", "arxiv:2501.00001"]


def test_store_merges_versions_and_keeps_different_works_apart(tmp_path):
    s = Store(tmp_path / "p.db")
    a, created = s.upsert({"title": "Flow Matching Policies for Robots", "arxiv": "2501.00001v2", "year": 2025,
                           "authors": ["Jane Doe"], "abstract": "short"}, "arxiv", "rl/flow")
    assert created
    b, created = s.upsert({"title": "Flow matching policies for robots.", "doi": "10.1109/X.1", "year": 2026,
                           "authors": ["Doe, Jane"], "venue": "ICRA", "abstract": "a longer abstract"}, "openalex", "rl/flow")
    assert (b, created) == (a, False)
    assert s.upsert({"title": "?", "doi": "10.48550/arXiv.2501.00001"}, "import")[0] == a      # arXiv DOI
    other, created = s.upsert({"title": "Flow Matching Policies for Robots", "year": 2018, "authors": ["Someone Else"]},
                              "dblp")
    assert created and other != a                                                            # year and author differ
    p = s.get(a)
    assert p["id"] == "2501.00001" and p["venue"] == "ICRA" and p["abstract"] == "a longer abstract"
    assert s.resolve("https://doi.org/10.1109/x.1") == a and s.tags(a) == ["rl/flow"]
    assert {x["source"] for x in s.sightings(a)} == {"arxiv", "openalex", "import"}
    assert s.stats()["papers"] == 2 and [x["id"] for x in s.papers(tag="rl")] == ["2501.00001"]


# ----------------------------------------------------------------------------------------------- page meta

PAGE = """<html><head><title>x</title>
<meta content="Stein Variational Search" name=citation_title>
<meta name="citation_author" content="Lee, Darrick"><meta name="citation_author" content="Ada Lovelace">
<meta name="citation_publication_date" content="2024/07/15"><meta name="citation_doi" content="10.15607/RSS.2024.XX.001">
<meta name="citation_conference_title" content="Robotics: Science and Systems XX">
<meta name="citation_pdf_url" content="https://example.org/p001.pdf">
<script type="application/ld+json">{"@type": "ScholarlyArticle", "abstract": "short"}</script></head>
<body><div id="abstract"><h3>Abstract</h3><p>We search with Stein variational gradients and reach 91.5 percent.</p></div></body></html>"""


def test_pagemeta_reads_citation_tags_and_page_abstract():
    r = pagemeta.parse(PAGE, "https://example.org/p001.html")
    assert r["title"] == "Stein Variational Search" and r["authors"] == ["Lee, Darrick", "Ada Lovelace"]
    assert (r["year"], r["date"], r["doi"]) == (2024, "2024-07-15", "10.15607/rss.2024.xx.001")
    assert r["venue"].startswith("Robotics") and r["pdf_url"].endswith(".pdf")
    assert r["abstract"].startswith("We search with Stein")             # page abstract beats the short JSON-LD one
    assert pagemeta.parse("<html><body>no paper</body></html>") == {}


def test_openalex_record_rebuilds_abstract_and_ids():
    w = {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.48550/arxiv.2501.00001", "title": "T",
         "publication_year": 2025, "abstract_inverted_index": {"Hello": [0], "world": [1, 3], "big": [2]},
         "ids": {"arxiv": "https://arxiv.org/abs/2501.00001"}, "authorships": [{"author": {"display_name": "A B"}}],
         "primary_location": {"source": {"display_name": "arXiv"}}, "referenced_works": ["https://openalex.org/W9"]}
    r = openalex_record(w)
    assert r["abstract"] == "Hello world big world" and r["refs"] == ["W9"] and r["authors"] == ["A B"]


# ---------------------------------------------------------------------------------------------------- imports

BIB = """@article{zhao2023,
  title={Learning fine-grained bimanual manipulation with low-cost {Hardware}},
  author={Zhao, Tony Z and Kumar, Vikash},
  journal={arXiv preprint arXiv:2304.13705}, year={2023}
}
@comment{ignored}
@inproceedings{chi2023, title={Diffusion Policy}, author={Chi, Cheng}, booktitle={RSS}, year={2023}}"""
RIS = "TY  - JOUR\nTI  - A Ris Paper\nAU  - Doe, Jane\nPY  - 2021\nDO  - 10.1/abc\nER  - \n"
CSV = "Cites,Authors,Title,Year,Source,ArticleURL,DOI\n12,\"C Chi, S Feng\",A Csv Paper,2023,RSS,https://arxiv.org/abs/2303.04137,\n"


def test_reference_files(tmp_path):
    for name, text in (("r.bib", BIB), ("r.ris", RIS), ("r.csv", CSV)):
        (tmp_path / name).write_text(text)
    bib = ingest.parse_refs(tmp_path / "r.bib")
    assert [r["title"] for r in bib] == ["Learning fine-grained bimanual manipulation with low-cost Hardware", "Diffusion Policy"]
    assert bib[0]["arxiv"] == "2304.13705" and bib[0]["authors"] == ["Zhao, Tony Z", "Kumar, Vikash"]
    ris = ingest.parse_refs(tmp_path / "r.ris")[0]
    assert (ris["title"], ris["doi"], ris["authors"]) == ("A Ris Paper", "10.1/abc", ["Doe, Jane"])
    csvr = ingest.parse_refs(tmp_path / "r.csv")[0]
    assert csvr["cited_by"] == 12 and csvr["authors"] == ["C Chi", "S Feng"] and norm_arxiv(csvr["arxiv"]) == "2303.04137"


# ------------------------------------------------------------------------------------------- discovery run

class FakeSource(Source):
    name = "fake"

    def search(self, query, *, start, end, limit):
        return [{"title": "Diffusion policy for robots", "arxiv": "2501.00002", "abstract": "a robot"},
                {"title": "Unrelated cooking paper", "doi": "10.1/cook", "abstract": "soup"}]


class KeywordSource(FakeSource):
    name = "kw"
    boolean = False


class BlockedSource(Source):
    name = "walled"

    def search(self, query, *, start, end, limit):
        raise Blocked("http 202: bot check")


def test_run_sources_tag_filter_and_health(tmp_path):
    store, tagger, progress = Store(tmp_path / "p.db"), run.Tagger(["robot_learning"]), run.Progress(str(tmp_path / "pr.json"), "r")
    probes = {"flow_matching_diffusion_policies_manipulation": "abs:x", "libero_benchmark_manipulation_methods": "abs:y"}
    common = {'set_name': "robot_learning", 'start': "2025-01", 'end': "2025-12", 'limit': 10, 'store': store, 'tagger': tagger,
                  'run': "r", 'progress': progress}
    h = run.run_source(FakeSource(), probes, **common)
    assert (h["queries"], h["fetched"], h["kept"], h["added"], h["status"]) == (2, 4, 4, 2, "OK")
    pid = store.resolve("2501.00002")
    assert "robot_learning/flow_matching_diffusion_policies_manipulation" in store.tags(pid)   # local match
    assert "robot_learning/libero_benchmark_manipulation_methods" in store.tags(pid)             # origin probe
    kw = run.run_source(KeywordSource(), probes, **common)
    assert kw["fetched"] == 4 and kw["kept"] == 2                     # keyword-only: unmatched cooking paper dropped
    walled = run.run_source(BlockedSource(), probes, **common)
    assert walled["blocked"] and walled["queries"] == 1 and walled["status"] == "WARN"   # no retry after a bot wall
    assert run.overall({"a": h, "b": walled}) == "WARN"
    assert json.loads((tmp_path / "pr.json").read_text())["sources"]["fake"]["status"] == "OK"


# --------------------------------------------------------------------------------------------------- venues

INDEX = """<a href="/v1/paper-a.html">A</a> <a href=/v1/paper-b.html>B</a> <a href="/v1/paper-c.html">C</a>
<a href="/about">About</a> <a href="https://other.org/v1/x.html">x</a> <a href="/v1/paper-a.html#bib">dup</a>"""


def test_venue_links_and_scan(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    links = venues.links_of(INDEX, "https://proc.org/v1/")
    assert links[:3] == ["https://proc.org/v1/paper-a.html", "https://proc.org/v1/paper-b.html", "https://proc.org/v1/paper-c.html"]

    class Resp:
        def __init__(self, text):
            self.status, self.ok, self.body = 200, True, text.encode()

        def text(self):
            return self.body.decode()

    pages = {"https://proc.org/v1/": INDEX, "https://proc.org/v1/paper-a.html": PAGE,
             "https://proc.org/v1/paper-b.html": PAGE.replace("Stein Variational Search", "Diffusion Policy for Robots")
                                                        .replace("RSS.2024.XX.001", "RSS.2024.XX.002"),
             "https://proc.org/v1/paper-c.html": "<html>no meta</html>"}
    monkeypatch.setattr(venues.http, "get", lambda url, **kw: Resp(pages[url]))
    entry = {"name": "proc-v1", "url": "https://proc.org/v1/", "links": r"^https://proc\.org/v1/[^/]+\.html$",
             "venue": "Proc 1", "year": 2024}
    store = Store(tmp_path / "p.db")
    h = venues.scan(entry, store)
    assert h == {"links": 3, "parsed": 2, "kept": 2, "added": 2, "empty": 1}
    assert {p["title"] for p in store.papers(source="venue")} == {"Stein Variational Search", "Diffusion Policy for Robots"}
    assert venues.candidates(store) == []                       # papers read through a venue scan do not count
    s = venues.sniff("https://proc.org/v1/")
    assert s["kind"] == "index" and s["paper_links"] == 3 and s["links"].startswith("^https://proc\\.org/")


# --------------------------------------------------------------------------------------------------- recall

def test_recall_eval_counts_sources_and_misses(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    store = Store(tmp_path / "p.db")
    store.upsert({"title": "Diffusion Policy for Robots", "arxiv": "2501.00002", "year": 2025}, "arxiv", "rl/x")
    _pid, _ = store.upsert({"title": "Stein Variational Search Methods", "doi": "10.1/s", "year": 2024}, "snowball:backward")
    recall.merge_truth("t", [{"title": "Diffusion policy for robots", "year": 2025, "venue": "CoRL"},
                             {"title": "Stein Variational Search Methods", "doi": "10.1/S", "year": 2024, "venue": "J. Robots"},
                             {"title": "A Paper Nobody Found At All", "year": 2023}], "survey:s1")
    added, total = recall.merge_truth("t", [{"title": "A Paper Nobody Found At All", "year": 2023}], "manual")
    assert (added, total) == (0, 3)
    r = recall.evaluate("t", store, set_name="rl")
    assert (r["reference_papers"], r["found"], r["found_and_tagged"]) == (3, 2, 1)
    assert r["only_found_by"] == {"arxiv": 1, "snowball": 1} and r["misses"][0]["title"].startswith("A Paper Nobody")
    assert r["by_venue_kind"]["conference"] == {"total": 1, "found": 1, "recall": 1.0}
    assert recall.evaluate("t", store, since=2024)["reference_papers"] == 2


def test_store_export_feeds_catalog(tmp_path):
    from eidothea.report import build_catalog
    store = Store(tmp_path / "p.db")
    store.upsert({"title": "Diffusion Policy for Robots", "arxiv": "2501.00002", "date": "2025-03-01",
                  "abstract": "We propose a policy that reaches 91% success."},
                 "arxiv", "robot_learning/flow_matching_diffusion_policies_manipulation")
    counts = export(store, "robot_learning", tmp_path / "scan")
    assert counts == {"flow_matching_diffusion_policies_manipulation": 1}
    assert build_catalog.main([str(tmp_path / "scan")]) == 0
    assert "2501.00002" in (tmp_path / "scan" / "catalog.tsv").read_text()


# ----------------------------------------------------------------------------------------------- MCP server

def test_mcp_server_tools(tmp_path, monkeypatch):
    fastmcp = pytest.importorskip("fastmcp")
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    from eidothea import mcp_server
    store = Store()
    store.upsert({"title": "Diffusion Policy for Robots", "arxiv": "2501.00002", "year": 2025, "cited_by": 9},
                 "arxiv", "robot_learning/x")
    from eidothea.fulltext.document import Document, Section
    Document("2501.00002", "Diffusion Policy for Robots", sections=[Section("1 Introduction", 1, ["We propose X."])]
             ).save(tmp_path / "fulltext")

    async def go():
        async with fastmcp.Client(mcp_server.build()) as c:
            names = {t.name for t in await c.list_tools()}
            assert {"overview", "discover", "search_papers", "get_paper", "recall_eval", "job_status"} <= names
            ov = (await c.call_tool("overview", {})).data
            assert ov["store"]["papers"] == 1
            papers = (await c.call_tool("search_papers", {"tag": "robot_learning"})).data["papers"]
            assert papers[0]["id"] == "2501.00002" and papers[0]["has_fulltext"]
            meta = (await c.call_tool("get_paper", {"paper_id": "arXiv:2501.00002"})).data
            assert meta["fulltext"]["sections"] == ["1 Introduction"]
            sec = (await c.call_tool("get_paper", {"paper_id": "2501.00002", "view": "section", "section": "intro"})).data
            assert "We propose X." in sec["text"]
            with pytest.raises(Exception, match="not in the store"):
                await c.call_tool("get_paper", {"paper_id": "9999.99999"})
            with pytest.raises(Exception, match="pass set"):
                await c.call_tool("discover", {})
            probe = await c.read_resource("eidothea://probe-set/neuro")
            assert "eff_dendritic" in probe[0].text

    asyncio.run(go())


def test_mcp_jobs_run_in_subprocess(tmp_path, monkeypatch):
    pytest.importorskip("fastmcp")
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    from eidothea import mcp_server
    job = mcp_server.start_job("recall", ["list"])
    mcp_server._JOBS[job["job_id"]].wait(timeout=60)
    info = mcp_server.job_info(job["job_id"])
    assert info["running"] is False and info["exit_code"] == 0
