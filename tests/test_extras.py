"""Offline tests for semantic ranking, OpenCitations, recommendations, the extra sources, social feeds,
signals and trending, enrichment, citation export and ask (responses faked, no network)."""

import json

import pytest

from eidothea import ask as ask_mod
from eidothea import bib, http, semantic
from eidothea.discover import citations, enrich, feeds, more_sources, snowball, sources
from eidothea.discover.run import Tagger, store_record
from eidothea.store import Store


def R(body, status=200, url="https://fake"):
    return http.Response(status, body if isinstance(body, bytes) else json.dumps(body).encode(), url)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    s = Store(tmp_path / "p.db")
    papers = [
        ("Autonomous suturing with a surgical robot", "We learn suturing on the dVRK surgical robot with imitation "
         "learning and evaluate autonomy on tissue phantoms.", "medical_robotics/surgical_robot_learning", 50),
        ("Needle insertion for robotic surgery", "A surgical robot inserts needles autonomously with imitation "
         "learning on the dVRK.", "medical_robotics/surgical_robot_learning", 20),
        ("Surgical robot policy learning from demonstrations", "Imitation learning lets a dVRK surgical robot "
         "learn suturing and needle handling.", "", 0),
        ("Bananas ripen in bags", "Fruit ripening with ethylene in closed bags.", "", 0),
    ]
    for i, (t, a, tag, c) in enumerate(papers):
        s.upsert({"title": t, "abstract": a, "doi": f"10.1/{i}", "year": 2026, "cited_by": c}, "test", tag)
    return s


def test_tfidf_find_ranks_the_unprobed_surgical_paper_first(store):
    r = semantic.rank(store, "medical_robotics", backend="tfidf", outside=True)
    assert r["backend"] == "tfidf" and r["profile"] == 2
    assert r["papers"][0]["title"] == "Surgical robot policy learning from demonstrations"
    assert r["papers"][-1]["title"] == "Bananas ripen in bags"
    sim = semantic.similar(store, "10.1/0", backend="tfidf", top=1)
    assert sim["papers"][0]["title"] in ("Needle insertion for robotic surgery",
                                         "Surgical robot policy learning from demonstrations")
    assert semantic.duplicates(store, threshold=0.99, backend="tfidf")["pairs"] == []


def test_opencitations_links_count_seeds_and_skip_seeds(monkeypatch):
    rows = {"references/doi:10.1/a": [{"cited": "omid:br/1 doi:10.1/x openalex:W1"}, {"cited": "doi:10.1/b"}],
            "references/doi:10.1/b": [{"cited": "doi:10.1/x"}]}
    monkeypatch.setattr(citations.http, "get",
                        lambda url, **kw: R(rows.get(url.split("/v2/", 1)[1], [])))
    assert citations.opencitations_links(["10.1/a", "10.1/b"], "backward") == {"10.1/x": 2}


def test_recommendations_fall_back_to_one_seed_at_a_time(monkeypatch):
    monkeypatch.setattr(citations.http, "post_json",
                        lambda *a, **kw: (_ for _ in ()).throw(http.HttpError(429, "u")))
    rec = {"recommendedPapers": [{"paperId": "p1", "title": "Diffusion Policy for Robots", "externalIds": {}}]}
    monkeypatch.setattr(citations.http, "get", lambda url, **kw: R(rec))
    out = citations.recommendations(["ARXIV:2303.04137", "DOI:10.1/x"])
    assert [r["title"] for r in out] == ["Diffusion Policy for Robots"]


def test_snowball_keeps_unmatched_papers_only_when_cited_by_several_seeds(store, monkeypatch):
    class FakeOA:
        cost = 0.0

        def by_ids(self, ids, key="openalex"):
            return [{"title": f"Unrelated {i}", "openalex": f"https://openalex.org/W{n}", "doi": i}
                    for n, i in enumerate(ids)] if key == "doi" else []

        def citing(self, *a):
            return []

    monkeypatch.setattr(snowball, "OpenAlexSource", FakeOA)
    monkeypatch.setattr(snowball, "resolve_seeds", lambda store, oa, rows: ["W0"])
    import eidothea.discover.citations as c
    monkeypatch.setattr(c, "opencitations_links",
                        lambda dois, direction: {"10.9/cited": 2} if direction == "backward" else {"10.9/citing": 5})
    h = snowball.snowball(store, set_name="medical_robotics", via=("opencitations",))
    assert h["kept"] == 1 and h["dropped"] == 1        # cited by 2 seeds: kept; citing 5 seeds: not enough


