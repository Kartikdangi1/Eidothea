"""Offline tests for full-text parsing and the local source chain (no network)."""

import gzip
import io
import itertools
import json
import shutil
import tarfile
import threading
import time
import zipfile

import pytest

from eidothea import http
from eidothea.fulltext import fetch, parsers, pdf
from eidothea.fulltext.document import Document, Section, from_markdown, path_for
from eidothea.fulltext.sources import LocalSource, Paper, file_key

BODY = ("We propose a sparse spiking controller that reaches 91.5 % success on the benchmark. " * 25).strip()

LATEXML = f"""<html><body><nav>Skip me</nav><div class="feedback">Content selection saved.</div>
<article class="ltx_document">
<h1 class="ltx_title ltx_title_document">A Sparse Controller</h1>
<div class="ltx_authors">Jane Doe</div>
<div class="ltx_abstract"><h6 class="ltx_title ltx_title_abstract">Abstract</h6>
<p class="ltx_p">We study sparse control with <math alttext="k=3" display="inline"><mi>k</mi></math> winners.</p></div>
<section class="ltx_section"><h2 class="ltx_title ltx_title_section">1 Introduction</h2>
<div class="ltx_para"><p class="ltx_p">{BODY}</p></div>
<table class="ltx_equation ltx_eqn_table"><tr><td><math alttext="E=mc^2"><mi>E</mi></math></td><td>(1)</td></tr></table>
<section class="ltx_subsection"><h3 class="ltx_title ltx_title_subsection">1.1 Setting</h3>
<div class="ltx_para"><p class="ltx_p">{BODY}<span class="ltx_note ltx_role_footnote">a footnote</span></p></div>
</section></section>
<figure class="ltx_table"><figcaption>Table 1: Success rates.</figcaption>
<table class="ltx_tabular"><tr><th>Method</th><th>Success</th></tr><tr><td>Ours</td><td>91.5</td></tr></table></figure>
<section class="ltx_bibliography"><h2 class="ltx_title">References</h2><p class="ltx_p">[1] Someone. 2020.</p></section>
</article></body></html>"""

JATS = f"""<?xml version="1.0"?><article xmlns:mml="http://www.w3.org/1998/Math/MathML">
<front><article-meta><title-group><article-title>Hurdle Dynamics</article-title></title-group>
<abstract><p>We measured joint moments.</p></abstract></article-meta></front>
<body><sec><title>Methods</title><p>{BODY}</p>
<sec><title>Participants</title><p>Sixteen athletes with <inline-formula><tex-math>n=16</tex-math></inline-formula>.</p>
<p>{BODY}</p></sec></sec>
<sec><title>Results</title><p>Moments were higher.<fig><caption><p>inline figure text</p></caption></fig></p></sec></body>
<floats-group><fig><label>Figure 1</label><caption><p>Joint moments.</p></caption></fig>
<table-wrap><label>Table 1</label><caption><p>Peaks.</p></caption><table><tr><td>Hip</td><td>6.58</td></tr></table>
</table-wrap></floats-group>
<back><ref-list><ref><mixed-citation>Ref one.</mixed-citation></ref></ref-list></back></article>"""


def test_latexml_html_keeps_the_paper_and_drops_the_rest():
    d = parsers.latexml_html("2501.00001", LATEXML)
    assert d.title == "A Sparse Controller"
    assert d.abstract == "We study sparse control with $k=3$ winners."
    assert [s.title for s in d.sections] == ["1 Introduction", "1.1 Setting"]
    assert [s.level for s in d.sections] == [1, 2]
    assert "$E=mc^2$ (1)" in d.sections[0].paragraphs   # display equation kept as a paragraph
    text = d.text()
    assert "Skip me" not in text and "Content selection" not in text and "Jane Doe" not in text
    assert "footnote" not in text and "Someone. 2020" not in text
    assert d.captions == ["Table 1: Success rates."]
    assert d.tables == ["| Method | Success |\n| Ours | 91.5 |"]
    assert d.usable()


