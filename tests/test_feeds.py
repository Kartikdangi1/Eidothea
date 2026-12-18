"""Offline tests for early-discovery feeds, watch, the MICCAI page fallback, the extra discover sources
and the medical robotics field (no network: responses are faked)."""

import json

from eidothea import http, pagemeta, querylang
from eidothea.discover import feeds, sources
from eidothea.probes import sets
from eidothea.store import Store
from eidothea.taxonomy import medical_robotics_taxonomy as med

ARXIV_RSS = """<?xml version='1.0' encoding='UTF-8'?>
<rss xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0"><channel>
<title>cs.RO updates on arXiv.org</title>
<item><title>Autonomous Suturing with a Diffusion Policy on the dVRK</title>
<link>https://arxiv.org/abs/2612.00001</link>
<description>arXiv:2612.00001v1 Announce Type: new
Abstract: We learn autonomous suturing for a surgical robot from demonstrations with imitation learning.</description>
<category>cs.RO</category><arxiv:announce_type>new</arxiv:announce_type>
<dc:creator>Ada Lovelace, Alan Turing</dc:creator></item>
<item><title>An Old Paper, Revised</title><link>https://arxiv.org/abs/2401.00002</link>
<description>arXiv:2401.00002v3 Announce Type: replace
Abstract: Surgical robot imitation learning for autonomous suturing.</description>
<arxiv:announce_type>replace</arxiv:announce_type></item>
<item><title>Bananas Ripen Faster in Bags</title><link>https://arxiv.org/abs/2612.00003</link>
<description>arXiv:2612.00003v1 Announce Type: new Abstract: Fruit.</description>
<arxiv:announce_type>new</arxiv:announce_type></item>
</channel></rss>"""

