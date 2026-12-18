"""The Python API: every stage of the pipeline as one plain function on one paper store.

    from eidothea import api as eid

    store = eid.open_store()                      # $EIDOTHEA_DATA/papers.db
    eid.discover(store, "medical_robotics")       # search every source
    eid.snowball(store, "medical_robotics")       # follow citations of the top papers
    eid.recommend(store, "medical_robotics")      # papers like the best ones
    eid.find_missed(store, "medical_robotics")    # papers that read like the field but matched no probe
    eid.scan_venues(store, ["miccai-2025"])       # whole proceedings
    eid.scan_feeds(store)                         # today's papers, before the indexes have them
    for p in eid.search(store, tag="medical_robotics", limit=10):
        print(p["title"])
    eid.fetch_fulltext(store, tag="medical_robotics", limit=50)
    eid.summarize(mode="card")
    print(eid.recall(store, "medical_robotics", set_name="medical_robotics"))

Or the whole field in one call: ``eid.build(store, "medical_robotics")`` (``eidothea build`` on the
command line). Each function returns a plain dict, so results can be logged, compared or sent to a
model as they are. The command-line tools and the MCP server call the same code.
"""

from __future__ import annotations

from pathlib import Path

from eidothea.store import Store


def open_store(path: str | Path | None = None) -> Store:
    """The paper store at ``path`` (default ``$EIDOTHEA_DATA/papers.db``), created if missing."""
    return Store(path)


# ------------------------------------------------------------------------------------------------- find
def discover(store: Store, set_name: str | None = None, *, query: str | None = None, name: str = "query",
             only: list[str] | None = None, sources: list[str] | None = None, start: str | None = None,
             end: str | None = None, per_query: int = 200, incremental: bool = False) -> dict:
    """Search every source with a probe set (or one arXiv-syntax ``query``); see ``eidothea.discover.run``."""
    from eidothea.discover.run import discover as run
    return run(store, set_name=set_name, query=query, name=name, only=only, sources=sources, start=start,
               end=end, per_query=per_query, incremental=incremental)


def snowball(store: Store, set_name: str | None = None, *, ids: list[str] | None = None, seeds: int = 50,
             direction: str = "both", min_links: int = 2) -> dict:
    """References and citations of a set's most cited papers (or of ``ids``), through OpenAlex."""
    from eidothea.discover.snowball import snowball as run
    return run(store, set_name=set_name, ids=ids, seeds=seeds, direction=direction, min_links=min_links)


def scan_venues(store: Store, names: list[str], *, max_papers: int = 0) -> dict[str, dict]:
    """Every paper of the named venues (``eidothea venues list``), in parallel."""
    from concurrent.futures import ThreadPoolExecutor

    from eidothea.discover import venues
    reg = venues.registry()
    unknown = [n for n in names if n not in reg]
    if unknown:
        raise KeyError(f"unknown venues: {', '.join(unknown)}")
    with ThreadPoolExecutor(max(1, min(4, len(names)))) as pool:
        return dict(zip(names, pool.map(lambda n: venues.scan(reg[n], store, max_papers=max_papers), names),
                        strict=True))


def scan_feeds(store: Store, names: list[str] | None = None, *, keep_all: bool = False) -> dict[str, dict]:
    """arXiv daily, Hugging Face papers, bio/medRxiv and journal early access (``eidothea feeds list``)."""
    from eidothea.discover import feeds
    return feeds.scan(names or [], store, keep_all=keep_all)


def watch(store: Store, *, tag: str = "", since: str = "", remember: bool = True) -> dict:
    """Papers new to the store since the previous watch, grouped by probe."""
    from eidothea.discover import feeds
    return feeds.watch(store, tag=tag, since=since, remember=remember)


def ingest(store: Store, items: list[str], *, source: str = "ingest") -> list[int]:
    """Add papers by arXiv id, DOI or paper URL; returns their store ids."""
    from eidothea.discover.ingest import resolve
    return [store.upsert(rec, source)[0] for rec in (resolve(i) for i in items) if rec.get("title")]


def recommend(store: Store, set_name: str | None = None, *, ids: list[str] | None = None, seeds: int = 50,
              limit: int = 500, keep_all: bool = False) -> dict:
    """Papers like the set's most cited (Semantic Scholar recommendations): beyond the citation graph."""
    from eidothea.discover.citations import recommend as run
    return run(store, set_name=set_name, ids=ids, seeds=seeds, limit=limit, keep_all=keep_all)


def enrich(store: Store, tag: str = "", *, steps: tuple[str, ...] = ("abstracts", "artifacts", "stars"),
           limit: int = 200) -> dict:
    """Missing abstracts (Semantic Scholar, IEEE, Springer); Hugging Face artifacts; GitHub stars."""
    from eidothea.discover import enrich as e
    fns = {"abstracts": e.abstracts, "artifacts": e.artifacts, "stars": e.stars}
    return {s: fns[s](store, tag, limit=limit) for s in steps}