def test_jats_sections_formulas_floats():
    d = parsers.jats("10.1/x", JATS)
    assert d.title == "Hurdle Dynamics" and d.abstract == "We measured joint moments."
    assert [(s.title, s.level) for s in d.sections] == [("Methods", 1), ("Participants", 2), ("Results", 1)]
    assert "Sixteen athletes with $n=16$ ." in d.sections[1].paragraphs
    assert d.sections[2].paragraphs == ["Moments were higher."]
    assert "Figure 1 Joint moments." in d.captions and "Table 1 Peaks." in d.captions
    assert d.tables == ["| Hip | 6.58 |"]
    assert "Ref one" not in d.text()


def test_tei_from_grobid():
    xml = f"""<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>T</title></titleStmt>
    </fileDesc><profileDesc><abstract><p>Abs.</p></abstract></profileDesc></teiHeader><text><body>
    <div><head n="1">Introduction</head><p>{BODY}</p></div><div><head n="2.1">Setup</head><p>{BODY}</p></div>
    <figure><head>Fig. 1</head><figDesc>A plot.</figDesc></figure></body></text></TEI>"""
    d = parsers.tei("x", xml)
    assert (d.title, d.abstract) == ("T", "Abs.")
    assert [(s.title, s.level) for s in d.sections] == [("Introduction", 1), ("Setup", 2)]
    assert d.captions == ["Fig. 1 A plot."] and d.usable()


def test_s2orc_record_spans():
    text = f"Title Here\nIntro\n{BODY}\nReferences\nRef A."
    i_title, i_intro = text.index("Title Here"), text.index("Intro")
    i_body, i_refs = text.index(BODY), text.index("References")
    ann = {"title": json.dumps([{"start": i_title, "end": i_title + 10}]),
           "sectionheader": json.dumps([{"start": i_intro, "end": i_intro + 5, "attributes": {"n": "1"}},
                                        {"start": i_refs, "end": i_refs + 10}]),
           "paragraph": json.dumps([{"start": i_body, "end": i_body + len(BODY)},
                                    {"start": i_refs + 11, "end": len(text)}])}
    d = parsers.s2orc("x", {"content": {"text": text, "annotations": ann}})
    assert d.title == "Title Here"
    assert [(s.title, len(s.paragraphs)) for s in d.sections] == [("1 Intro", 1)]   # references dropped


def test_from_markdown_and_pdf_lines():
    d = from_markdown("x", f"# Paper\n\n## Abstract\n\nShort.\n\n## 1 Intro\n\n{BODY}\n\n## References\n\n[1] A.",
                      source="t", fmt="markdown")
    assert d.title == "Paper" and d.abstract == "Short." and [s.title for s in d.sections] == ["1 Intro"]
    lines = ["A Long Enough Paper Title", "Abstract", "We do things.", "", "I. INTRODUCTION", BODY, "",
             "A. Setting", BODY, "", "REFERENCES", "[1] Someone."]
    p = pdf.from_lines("x", lines, source="t")
    assert p.abstract == "We do things."
    assert [(s.title, s.level) for s in p.sections] == [("I. INTRODUCTION", 1), ("A. Setting", 2)]
    assert "Someone" not in p.text()


def test_file_keys_and_paths(tmp_path):
    assert file_key("2503.00713v3.pdf") == "2503.00713" and file_key("2503.00713") == "2503.00713"
    assert file_key("10.1101_2024.01.01.1.meca") == "10.1101_2024.01.01.1"
    assert path_for(tmp_path, "2503.00713", ".json").name == "2503.00713.json"   # not 2503.json
    doc = Document("2503.00713", "T", sections=[Section("S", 1, ["p"])])
    assert Document.load(doc.save(tmp_path)).sections[0].paragraphs == ["p"]


