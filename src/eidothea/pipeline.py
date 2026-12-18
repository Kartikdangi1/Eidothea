"""One command for a whole field, and one to check the setup.

    eidothea build medical_robotics                       # discover, snowball, venues, feeds, catalog
    eidothea build robot_learning --from 2024-01 --fulltext 100 --summarize
    eidothea build neuro --skip snowball feeds            # leave stages out
    eidothea doctor                                       # settings, sources, model tier, store

``build`` runs the stages in order on one paper store and prints a table of what each added and
how long it took:

1. ``discover``  the probe set on every default source in parallel
2. ``snowball``  references and citations of the set's 50 most cited papers (after 1)
3. ``venues``    whole proceedings: the set's ``VENUES`` (or ``--venues``)
4. ``feeds``     today's papers from arXiv, Hugging Face, bio/medRxiv and journal early access

(1, 3 and 4 run at the same time; 2 starts when 1 is done, then 5 to 9 in order.)
5. ``recommend`` Semantic Scholar's recommendations for the set's best papers
6. ``enrich``    missing abstracts filled in (Semantic Scholar; IEEE and Springer with their keys)
7. ``catalog``   the set's papers exported and ranked (``catalog.tsv``, ``tables.md``)
8. ``fulltext``  full texts of the N most cited papers (``--fulltext N``; off by default)
9. ``summarize`` evidence cards, plus model summaries when a model server is set (``--summarize``)

A stage that fails is reported and the next one still runs. The report is saved as
``$EIDOTHEA_DATA/runs/build-<set>-<time>.json``.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from eidothea import __version__, config
from eidothea.paths import data_dir
from eidothea.probes import sets
from eidothea.store import Store

STAGES = ("discover", "snowball", "venues", "feeds", "recommend", "enrich", "catalog", "fulltext", "summarize")


def _added_by(out) -> int | str:
    """Papers a stage added to the store, from its own result."""
    if not isinstance(out, dict) or "error" in out:
        return ""
    if "added" in out:
        return out["added"]
    if "sources" in out:                                     # discover
        return sum(h.get("added") or 0 for h in out["sources"].values())
    parts = [v.get("added") for v in out.values() if isinstance(v, dict)]
    return sum(p or 0 for p in parts) if parts and any(p is not None for p in parts) else ""


def build(store: Store, set_name: str, *, start: str | None = None, end: str | None = None,
          sources: list[str] | None = None, per_query: int = 200, venues: list[str] | None = None,
          seeds: int = 50, fulltext: int = 0, summarize: bool = False, skip: tuple[str, ...] = (),
          top: int = 8, incremental: bool = False) -> dict:
    """Run every stage for ``set_name`` on ``store``; returns per-stage results and timings."""
    mod = sets.load(set_name)
    venues = list(venues if venues is not None else sets.venues(mod))
    skipped = set(skip) | ({"fulltext"} if not fulltext else set()) | ({"summarize"} if not summarize else set())
    report: dict = {"set": set_name, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "stages": {}}

    def stage(name: str, fn) -> None:
        if name in skipped:
            report["stages"][name] = {"status": "skipped"}
            return
        print(f"== {name}: started", file=sys.stderr, flush=True)
        t0 = time.time()
        try:
            out, status = fn(), "OK"
        except Exception as e:
            out, status = {"error": f"{type(e).__name__}: {e}"}, "FAIL"
            traceback.print_exc(file=sys.stderr)
        report["stages"][name] = {"status": status, "added": _added_by(out), "seconds": round(time.time() - t0, 1),
                                  "result": out}
        print(f"== {name}: {status} in {time.time() - t0:.0f}s", file=sys.stderr, flush=True)

    from eidothea import api

    if not venues:
        skipped.add("venues")
    # discover, venues and feeds are independent, so they run at once (each host keeps its own pace);
    # snowball seeds from what discover found, so it waits for it
    first = {
        "discover": lambda: _brief_discover(api.discover(store, set_name, sources=sources, start=start, end=end,
                                                         per_query=per_query, incremental=incremental)),
        "venues": lambda: api.scan_venues(store, venues),
        "feeds": lambda: {n: {k: h[k] for k in ("fetched", "kept", "added", "error")}
                          for n, h in api.scan_feeds(store).items()},
    }
    with ThreadPoolExecutor(len(first)) as pool:
        list(pool.map(lambda kv: stage(*kv), first.items()))
    report["stages"] = {k: report["stages"][k] for k in first}
    stage("snowball", lambda: api.snowball(store, set_name, seeds=seeds))
    stage("recommend", lambda: api.recommend(store, set_name, seeds=min(seeds, 50)))
    stage("enrich", lambda: api.enrich(store, set_name, steps=("abstracts",), limit=500)["abstracts"])
    out_dir = data_dir() / "scans" / f"{set_name}_store"

    def catalog() -> dict:
        from eidothea.report import build_catalog
        exported = api.export(store, set_name, out_dir)
        build_catalog.main([str(out_dir), "--top", str(top)])
        return {"exported": exported, "catalog": str(out_dir / "catalog.tsv"), "tables": str(out_dir / "tables.md")}

    stage("catalog", catalog)
    stage("fulltext", lambda: {"exit": api.fetch_fulltext(store, tag=set_name, limit=fulltext)})
    stage("summarize", lambda: {"exit": api.summarize(mode="auto")})
    report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    report["store"] = {"path": str(store.path), **store.stats()}
    report["tagged"] = len(store.papers(tag=set_name))
    report["status"] = "FAIL" if any(s["status"] == "FAIL" for s in report["stages"].values()) else "OK"
    runs = data_dir() / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    path = runs / f"build-{set_name}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    report["report"] = str(path)
    return report


def _brief_discover(r: dict) -> dict:
    return {"run_status": r["run_status"], "from": r["from"], "to": r["to"],
            "sources": {n: {k: h.get(k) for k in ("status", "fetched", "kept", "added", "errors")}
                        for n, h in r["health"].items()}}


def format_build(report: dict) -> str:
    lines = [f"build {report['set']}: {report['status']}",
             f"  {'stage':<10} {'status':<8} {'added':>7} {'seconds':>8}"]
    for name, s in report["stages"].items():
        err = s.get("result", {}).get("error", "") if isinstance(s.get("result"), dict) else ""
        lines.append(f"  {name:<10} {s['status']:<8} {s.get('added', ''):>7} {s.get('seconds', ''):>8}  {err[:70]}")
    st = report["store"]
    lines.append(f"store {st['path']}: {st['papers']} papers, {report['tagged']} tagged {report['set']}")
    cat = report["stages"].get("catalog", {}).get("result") or {}
    if isinstance(cat, dict) and cat.get("tables"):
        lines.append(f"reading list: {cat['tables']}")
    lines.append(f"report: {report['report']}")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------- doctor
def doctor() -> dict:
    """Settings (set or not, never secret values), sources and what they need, model tier, store."""
    from eidothea.discover import sources as dsrc
    from eidothea.fulltext.sources import default_chain
    from eidothea.summarize import llm

    path = data_dir() / "papers.db"
    store = {"path": str(path), **Store(path).stats()} if path.exists() else {"path": str(path), "papers": 0}
    try:
        import fastmcp  # noqa: F401
        mcp = True
    except ImportError:
        mcp = False
    return {
        "version": __version__,
        "data_dir": str(data_dir()),
        "settings": config.status(),
        "discovery_sources": {n: {"default": cls.default, "available": cls().available()[0],
                                  "note": cls().available()[1] or cls.needs} for n, cls in dsrc.ALL.items()},
        "fulltext_sources": {s.name: s.available()[0] for s in default_chain([], None)},
        "model_summaries": llm.available()[0],
        "mcp_server": mcp,
        "store": store,
        "probe_sets": list(sets.BUILTIN),
    }


def format_doctor(d: dict) -> str:
    on = lambda b: "yes" if b else "no "  # noqa: E731
    lines = [f"eidothea {d['version']}   data: {d['data_dir']}", "", "settings"]
    for s in d["settings"]:
        value = f" = {s['value']}" if s["set"] and s["value"] else ""
        lines.append(f"  {on(s['set'])}  {s['name']:<24}{value:<20} {s['about']}")
    lines += ["", "discovery sources (default ones run without --sources)"]
    for n, s in d["discovery_sources"].items():
        lines.append(f"  {on(s['available'])}  {n:<11} {'default' if s['default'] else 'opt-in ':<8} {s['note']}")
    lines += ["", "full-text sources: " + ", ".join(n for n, ok in d["fulltext_sources"].items() if ok),
              f"model summaries: {on(d['model_summaries']).strip()}  (EIDOTHEA_LLM_URL)",
              f"MCP server: {on(d['mcp_server']).strip()}" + ("" if d["mcp_server"] else '  (pip install "eidothea[mcp]")'),
              f"store: {d['store']['path']} ({d['store']['papers']} papers)",
              f"probe sets: {', '.join(d['probe_sets'])}"]
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------- CLI
def main_build(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea build", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("set", help=f"probe set: {', '.join(sets.BUILTIN)}")
    ap.add_argument("--from", dest="start", help="first month, YYYY-MM (default: 24 months ago)")
    ap.add_argument("--to", dest="end", help="last month, YYYY-MM")
    ap.add_argument("--sources", nargs="*", help="discover sources (default: the default ones)")
    ap.add_argument("--per-query", type=int, default=200)
    ap.add_argument("--venues", nargs="*", help="venues to scan (default: the set's VENUES)")
    ap.add_argument("--seeds", type=int, default=50, help="snowball seeds")
    ap.add_argument("--fulltext", type=int, default=0, metavar="N", help="fetch full texts of the N most cited")
    ap.add_argument("--summarize", action="store_true", help="evidence cards and model summaries")
    ap.add_argument("--skip", nargs="*", default=[], choices=STAGES, help="stages to leave out")
    ap.add_argument("--incremental", action="store_true",
                    help="discover only the months since this set's last run (fewer records; same number of requests)")
    ap.add_argument("--store", help="paper store (default: $EIDOTHEA_DATA/papers.db)")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = ap.parse_args(argv)
    report = build(Store(args.store), args.set, start=args.start, end=args.end, sources=args.sources,
                   per_query=args.per_query, venues=args.venues, seeds=args.seeds, fulltext=args.fulltext,
                   summarize=args.summarize, skip=tuple(args.skip), incremental=args.incremental)
    print(json.dumps(report, indent=1, default=str) if args.json else format_build(report))
    return 0 if report["status"] == "OK" else 1


def main_doctor(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea doctor", description="what is configured and what each setting unlocks")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    d = doctor()
    print(json.dumps(d, indent=1) if args.json else format_doctor(d))
    return 0