IEEE_RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>T-MRB</title>
<item><title><![CDATA[Table of Contents]]></title><link>http://ieeexplore.ieee.org/document/1</link></item>
<item><title><![CDATA[Magnetically Actuated Catheter Robot for Endovascular Navigation]]></title>
<link><![CDATA[http://ieeexplore.ieee.org/document/2]]></link>
<description><![CDATA[A continuum robot catheter with magnetic actuation for endovascular navigation, tested in vivo.]]></description>
<pubDate><![CDATA[TUE, 15 DEC 2026 09:17:33 -0400]]></pubDate>
<authors><![CDATA[Grace Hopper;Barbara Liskov;]]></authors></item></channel></rss>"""

RDF = """<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
 xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:prism="http://prismstandard.org/namespaces/basic/2.0/">
<channel><title>Science Robotics</title></channel>
<item rdf:about="https://www.science.org/doi/abs/10.1126/scirobotics.x1?af=R"><title>Robotic ultrasound scanning</title>
<dc:creator>Marie Curie</dc:creator><dc:date>2026-12-16</dc:date><prism:doi>10.1126/scirobotics.x1</prism:doi></item>
</rdf:RDF>"""

ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>j</title>
<entry><title>Needle Steering in Soft Tissue</title><link rel="alternate" href="https://j.org/a/1"/>
<author><name>Emmy Noether</name></author><published>2026-12-01T00:00:00Z</published>
<summary>Robotic needle insertion with planning.</summary></entry></feed>"""

MICCAI = """<html><head><meta property="og:title" content="Surgical Phase Recognition with Foundation Models">
<meta name="author" content="Li, Siyou AND Qin, Pengyao">
<meta name="description" content="Abstract We recognise surgical phases in laparoscopic video. Links to Paper and Supplementary
Materials Main Paper (Open Access Version): https://papers.miccai.org/miccai-2025/paper/0308_paper.pdf SharedIt Link:
SpringerLink (DOI): https://doi.org/10.1007/978-3-032-04971-1_1 BibTex @InProceedings{x, booktitle = {proceedings of
MICCAI 2025}, year = {2025}} Reviews Review #1 great"></head><body></body></html>"""


def Resp(body, status=200):
    return http.Response(status, body.encode() if isinstance(body, str) else body, "https://fake")


def test_parse_feed_reads_rss2_rdf_and_atom():
    recs = feeds.parse_feed(ARXIV_RSS, {"venue": "arXiv"})
    first = recs[0]
    assert first["arxiv"] == "2612.00001" and first["authors"] == ["Ada Lovelace", "Alan Turing"]
    assert first["abstract"].startswith("We learn autonomous suturing") and first["categories"] == "cs.RO"
    assert recs[1]["announce"] == "replace"

    ieee = feeds.parse_feed(IEEE_RSS)
    assert [r["title"] for r in ieee] == ["Magnetically Actuated Catheter Robot for Endovascular Navigation"]
    assert ieee[0]["authors"] == ["Grace Hopper", "Barbara Liskov"] and ieee[0]["date"] == "2026-12-15"

    rdf = feeds.parse_feed(RDF)
    assert rdf[0]["doi"] == "10.1126/scirobotics.x1" and rdf[0]["date"] == "2026-12-16" and rdf[0]["year"] == 2026
    atom = feeds.parse_feed(ATOM)
    assert atom[0]["url"] == "https://j.org/a/1" and atom[0]["authors"] == ["Emmy Noether"]


def test_feed_scan_keeps_probe_matches_skips_replacements_and_watch_reports(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    (tmp_path / "feeds.json").write_text(json.dumps([
        {"name": "t-arxiv", "kind": "rss", "url": "https://rss.example/arxiv", "venue": "arXiv"},
        {"name": "t-ieee", "kind": "rss", "url": "https://rss.example/ieee", "venue": "T-MRB"},
        {"name": "t-broken", "kind": "rss", "url": "https://rss.example/broken"}]))
    bodies = {"https://rss.example/arxiv": Resp(ARXIV_RSS), "https://rss.example/ieee": Resp(IEEE_RSS),
              "https://rss.example/broken": Resp("", 503)}
    monkeypatch.setattr(feeds.http, "get", lambda url, **kw: bodies[url])
    store = Store(tmp_path / "p.db")
    h = feeds.scan(["t-arxiv", "t-ieee", "t-broken"], store)
    assert h["t-arxiv"]["fetched"] == 2 and h["t-arxiv"]["kept"] == 1      # replacement skipped, banana dropped
    assert h["t-ieee"]["kept"] == 1 and h["t-broken"]["error"] == "http 503"
    tags = store.tags(store.resolve("arxiv:2612.00001"))
    assert "medical_robotics/surgical_robot_learning" in tags
    rep = feeds.watch(store, since="2000-01-01T00:00:00", tag="medical_robotics")
    assert rep["new_tagged"] == 2
    assert any(it["sources"] == ["feed:t-arxiv"] for items in rep["by_probe"].values() for it in items)
    again = feeds.watch(store, tag="medical_robotics")                     # the mark moved: nothing new
    assert again["new_tagged"] == 0
    assert feeds.watch(store, since="2000-01-01T00:00:00")["new_tagged"] == 2  # each tag keeps its own mark
    md = feeds.digest(rep, title="T")
    assert md.startswith("# T") and "](https://arxiv.org/abs/2612.00001)" in md
    again = feeds.watch(store, tag="medical_robotics")
    assert again["new_tagged"] == 0


def test_rxiv_feed_filters_categories(monkeypatch):
    page = {"messages": [{"total": "2"}], "collection": [
        {"title": "Exoskeleton gait rehabilitation after stroke", "authors": "Doe, J.; Roe, R.", "doi": "10.1101/1",
         "date": "2026-12-16", "category": "rehabilitation medicine and physical therapy", "abstract": "x"},
        {"title": "Other", "authors": "", "doi": "10.1101/2", "date": "2026-12-16", "category": "pediatrics"}]}
    seen = []
    monkeypatch.setattr(feeds.http, "get", lambda url, **kw: seen.append(url) or Resp(json.dumps(page)))
    recs = feeds.fetch({"name": "m", "kind": "rxiv", "server": "medrxiv",
                        "categories": ["rehabilitation medicine and physical therapy"]})
    assert [r["doi"] for r in recs] == ["10.1101/1"] and recs[0]["authors"] == ["Doe, J.", "Roe, R."]
    assert "category=rehabilitation_medicine_and_physical_therapy" in seen[0]


def test_feed_for_source_derives_toc_feeds():
    assert feeds.feed_for_source({"homepage_url": "http://ieeexplore.ieee.org/servlet/opac?punumber=8253409"}) == \
        "https://ieeexplore.ieee.org/rss/TOC8253409.XML"
    assert feeds.feed_for_source({"homepage_url": "https://www.nature.com/natmachintell/"}) == \
        "https://www.nature.com/natmachintell.rss"
    assert feeds.feed_for_source({"homepage_url": "https://www.sciencedirect.com/journal/x", "ids": {"issn": ["1361-8415"]}}) \
        == "https://rss.sciencedirect.com/publication/science/13618415"


def test_builtin_feeds_are_well_formed():
    reg = feeds.registry()
    assert {"arxiv-cs", "hf-daily", "medrxiv", "ieee-tmrb"} <= set(reg)
    for f in reg.values():
        assert f.get("kind", "rss") in ("rss", "hf-daily", "rxiv", "crossref-issn", "hn", "bluesky", "authors")
        assert "export.arxiv.org" not in f.get("url", "")    # arXiv's RSS lives on rss.arxiv.org


def test_pagemeta_falls_back_to_og_title_for_miccai_pages():
    m = pagemeta.parse(MICCAI, "https://papers.miccai.org/miccai-2025/0001-Paper0308.html")
    assert m["title"] == "Surgical Phase Recognition with Foundation Models"
    assert m["authors"] == ["Siyou Li", "Pengyao Qin"] and m["year"] == 2025
    assert m["doi"] == "10.1007/978-3-032-04971-1_1" and m["pdf_url"].endswith("0308_paper.pdf")
    assert m["abstract"] == "We recognise surgical phases in laparoscopic video." and "MICCAI 2025" in m["venue"]
    assert pagemeta.parse('<html><head><meta property="og:title" content="Our shop"></head></html>', "https://x") == {}


def test_extra_platform_sources_parse(monkeypatch):
    bodies = {
        "openreview": {"notes": [{"id": "abc", "forum": "abc", "content": {"title": {"value": "Diffusion Policy for Robots"},
                                                             "abstract": {"value": "a robot policy"},
                                                             "authors": {"value": ["A B"]},
                                                             "venue": {"value": "CoRL 2025"}}, "cdate": 1735689600000}]},
        "zenodo": {"hits": {"hits": [{"doi": "10.5281/zenodo.1", "metadata": {
            "title": "Diffusion Policy for Robots", "description": "<p>robot</p>", "creators": [{"name": "Doe, J"}],
            "publication_date": "2025-02-01", "resource_type": {"type": "publication"}}}], "total": 1}},
    }

    def get(url, **kw):
        key = "openreview" if "openreview" in url else "zenodo"
        return Resp(json.dumps(bodies[key]))

    monkeypatch.setattr(sources.http, "get", get)
    q = '(abs:"diffusion policy" AND abs:robot)'
    orv = sources.make(["openreview"])[0].search(q, start="2025-01", end="2025-12", limit=5)
    assert orv and orv[0]["title"] == "Diffusion Policy for Robots"
    zen = sources.make(["zenodo"])[0].search(q, start="2025-01", end="2025-12", limit=5)
    assert zen and zen[0]["doi"] == "10.5281/zenodo.1" and zen[0]["abstract"] == "robot"


def test_store_accepts_dict_authors(tmp_path):
    store = Store(tmp_path / "p.db")
    pid, _ = store.upsert({"title": "T", "authors": [{"name": "Ada Lovelace"}, {"given": "Alan", "family": "Turing"}]},
                          "x")
    assert store.get(pid)["authors"] == ["Ada Lovelace", "Alan Turing"]


def test_medical_field_probes_and_taxonomy():
    mod = sets.load("medical_robotics")
    text = "Autonomous suturing on the dVRK surgical robot with imitation learning, validated ex vivo."
    m = querylang.Matcher(mod.PROBES)
    assert "surgical_robot_learning" in m.match(text, "") and "surgical_robot_autonomy" in m.match(text, "")
    assert not m.match("A transformer for machine translation.", "")
    assert {"surg_platform", "surg_autonomy", "validation"} <= set(med.tag(text, ""))