def test_local_source_reads_html_and_meca(tmp_path):
    (tmp_path / "2501.00001v2.html").write_text(LATEXML)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.xml", "<manifest/>")
        z.writestr("content/paper.xml", JATS)
    (tmp_path / "10.1101_2024.01.01.1.meca").write_bytes(buf.getvalue())
    src = LocalSource([str(tmp_path)])
    assert src.fetch(Paper("2501.00001")).title == "A Sparse Controller"
    assert src.fetch(Paper("10.1101/2024.01.01.1")).title == "Hurdle Dynamics"
    assert src.fetch(Paper("2501.99999")) is None


def test_fetch_cli_local_only(tmp_path):
    local = tmp_path / "bulk"
    local.mkdir()
    (local / "2501.00001.html").write_text(LATEXML)
    out = tmp_path / "ft"
    assert fetch.main(["--ids", "2501.00001", "2501.00002", "--local", str(local), "--sources", "local",
                       "--out", str(out)]) == 0
    rows = [json.loads(x) for x in (out / "index.jsonl").read_text().splitlines()]
    assert {r["id"]: r["status"] for r in rows} == {"2501.00001": "full", "2501.00002": "missing"}
    assert (out / "missing.txt").read_text().split() == ["2501.00002"]
    assert fetch.main(["--ids", "2501.00001", "--local", str(local), "--sources", "local", "--out", str(out)]) == 0
    assert len((out / "index.jsonl").read_text().splitlines()) == 2   # already fetched: skipped


@pytest.mark.skipif(not shutil.which("pandoc"), reason="pandoc not installed")
def test_latex_source_through_pandoc():
    body = BODY.replace("%", r"\%")
    tex = (r"\documentclass{article}\title{Tex Paper}\begin{document}\maketitle"
           r"\begin{abstract}Short abstract.\end{abstract}"
           rf"\section{{Introduction}}{body} We use $x^2$.\section{{Results}}{body}\end{{document}}")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo("paper/main.tex")
        info.size = len(tex.encode())
        tar.addfile(info, io.BytesIO(tex.encode()))
        evil = tarfile.TarInfo("../escape.tex")          # must not be written outside the temp dir
        evil.size = 3
        tar.addfile(evil, io.BytesIO(b"bad"))
    d = parsers.latex_source("x", buf.getvalue())
    assert d is not None and [s.title for s in d.sections] == ["Introduction", "Results"]
    assert (d.title, d.abstract) == ("Tex Paper", "Short abstract.")
    assert "$x^2$" in d.text() and d.usable()
    single = parsers.latex_source("y", gzip.compress(tex.encode()))
    assert single is not None and single.usable()


def test_hosts_are_paced_separately():
    http._hosts.clear()
    gap = 0.15
    starts: dict[str, list[float]] = {"a": [], "b": []}

    def hit(name: str) -> None:
        http._host(name, gap).wait()
        starts[name].append(time.monotonic())

    t0 = time.monotonic()
    threads = [threading.Thread(target=hit, args=(n,)) for n in ("a", "a", "a", "b", "b", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for times in starts.values():
        times.sort()
        assert all(b - a >= gap * 0.9 for a, b in itertools.pairwise(times))
    assert time.monotonic() - t0 < gap * 3.5   # the two hosts ran side by side, not one after the other


def test_arxiv_pacing_follows_arxiv_rules():
    assert http.pace_key("https://export.arxiv.org/api/query?search_query=x") == "export.arxiv.org/api"
    assert http.pace_key("https://export.arxiv.org/html/2503.00713") == "export.arxiv.org"
    assert http.HOST_GAPS["export.arxiv.org/api"] >= 3 and "export.arxiv.org/api" in http.EXCLUSIVE
    assert http.HOST_GAPS["arxiv.org"] >= 15                     # robots.txt crawl-delay


def test_exclusive_hosts_allow_one_request_at_a_time():
    http._hosts.clear()
    host = http._Host(0.05, exclusive=True)
    inside, peak = [0], [0]
    lock = threading.Lock()

    def hit() -> None:
        with host:
            with lock:
                inside[0] += 1
                peak[0] = max(peak[0], inside[0])
            time.sleep(0.05)
            with lock:
                inside[0] -= 1

    threads = [threading.Thread(target=hit) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak[0] == 1