def test_publisher_and_registry_records():
    ieee = more_sources.ieee_record({"title": "A <i>robot</i>", "doi": "10.1109/x", "abstract": "abs",
                                     "publication_year": 2025, "authors": {"authors": [{"full_name": "A B"}]},
                                     "article_number": "123", "publication_title": "ICRA"})
    assert ieee["title"] == "A robot" and ieee["url"].endswith("/123") and ieee["authors"] == ["A B"]
    spr = more_sources.springer_record({"title": "T", "creators": [{"creator": "Doe, Jane"}], "doi": "10.1007/y",
                                        "abstract": {"h1": "Abstract", "p": ["One.", "Two."]},
                                        "publicationDate": "2025-10-01", "url": [{"format": "html", "value": "u"}]})
    assert spr["authors"] == ["Jane Doe"] and spr["abstract"] == "One. Two." and spr["year"] == 2025
    trial = more_sources.trial_record({"protocolSection": {
        "identificationModule": {"nctId": "NCT1", "briefTitle": "Exoskeleton gait"},
        "statusModule": {"overallStatus": "RECRUITING", "startDateStruct": {"date": "2025-03"}},
        "conditionsModule": {"conditions": ["Stroke"]}}})
    assert trial["type"] == "trial" and trial["url"].endswith("NCT1") and "Stroke" in trial["abstract"]
    assert {"ieee", "springer", "clinicaltrials", "datacite"} <= set(sources.ALL)
    assert not sources.ALL["ieee"]().available()[0] or sources.ALL["ieee"]().available()[0]


