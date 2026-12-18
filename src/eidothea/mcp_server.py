"""Eidothea as an MCP server: any MCP-capable model can run the whole research pipeline.

    pip install "eidothea[mcp]"
    eidothea mcp                     # stdio server; register it in your MCP client (see README)

Design, after what worked in a production scraping pipeline:

* **Compact by default.** Paper lists carry ids, titles, years, venues and status, never full text;
  ``get_paper`` returns one paper at the depth asked for (meta, evidence card, verified summary, one
  section, or the full text, capped).
* **Long work runs in the background.** ``discover``, ``snowball``, ``scan_venues``, ``fetch_fulltext``,
  ``summarize`` and ``recall_build`` start a subprocess and return a job id at once; ``job_status``
  reports progress, per-source health (OK/WARN/FAIL) and the log tail. A subprocess always runs the
  code on disk, so a server that has been up for days never runs stale logic for them.
* **Quick tools run in-process** (search, lookups, recall evaluation, venue sniffing) and never print
  to stdout, which the stdio transport owns.
* **Two tiers.** Everything works with no model (evidence cards). With ``EIDOTHEA_LLM_URL`` and
  ``EIDOTHEA_LLM_MODEL`` set, ``summarize`` also writes model summaries verified against the full text.
"""

from __future__ import annotations

import contextlib
import functools
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from eidothea import __version__, config, taxonomy
from eidothea.fulltext.document import Document, path_for
from eidothea.paths import data_dir
from eidothea.probes import sets
from eidothea.store import Store

try:
    from fastmcp import FastMCP
    from fastmcp.exceptions import ToolError
except ImportError:  # pragma: no cover - the server is an optional extra
    FastMCP = None

    class ToolError(Exception):
        pass

INSTRUCTIONS = """Eidothea maps research literature: it finds papers from many sources into one store, measures
coverage, fetches full texts and writes summaries whose every claim is checked against the paper.

How to work:
1. overview() first: store size, which sources and keys are on, recent jobs.
2. Find papers: build(set=...) does a whole field in one job (discover, snowball, venues, feeds, catalog).
   Or stage by stage: discover(set=...) runs a probe set across arXiv, OpenAlex, Semantic Scholar, Europe PMC,
   OpenReview and preprint servers; feeds_scan() reads today's papers before the indexes have them;
   snowball(set=...) follows citations of the set's top papers (this finds what keywords miss);
   scan_venues([...]) reads whole proceedings. These are background jobs: call job_status(job_id) every
   minute or so, not in a tight loop.
3. Measure coverage: recall_eval(name, set=...) against a reference set built from survey reference lists
   (recall_build). Use the misses to decide the next probe, venue or source.
4. Read efficiently: search_papers() for compact lists; get_paper(id, view="card") gives the paper's own key
   sentences; view="summary" the verified model summary; view="section"/"fulltext" only when needed.
5. Evidence: say whether a claim comes from a verified summary, the full text, or only an abstract. Counts and
   scores are triage, not findings. Never invent paper ids; use the ids these tools return.
"""

_SERVER_STARTED = time.time()
_JOBS: dict[str, subprocess.Popen] = {}
_LONG = {"build", "discover", "snowball", "recommend", "enrich", "venues", "feeds", "fetch-fulltext", "summarize",
         "recall", "ingest", "semantic"}


