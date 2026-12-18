"""Offline tests for finding legal free versions of paywalled papers (no network: HTTP is faked)."""

import json

from eidothea.fulltext import free_versions as fv
from eidothea.fulltext.document import Document, Section
from eidothea.fulltext.sources import Paper

WORK = {
    "id": "https://openalex.org/W1", "title": "ImageNet classification with deep convolutional neural networks",
    "ids": {},
    "locations": [
        {"is_oa": True, "pdf_url": "https://dl.acm.org/x.pdf", "landing_page_url": "https://doi.org/10.1145/1",
         "source": {"display_name": "Communications of the ACM", "type": "journal"}},
        {"is_oa": False, "landing_page_url": "https://paywall.example/x"},
        {"is_oa": True, "landing_page_url": "http://citeseerx.ist.psu.edu/viewdoc/summary?doi=1"},
        {"is_oa": True, "landing_page_url": "https://repo.uni.edu/123", "source": {"display_name": "Uni repo",
                                                                                    "type": "repository"}},
        {"is_oa": True, "pdf_url": "https://arxiv.org/pdf/1505.04597v1", "source": {"display_name": "arXiv"}},
    ],
}


def test_free_locations_order_and_filters():
    locs = fv.free_locations(WORK)
    assert [x.get("arxiv") or x["url"] for x in locs] == ["1505.04597", "https://dl.acm.org/x.pdf", "https://repo.uni.edu/123"]
    assert locs[1]["kind"] == "publisher (free to read)" and locs[2]["kind"] == "repository"
    assert not any("citeseerx" in (x.get("url") or "") for x in locs)      # retired host
    assert not any("paywall" in (x.get("url") or "") for x in locs)        # not open access


def test_sibling_records_add_the_conference_version(monkeypatch):
    sibling = {"id": "https://openalex.org/W2", "title": "ImageNet Classification with Deep Convolutional Neural Networks",
               "locations": [{"is_oa": True, "landing_page_url": "https://proceedings.neurips.cc/p/2012/hash/abc.html",
                              "source": {"display_name": "NeurIPS"}}]}
    other = {"id": "https://openalex.org/W3", "title": "Comparison of regularization methods for ImageNet classification",
             "locations": [{"is_oa": True, "pdf_url": "https://other.example/x.pdf"}]}

    class Resp:
        ok, status = True, 200
        body = json.dumps({"results": [WORK, sibling, other]}).encode()

    monkeypatch.setattr(fv.http, "get", lambda url, **kw: Resp())
    locs = fv.all_free_locations(WORK)
    urls = [x.get("url") for x in locs]
    assert "https://proceedings.neurips.cc/p/2012/hash/abc.html" in urls      # same title: kept
    assert "https://other.example/x.pdf" not in urls                         # different paper: ignored
    assert any("other record" in x["where"] for x in locs)


def test_readme_links_only_trusts_paper_hosts_and_own_pages():
    readme = """Paper: [arXiv](https://arxiv.org/abs/2303.04137v2) · [PDF](https://alice.github.io/proj/paper.pdf)
    Mirror: https://random-site.example/paper.pdf · https://github.com/alice/proj/blob/main/paper.pdf
    https://openreview.net/pdf?id=abc.pdf https://bob.github.io/stolen.pdf"""
    links = fv.readme_links(readme, "alice", "proj")
    assert {"arxiv": "2303.04137", "url": "https://arxiv.org/abs/2303.04137v2"} in links
    urls = {x["url"] for x in links if "arxiv" not in x}
    assert urls == {"https://alice.github.io/proj/paper.pdf", "https://github.com/alice/proj/blob/main/paper.pdf",
                    "https://openreview.net/pdf?id=abc.pdf"}


def test_shows_title_guards_against_wrong_pdfs():
    right = Document("x", "ImageNet Classiﬁcation with Deep Convolutional Neural Networks",
                     sections=[Section("1", 1, ["text"])])
    wrong = Document("x", "A Different Paper", sections=[Section("1", 1, ["about something else entirely"])])
    title = "ImageNet classification with deep convolutional neural networks"
    assert fv.shows_title(right, title) and not fv.shows_title(wrong, title)
    untitled = Document("x", "", sections=[Section("", 1, ["ImageNet Classification with Deep Convolutional "
                                                          "Neural Networks Alex Krizhevsky ..."])])
    assert fv.shows_title(untitled, title)


def test_arxiv_by_title_checks_similarity_and_year(monkeypatch):
    rows = [{"id": "1505.04597", "title": "U-Net: Convolutional Networks for Biomedical Image Segmentation",
             "created": "2015-05-18"},
            {"id": "2001.00001", "title": "U-Net variants for something else", "created": "2020-01-01"}]
    monkeypatch.setattr(fv.arxiv, "search", lambda q, **kw: (rows, len(rows)))
    assert fv.arxiv_by_title("U-Net: convolutional networks for biomedical image segmentation", 2015) == "1505.04597"
    assert fv.arxiv_by_title("U-Net: convolutional networks for biomedical image segmentation", 2005) == ""  # years later
    assert fv.arxiv_by_title("A completely different title about robots", None) == ""


def test_openalex_free_source_uses_the_arxiv_copy(monkeypatch):
    monkeypatch.setattr(fv, "openalex_locations", lambda doi: WORK)
    monkeypatch.setattr(fv, "sibling_works", lambda title, own_id="": [])
    got = {}

    def fake_arxiv_doc(arxiv_id, paper):
        got["id"] = arxiv_id
        return Document(paper.id, WORK["title"], sections=[Section("1", 1, ["x" * 4000]), Section("2", 1, ["y"])])

    monkeypatch.setattr(fv, "_arxiv_doc", fake_arxiv_doc)
    paper = Paper("10.1145/1")
    doc = fv.OpenAlexFreeSource().fetch(paper)
    assert got["id"] == "1505.04597" and doc.id == "10.1145/1" and paper.title == WORK["title"]