def test_hn_feed_resolves_arxiv_links_and_records_points(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    hits = {"hits": [{"url": "https://arxiv.org/abs/2612.00001", "points": 120, "objectID": "9"},
                     {"url": "https://example.com/blog", "points": 300, "objectID": "8"}]}
    monkeypatch.setattr(feeds.http, "get", lambda url, **kw: R(hits))
    monkeypatch.setattr(feeds, "_arxiv_records", lambda ids: {i: {"title": "Diffusion Policy for Robots",
                                                                  "arxiv": i, "abstract": "robot policy"} for i in ids})
    recs = feeds.fetch({"name": "hn", "kind": "hn", "hosts": ["arxiv.org"], "max_pages": 1})
    assert len(recs) == 1 and recs[0]["_signals"] == [("hn_points", 120, "https://news.ycombinator.com/item?id=9")]
    s = Store(tmp_path / "p.db")
    store_record(s, Tagger(), recs[0], "feed:hn", "r", origin="feed:hn")
    pid = s.resolve("arxiv:2612.00001")
    assert s.signals(pid)[0]["value"] == 120
    top = enrich.trending(s, days=100000)
    assert top[0]["signals"] == {"hn_points": 120}


def test_bluesky_feed_reads_links_in_posts(monkeypatch):
    feed = {"feed": [{"post": {"uri": "at://did/app.bsky.feed.post/abc", "likeCount": 7, "author": {"handle": "a.b"},
                               "record": {"text": "new paper https://arxiv.org/abs/2612.00002", "createdAt": "2999-01-01"},
                               "embed": {"external": {"uri": "https://doi.org/10.1234/xyz"}}}}]}
    monkeypatch.setattr(feeds.http, "get", lambda url, **kw: R(feed))
    monkeypatch.setattr(feeds, "_arxiv_records", lambda ids: {i: {"title": "P", "arxiv": i} for i in ids})
    monkeypatch.setattr(feeds, "_doi_records", lambda dois: {d: {"title": "Q", "doi": d} for d in dois})
    recs = feeds.fetch({"name": "b", "kind": "bluesky", "actors": ["a.b"]})
    assert sorted(r["title"] for r in recs) == ["P", "Q"]
    assert recs[0]["_signals"][0][0] == "bsky_likes" and recs[0]["_signals"][0][2].endswith("/post/abc")


def test_enrich_fills_missing_abstracts_and_retags(store, monkeypatch):
    pid, _ = store.upsert({"title": "Robotic needle steering", "doi": "10.1109/abc"}, "openalex")
    found = {"DOI:10.1109/abc": {"title": "Robotic needle steering", "abstract": "A steerable needle robot for "
             "percutaneous biopsy with planning and control in soft tissue.", "externalIds": {"DOI": "10.1109/abc"}}}
    monkeypatch.setattr(enrich.http, "post_json", lambda url, payload, **kw: [found.get(i) for i in payload["ids"]])
    r = enrich.abstracts(store, limit=0)
    assert r["filled"] == 1 and r["by_source"] == {"s2": 1}
    assert "biopsy" in store.get(pid)["abstract"]
    assert "medical_robotics/needle_steering_insertion" in store.tags(pid)


def test_citation_formats(store):
    papers = store.papers(tag="medical_robotics")
    tex = bib.bibtex(papers)
    assert tex.count("@") == 2 and "title = {Autonomous suturing with a surgical robot}" in tex
    assert "TY  - " in bib.ris(papers) and bib.csl(papers)[0]["title"]
    arx = {"title": "X", "arxiv": "2501.00001", "authors": ["Ada Lovelace"], "year": 2025}
    assert bib.kind(arx) == "preprint" and bib.zotero_items([arx])[0]["itemType"] == "preprint"
    assert bib.kind({"title": "Y", "venue": "Proc. IEEE ICRA"}) == "inproceedings"
    with pytest.raises(RuntimeError, match="ZOTERO_API_KEY"):
        bib.push_zotero(papers)


def test_ask_retrieves_passages_and_checks_quotes(store, monkeypatch):
    r = ask_mod.ask(store, "how is suturing autonomy evaluated", tag="medical_robotics", model=False)
    assert r["passages"][0]["title"] == "Autonomous suturing with a surgical robot" and r["answer"] is None
    from eidothea.summarize import llm
    monkeypatch.setattr(llm, "available", lambda: (True, ""))
    monkeypatch.setattr(llm, "chat_json", lambda system, user, **kw: ({
        "answer": "On tissue phantoms.", "claims": [
            {"claim": "evaluated on phantoms", "quote": "evaluate autonomy on tissue phantoms", "passage": 1},
            {"claim": "made up", "quote": "tested on 400 live patients worldwide", "passage": 1}]}, "m"))
    r = ask_mod.ask(store, "how is suturing autonomy evaluated", tag="medical_robotics")
    assert [c["verified"] for c in r["claims"]] == [True, False] and r["verified"] == 1


def test_http_cache_reuses_a_fresh_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    calls = []
    monkeypatch.setattr(http, "_request", lambda url, **kw: calls.append(url) or R(b"{}", url=url))
    http.request("https://api.example.org/x", cache=60)
    http.request("https://api.example.org/x", cache=60)
    http.request("https://api.example.org/x")                     # no cache: asks again
    assert len(calls) == 2
    monkeypatch.setenv("EIDOTHEA_HTTP_CACHE", "0")
    http.request("https://api.example.org/x", cache=60)
    assert len(calls) == 3


def test_incremental_starts_after_the_last_run(tmp_path, monkeypatch):
    monkeypatch.setenv("EIDOTHEA_DATA", str(tmp_path))
    from eidothea.discover import run
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "a.json").write_text(json.dumps({"run": "a", "set": "neuro", "to": "2026-10",
                                                          "run_status": "OK"}))
    (tmp_path / "runs" / "b.json").write_text(json.dumps({"run": "b", "set": "neuro", "to": "2026-11",
                                                          "run_status": "FAIL"}))
    assert run.last_run("neuro")["run"] == "a" and run.last_run("humanoid") is None