def trending(store: Store, tag: str = "", *, days: int = 30, top: int = 30) -> list[dict]:
    """Recent papers ranked by attention (Hacker News, Hugging Face, Bluesky, GitHub)."""
    from eidothea.discover.enrich import trending as run
    return run(store, tag, days=days, top=top)


# ------------------------------------------------------------------------------------------------- read
def search(store: Store, *, tag: str = "", query: str = "", source: str = "", year_from: int = 0,
           year_to: int = 0, order: str = "cited", limit: int = 50) -> list[dict]:
    """Papers in the store; ``tag`` is a set or ``set/probe``, ``order`` cited | new | added."""
    return store.papers(tag=tag, query=query, source=source, year_from=year_from, year_to=year_to,
                        order=order, limit=limit)


def get_paper(store: Store, paper_id: str) -> dict | None:
    """One paper by arXiv id, DOI, OpenAlex id or URL, with its tags and sightings."""
    pid = store.resolve(paper_id)
    if pid is None:
        return None
    return {**(store.get(pid) or {}), "tags": store.tags(pid), "seen": store.sightings(pid)}


def export(store: Store, tag: str, out: str | Path) -> dict:
    """The store's papers for ``tag`` in the scan layout, for ``build-catalog`` and the rest."""
    from eidothea.store_cli import export as run
    return run(store, tag, Path(out))


def rank(store: Store, tag: str, *, top: int = 50, backend: str = "auto") -> dict:
    """The tag's papers ordered by how close they are to its core (embeddings, or TF-IDF without them)."""
    from eidothea.semantic import rank as run
    return run(store, tag, top=top, backend=backend)


def find_missed(store: Store, tag: str, *, top: int = 50, backend: str = "auto") -> dict:
    """Papers in the store that read like the tag's field but matched none of its probes."""
    from eidothea.semantic import rank as run
    return run(store, tag, top=top, backend=backend, outside=True)


def similar(store: Store, paper_id: str, *, top: int = 20, backend: str = "auto") -> dict:
    """Papers in the store most like one paper."""
    from eidothea.semantic import similar as run
    return run(store, paper_id, top=top, backend=backend)


def cite(store: Store, tag: str = "", *, ids: list[str] | None = None, fmt: str = "bibtex", limit: int = 0):
    """BibTeX or RIS text, or CSL-JSON items, for a tag's papers (or ``ids``)."""
    from eidothea import bib
    papers = store.get_many(ids) if ids else store.papers(tag=tag, limit=limit)
    return {"bibtex": bib.bibtex, "ris": bib.ris, "csl-json": bib.csl}[fmt](papers)


def ask(store: Store, question: str, *, tag: str = "", top: int = 8) -> dict:
    """The passages that answer ``question``, and a quote-checked answer when a model server is set."""
    from eidothea.ask import ask as run
    return run(store, question, tag=tag, top=top)


# ------------------------------------------------------------------------------------------------- full text
def fetch_fulltext(store: Store | None = None, *, ids: list[str] | None = None, tag: str = "", limit: int = 0,
                   workers: int = 8, sources: list[str] | None = None) -> int:
    """Full texts (local files, S2ORC, arXiv, PMC, open-access copies) into ``$EIDOTHEA_DATA/fulltext``."""
    from eidothea.fulltext import fetch
    argv = ["--workers", str(workers)]
    if ids:
        argv += ["--ids", *ids]
    if store is not None and not ids:
        argv += ["--store", str(store.path)] + (["--tag", tag] if tag else [])
    if limit:
        argv += ["--limit", str(limit)]
    if sources:
        argv += ["--sources", *sources]
    return fetch.main(argv)


def find_free(paper_id: str, *, github: bool = True) -> dict:
    """Legal free versions of a paywalled paper (open-access copies, preprints, author pages)."""
    from eidothea.fulltext.free_versions import find_free as run
    return run(paper_id, github=github)


def summarize(*, ids: list[str] | None = None, mode: str = "auto", workers: int = 8) -> int:
    """Evidence cards, and verified model summaries when a model server is set (``EIDOTHEA_LLM_URL``)."""
    from eidothea.summarize import cli
    return cli.main(["--mode", mode, "--workers", str(workers)] + (["--ids", *ids] if ids else []))


# ------------------------------------------------------------------------------------------------- measure
def recall(store: Store, name: str, *, set_name: str = "", since: int = 0) -> dict:
    """Share of reference set ``name`` (built from survey reference lists) that the store holds."""
    from eidothea.recall import evaluate
    return evaluate(name, store, set_name=set_name, since=since)


def build(store: Store, set_name: str, **kw) -> dict:
    """The whole field in one call: discover, snowball, venues, feeds, export, catalog; see ``eidothea.pipeline``."""
    from eidothea.pipeline import build as run
    return run(store, set_name, **kw)


def doctor() -> dict:
    """What is configured: settings, sources, model tier, store, data directory."""
    from eidothea.pipeline import doctor as run
    return run()