def quiet(fn):
    """Run a tool with stdout pointed at stderr: the stdio transport owns stdout."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with contextlib.redirect_stdout(sys.stderr):
            try:
                return fn(*args, **kwargs)
            except ToolError:
                raise
            except Exception as exc:
                raise ToolError(f"{exc.__class__.__name__}: {exc}") from exc
    return wrapper


# ---------------------------------------------------------------------------------------------------- jobs

def jobs_dir() -> Path:
    d = data_dir() / "jobs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def start_job(command: str, args: list[str], *, progress: bool = False) -> dict:
    if command not in _LONG:
        raise ToolError(f"{command} cannot run as a job")
    job = f"{command}-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid() % 1000:03d}{len(_JOBS):02d}"
    log = jobs_dir() / f"{job}.log"
    prog = jobs_dir() / f"{job}.progress.json"
    argv = [sys.executable, "-m", "eidothea.cli", command, *args]
    if progress:
        argv += ["--progress", str(prog)]
    with log.open("w") as f:
        proc = subprocess.Popen(argv, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env={**os.environ, "PYTHONUNBUFFERED": "1"}, start_new_session=True)
    _JOBS[job] = proc
    meta = {"job_id": job, "command": command, "args": args, "pid": proc.pid, "log": str(log),
            "progress": str(prog) if progress else "", "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (jobs_dir() / f"{job}.json").write_text(json.dumps(meta, indent=1))
    return {"job_id": job, "started": True, "poll": "job_status(job_id)"}


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def job_info(job_id: str, log_lines: int = 15) -> dict:
    path = jobs_dir() / f"{job_id}.json"
    if not path.exists():
        raise ToolError(f"no job {job_id}; list_jobs() shows the known ones")
    meta = json.loads(path.read_text())
    proc = _JOBS.get(job_id)
    if proc is not None:
        code = proc.poll()
        running = code is None
    else:
        running, code = _alive(meta["pid"]), None
    out = {"job_id": job_id, "command": meta["command"], "args": meta["args"], "started": meta["started"],
           "running": running, "exit_code": code}
    log = Path(meta["log"])
    if log.exists():
        lines = log.read_text(errors="replace").splitlines()
        out["log_tail"] = lines[-log_lines:]
    if meta.get("progress") and Path(meta["progress"]).exists():
        try:
            prog = json.loads(Path(meta["progress"]).read_text())
        except json.JSONDecodeError:
            prog = {}
        out["progress"] = {k: prog[k] for k in ("phase", "run_status", "sources", "health", "store") if k in prog}
    return out


# ------------------------------------------------------------------------------------------------- helpers

def _store() -> Store:
    return Store()


def _paper_files(pid_public: str) -> tuple[Path, Path]:
    return path_for(data_dir() / "fulltext", pid_public, ".json"), path_for(data_dir() / "summaries", pid_public, ".json")


def _brief(store: Store, p: dict) -> dict:
    ft, sm = _paper_files(p["id"])
    status = ""
    if sm.exists():
        try:
            status = json.loads(sm.read_text()).get("status", "")
        except json.JSONDecodeError:
            status = ""
    return {"id": p["id"], "title": p.get("title"), "year": p.get("year"), "venue": p.get("venue") or "",
            "cited_by": p.get("cited_by") or 0, "tags": store.tags(p["pid"])[:6],
            "has_fulltext": ft.exists(), "summary": status}


def _resolve(store: Store, paper_id: str) -> dict:
    pid = store.resolve(paper_id)
    if pid is None:
        raise ToolError(f"{paper_id} is not in the store; use search_papers() or ingest([...]) first")
    return store.get(pid)


# ------------------------------------------------------------------------------------------------- server

def build() -> FastMCP:
    if FastMCP is None:
        raise SystemExit('the MCP server needs fastmcp: pip install "eidothea[mcp]"')
    mcp = FastMCP("eidothea", instructions=INSTRUCTIONS, version=__version__)

    @mcp.tool
    @quiet
    def overview() -> dict:
        """Start here: store size and contents, which sources and keys are on, the model tier, venues, recall
        sets and recent jobs."""
        from eidothea.discover import sources as dsrc
        from eidothea.discover.venues import registry
        from eidothea.fulltext.sources import default_chain
        from eidothea.summarize import llm

        store = _store()
        recall_sets = sorted(p.stem for p in (data_dir() / "recall").glob("*.jsonl")
                             if not p.name.endswith(".history.jsonl")) if (data_dir() / "recall").exists() else []
        return {
            "version": __version__, "data_dir": str(data_dir()), "store": store.stats(),
            "discovery_sources": {n: {"on": cls().available()[0], "default": cls.default, "needs": cls.needs}
                                  for n, cls in dsrc.ALL.items()},
            "fulltext_sources": {s.name: s.available()[0] for s in default_chain([], None)},
            "model_summaries": llm.available()[0],
            "settings_set": [c["name"] for c in config.status() if c["set"]],
            "venues": len(registry()), "recall_sets": recall_sets,
            "recent_jobs": [p.stem for p in sorted(jobs_dir().glob("*.json"), reverse=True)
                            if not p.name.endswith(".progress.json")][:5],
        }

    @mcp.tool
    @quiet
    def list_fields() -> dict:
        """The built-in probe sets (focused questions) and taxonomies (whole-field maps)."""
        out = {}
        for name in sets.BUILTIN:
            mod = sets.load(name)
            out[name] = {"probes": len(mod.PROBES), "groups": {k: len(v) for k, v in sets.groups(mod).items()},
                         "about": (mod.__doc__ or "").strip().splitlines()[0]}
        return {"probe_sets": out, "taxonomies": [t.removesuffix("_taxonomy") for t in taxonomy.BUILTIN]}

    @mcp.tool
    @quiet
    def discover(set: str = "", query: str = "", sources: list[str] | None = None, start: str = "",
                 end: str = "", per_query: int = 200, only: list[str] | None = None) -> dict:
        """Background job: run a probe set (or one arXiv-syntax query) across sources into the store.
        sources: arxiv openalex s2 europepmc (default) + crossref dblp scholar. start/end: YYYY-MM."""
        if not set and not query:
            raise ToolError("pass set= (see list_fields) or query=")
        args = ["--set", set] if set else ["--query", query]
        if only:
            args += ["--only", *only]
        if sources:
            args += ["--sources", *sources]
        if start:
            args += ["--from", start]
        if end:
            args += ["--to", end]
        return start_job("discover", [*args, "--per-query", str(per_query)], progress=True)

    @mcp.tool
    @quiet
    def snowball(set: str = "", ids: list[str] | None = None, seeds: int = 50, direction: str = "both",
                 min_links: int = 2) -> dict:
        """Background job: follow references (backward) and citations (forward) of a set's top papers, or of
        given ids. Finds papers keyword probes miss."""
        if not set and not ids:
            raise ToolError("pass set= or ids=")
        args = ["--set", set] if set else ["--ids", *ids]
        return start_job("snowball", [*args, "--seeds", str(seeds), "--direction", direction,
                                      "--min-links", str(min_links)], progress=True)

    @mcp.tool
    @quiet
    def list_venues() -> dict:
        """Registered venues (proceedings sites and OpenAlex venues) that scan_venues can read completely."""
        from eidothea.discover.venues import registry
        return {"venues": [{"name": e["name"], "venue": e.get("venue", ""), "kind": "openalex" if
                            e.get("openalex_source") else e.get("platform", "site")} for e in registry().values()]}

    @mcp.tool
    @quiet
    def scan_venues(names: list[str], max_papers: int = 0) -> dict:
        """Background job: read every paper of these venues into the store (see list_venues)."""
        args = ["scan", *names]
        if max_papers:
            args += ["--max-papers", str(max_papers)]
        return start_job("venues", args, progress=True)

    @mcp.tool
    @quiet
    def sniff_venue(url: str) -> dict:
        """What a proceedings or journal page is and which link pattern leads to its papers."""
        from eidothea.discover.venues import sniff
        return sniff(url)

    @mcp.tool
    @quiet
    def add_venue(name: str, url: str = "", links: str = "", openalex_search: str = "", year: int = 0) -> dict:
        """Register a venue: a site (url + links regex, or found by sniffing) or an OpenAlex venue
        (openalex_search, for paywalled publishers)."""
        from eidothea.discover import venues
        argv = (["add-openalex", name, openalex_search] + (["--year", str(year)] if year else [])) if openalex_search \
            else (["add", name, url] + (["--links", links] if links else []) + (["--year", str(year)] if year else []))
        code = venues.main(argv)
        if code:
            raise ToolError(f"could not add {name}; try sniff_venue(url) and pass links=")
        return {"added": name, "venue": venues.registry()[name]}

    @mcp.tool
    @quiet
    def venue_candidates(limit: int = 20) -> dict:
        """Venues the store's tagged papers come from that are not registered yet: what to add next."""
        from eidothea.discover.venues import candidates
        return {"candidates": candidates(_store(), limit)}

    @mcp.tool
    @quiet
    def ingest(items: list[str], tag: str = "") -> dict:
        """Add papers by arXiv id, DOI or URL. Up to 5 run at once; more start a background job."""
        if len(items) > 5:
            return start_job("ingest", [*items] + (["--tag", tag] if tag else []))
        from eidothea.discover.ingest import resolve
        from eidothea.discover.run import Tagger, store_record
        store, tagger, out = _store(), Tagger(), []
        for item in items:
            rec = resolve(item)
            if not rec.get("title"):
                out.append({"item": item, "found": False})
                continue
            _kept, added = store_record(store, tagger, rec, "ingest", "mcp", origin=tag)
            out.append({"item": item, "found": True, "added": added, "id": store.get(store.find(rec))["id"],
                        "title": rec["title"]})
        return {"results": out}

    @mcp.tool
    @quiet
    def import_references(path: str, source: str = "import", tag: str = "") -> dict:
        """Import a BibTeX, RIS or CSV file (Google Scholar export, Publish or Perish, Zotero, Mendeley)."""
        from eidothea.discover.ingest import parse_refs
        from eidothea.discover.run import Tagger, store_record
        p = Path(path).expanduser()
        if not p.exists():
            raise ToolError(f"no file {p}")
        store, tagger = _store(), Tagger()
        recs = parse_refs(p)
        added = sum(store_record(store, tagger, r, f"import:{source}", "mcp", origin=tag)[1] for r in recs)
        return {"references": len(recs), "new": added}

    @mcp.tool
    @quiet
    def search_papers(query: str = "", tag: str = "", source: str = "", year_from: int = 0, year_to: int = 0,
                      order: str = "cited", limit: int = 25) -> dict:
        """Compact list of stored papers (no text). tag: a set or set/probe; source: arxiv, openalex,
        snowball, venue, import, ...; order: cited | new | added."""
        store = _store()
        rows = store.papers(query=query, tag=tag, source=source, year_from=year_from, year_to=year_to,
                            order=order, limit=min(max(1, limit), 100))
        return {"papers": [_brief(store, p) for p in rows]}

    @mcp.tool
    @quiet
    def get_paper(paper_id: str, view: str = "meta", section: str = "", max_chars: int = 12000) -> dict:
        """One paper. view: meta (record, sightings, section list) | card (its own key sentences, no model) |
        summary (verified model summary) | section (one section by title) | fulltext (capped at max_chars)."""
        store = _store()
        p = _resolve(store, paper_id)
        ft, sm = _paper_files(p["id"])
        doc = Document.load(ft) if ft.exists() else None
        if view == "meta":
            out = {k: p.get(k) for k in ("id", "title", "year", "date", "venue", "doi", "arxiv", "openalex", "authors",
                                         "abstract", "url", "pdf_url", "cited_by", "code")}
            out["tags"] = store.tags(p["pid"])
            out["found_by"] = sorted({s["source"] for s in store.sightings(p["pid"])})
            out["fulltext"] = ({"source": doc.source, "sections": [s.title for s in doc.sections if s.title]}
                               if doc else "not fetched: fetch_fulltext(ids=[...])")
            out["summary"] = json.loads(sm.read_text()).get("status") if sm.exists() else "none: summarize(ids=[...])"
            return out
        if view in ("card", "summary"):
            if not sm.exists():
                raise ToolError(f"no summary yet: fetch_fulltext(ids=['{p['id']}']) then summarize(ids=['{p['id']}'])")
            r = json.loads(sm.read_text())
            if view == "card":
                return {"id": p["id"], "title": r.get("title"), "card": r.get("card"), "note": "verbatim sentences"}
            if not r.get("summary"):
                raise ToolError("only an evidence card exists: set EIDOTHEA_LLM_URL/EIDOTHEA_LLM_MODEL and summarize")
            return {"id": p["id"], "status": r["status"], "checked": r.get("checked"), "model": r.get("model"),
                    "summary": r["summary"]}
        if doc is None:
            raise ToolError(f"no full text yet: fetch_fulltext(ids=['{p['id']}'])")
        if view == "section":
            want = section.lower()
            hits = [s for s in doc.sections if want and want in (s.title or "").lower()]
            if not hits:
                raise ToolError(f"no section matching {section!r}; sections: {[s.title for s in doc.sections][:40]}")
            text = "\n\n".join(f"## {s.title}\n" + "\n\n".join(s.paragraphs) for s in hits)
        elif view == "fulltext":
            text = doc.to_markdown()
        else:
            raise ToolError("view must be meta, card, summary, section or fulltext")
        return {"id": p["id"], "chars": len(text), "truncated": len(text) > max_chars, "text": text[:max_chars]}

    @mcp.tool
    @quiet
    def fetch_fulltext(ids: list[str] | None = None, tag: str = "", limit: int = 50,
                       sources: list[str] | None = None) -> dict:
        """Background job: full texts for papers (ids, or the most cited papers of a tag)."""
        args = ["--ids", *ids] if ids else ["--store", "--tag", tag, "--limit", str(limit)]
        if sources:
            args += ["--sources", *sources]
        return start_job("fetch-fulltext", args)

    @mcp.tool
    @quiet
    def find_free(ids: list[str], github: bool = True) -> dict:
        """Legal free versions of paywalled papers (DOIs): the arXiv preprint, free-to-read publisher PDFs,
        repository and conference copies, author pages, the authors' GitHub repos. Up to 5 ids; nothing is
        downloaded. Shadow libraries are never used."""
        from eidothea.fulltext.free_versions import find_free as ff
        if len(ids) > 5:
            raise ToolError("at most 5 ids per call; fetch_fulltext tries these routes for any number of papers")
        return {"papers": [ff(i, github=github) for i in ids]}

    @mcp.tool
    @quiet
    def summarize(ids: list[str] | None = None, mode: str = "auto", workers: int = 8) -> dict:
        """Background job: evidence cards, and verified model summaries when a model server is configured
        (mode auto | card | model). Runs on fetched full texts."""
        args = ["--mode", mode, "--workers", str(workers)] + (["--ids", *ids] if ids else [])
        return start_job("summarize", args)

    @mcp.tool
    @quiet
    def build_catalog(set: str, top: int = 8) -> dict:
        """Ranked catalog and per-probe growth tables for a set's papers in the store; returns the paths and
        the first lines of the tables."""
        from eidothea.report import build_catalog as bc
        from eidothea.store_cli import export
        out = data_dir() / "scans" / f"{set}_store"
        export(_store(), set, out)
        args = [str(out), "--top", str(top)]
        if (data_dir() / "summaries" / "index.jsonl").exists():
            args += ["--summaries", str(data_dir() / "summaries")]
        bc.main(args)
        tables = (out / "tables.md").read_text().splitlines()
        return {"catalog": str(out / "catalog.tsv"), "tables": str(out / "tables.md"), "head": tables[:40]}

    @mcp.tool
    @quiet
    def recall_build(name: str, surveys: list[str], min_year: int = 0) -> dict:
        """Background job: add the reference lists of survey papers (arXiv ids or DOIs) to reference set `name`."""
        return start_job("recall", ["build", name, "--survey", *surveys] +
                         (["--min-year", str(min_year)] if min_year else []))

    @mcp.tool
    @quiet
    def recall_eval(name: str, set: str = "", since: int = 0) -> dict:
        """Coverage: share of reference set `name` in the store (and tagged for `set`), by venue kind, year and
        survey; which sources found the hits (and which only they found); the first misses."""
        from eidothea.recall import evaluate
        r = evaluate(name, _store(), set_name=set, since=since)
        if not r["reference_papers"]:
            raise ToolError(f"reference set {name!r} is empty: recall_build(name, surveys=[...]) first")
        r["misses"] = r["misses"][:15]
        r["by_year"] = dict(list(r["by_year"].items())[:12])
        return r

    @mcp.tool
    @quiet
    def build(set: str, start: str = "", fulltext: int = 0, summarize: bool = False,
              skip: list[str] | None = None) -> dict:
        """Background job: a whole field in one go (discover, snowball, venues, feeds, ranked catalog; full
        texts of the `fulltext` most cited and summaries on request). `start` is YYYY-MM; `skip` leaves stages
        out (discover, snowball, venues, feeds, catalog). Poll job_status; the log ends with a stage table."""
        args = [set] + (["--from", start] if start else []) + (["--fulltext", str(fulltext)] if fulltext else [])
        args += (["--summarize"] if summarize else []) + (["--skip", *skip] if skip else [])
        return start_job("build", args)

    @mcp.tool
    @quiet
    def recommend(set: str, seeds: int = 50) -> dict:
        """Background job: Semantic Scholar's recommendations for the set's most cited papers (finds work that
        neither cites nor is cited by them); kept when they match a probe."""
        return start_job("recommend", ["--set", set, "--seeds", str(seeds)])

    @mcp.tool
    @quiet
    def enrich(tag: str = "", only: list[str] | None = None, limit: int = 200) -> dict:
        """Background job: fill missing abstracts (Semantic Scholar; IEEE/Springer with keys), Hugging Face
        models/datasets per arXiv paper, GitHub stars. `only`: abstracts, artifacts, stars."""
        return start_job("enrich", (["--tag", tag] if tag else []) + (["--only", *only] if only else []) +
                         ["--limit", str(limit)])

    @mcp.tool
    @quiet
    def find_missed(tag: str, top: int = 30) -> dict:
        """Papers already in the store that read like `tag`'s field but matched none of its probes: candidates
        for a new probe or a manual look. Uses embeddings when installed, else TF-IDF."""
        from eidothea import api
        r = api.find_missed(_store(), tag, top=top)
        return {k: r[k] for k in ("tag", "backend", "profile", "scored")} | {"papers": r["papers"]}

    @mcp.tool
    @quiet
    def similar_papers(paper_id: str, top: int = 15) -> dict:
        """Papers in the store most like one paper (by meaning)."""
        from eidothea import api
        try:
            return api.similar(_store(), paper_id, top=top)
        except KeyError as e:
            raise ToolError(str(e)) from None

    @mcp.tool
    @quiet
    def trending(tag: str = "", days: int = 30, top: int = 20) -> dict:
        """Recent papers ranked by attention: Hacker News points, Hugging Face upvotes and downloads,
        Bluesky likes, GitHub stars (from feeds_scan and enrich)."""
        from eidothea import api
        return {"papers": api.trending(_store(), tag, days=days, top=top)}

    @mcp.tool
    @quiet
    def ask(question: str, tag: str = "", top: int = 8) -> dict:
        """Answer a question from the papers: the best passages of their full texts (or abstracts), and, with
        a model server set, an answer whose every quote is checked against its paper (`verified`)."""
        from eidothea import api
        r = api.ask(_store(), question, tag=tag, top=top)
        for p in r["passages"]:
            p["text"] = p["text"][:1200]
        return r

    @mcp.tool
    @quiet
    def doctor() -> dict:
        """What is configured: every setting (set or not; secret values never shown) and what it unlocks,
        sources and what they need, model tier, MCP, store."""
        from eidothea.pipeline import doctor as run
        return run()

    @mcp.tool
    @quiet
    def feeds_scan(names: list[str] | None = None, keep_all: bool = False) -> dict:
        """Background job: read the early-discovery feeds (arXiv daily RSS, Hugging Face daily papers,
        bioRxiv/medRxiv, journal early-access tables of contents) and store the papers that match a probe.
        Papers appear here days before OpenAlex or Semantic Scholar index them."""
        return start_job("feeds", ["scan", *(names or [])] + (["--keep-all"] if keep_all else []))

    @mcp.tool
    @quiet
    def watch(since: str = "", tag: str = "", limit: int = 60, peek: bool = False) -> dict:
        """Papers new to the store since the previous watch (or ISO time `since`), grouped by probe; `tag`
        narrows to one set or probe (e.g. medical_robotics). Moves the watch mark unless `peek`."""
        from eidothea.discover.feeds import watch as w
        return w(_store(), since=since, tag=tag, limit=limit, remember=not peek)

    @mcp.tool
    @quiet
    def job_status(job_id: str, log_lines: int = 15) -> dict:
        """Progress of a background job: running, exit code, per-source health, log tail."""
        return job_info(job_id, log_lines)

    @mcp.tool
    @quiet
    def list_jobs(limit: int = 10) -> dict:
        """The most recent background jobs."""
        names = [p.name[:-5] for p in sorted(jobs_dir().glob("*.json"), reverse=True)
                 if not p.name.endswith(".progress.json")][:limit]
        return {"jobs": [{k: v for k, v in job_info(n, 0).items() if k != "log_tail"} for n in names]}

    @mcp.tool
    @quiet
    def check_server_freshness() -> dict:
        """Whether this server process predates edits to Eidothea's code. Background jobs always run current
        code; in-process tools need a server restart after an edit."""
        root = Path(__file__).resolve().parent
        newer = sorted(str(p.relative_to(root)) for p in root.rglob("*.py") if p.stat().st_mtime > _SERVER_STARTED)
        return {"fresh": not newer, "started": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(_SERVER_STARTED)),
                "edited_since": newer[:20]}

    @mcp.resource("eidothea://probe-set/{name}")
    def probe_set(name: str) -> str:
        """The queries of one probe set, as JSON."""
        mod = sets.load(name)
        return json.dumps({"about": (mod.__doc__ or "").strip(), "groups": sets.groups(mod), "probes": mod.PROBES},
                          indent=1)

    @mcp.resource("eidothea://taxonomy/{name}")
    def taxonomy_resource(name: str) -> str:
        """The subfields of one taxonomy: id, group, label (regexes omitted)."""
        mod = taxonomy.load(name)
        return json.dumps([{"id": i, "group": g, "label": lab} for i, g, lab, _rx in mod.SUBFIELDS], indent=1)

    return mcp


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args and args[0] == "--list-tools":
        import asyncio
        tools = asyncio.run(build().list_tools())
        for t in tools:
            print(f"  {t.name:<22} {(t.description or '').splitlines()[0][:90]}")
        return 0
    build().run(show_banner=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
