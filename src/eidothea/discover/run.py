"""Discover papers for a probe set from many sources at once, into the paper store, with run health.

    eidothea discover --set robot_learning                         # arxiv, openalex, s2, europepmc
    eidothea discover --set neuro --sources openalex europepmc --from 2023-01 --per-query 500
    eidothea discover --query '(abs:"world model") AND abs:robot*' --name world_models
    eidothea discover --set humanoid --sources scholar --per-query 40      # needs SERPAPI_KEY

Every source runs in its own thread, so wall time is the slowest source rather than the sum, while
``eidothea.http`` keeps each host at its own pace. Every paper found is tagged with every probe of
every built-in set whose query it matches (title + abstract), whichever source found it, and merged
into the store (``eidothea.store``) with the source that found it.

Run health, as in a production scraper: per source ``fetched`` (returned), ``kept`` (after the local
probe filter; keyword-only sources such as Crossref and Scholar are filtered, boolean ones are kept),
``added`` (new to the store), ``errors``, ``blocked`` and ``status``: OK, WARN (nothing found, missing
key, a bot check) or FAIL (every query errored). ``--progress FILE`` is rewritten as the run goes
(phase, per-source counts, done), and the final health goes to ``$EIDOTHEA_DATA/runs/<run>.json``.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from eidothea import dates, querylang
from eidothea.discover.sources import Blocked, Source, make
from eidothea.paths import data_dir
from eidothea.probes import sets
from eidothea.store import Store


class Tagger:
    """Every ``set/probe`` whose query matches a record's title + abstract."""

    def __init__(self, set_names: list[str] | None = None) -> None:
        self.matcher = querylang.Matcher({f"{s}/{name}": q for s in (set_names or sets.BUILTIN)
                                          for name, q in sets.load(s).PROBES.items()})

    def tags(self, rec: dict) -> list[str]:
        return self.matcher.match(f"{rec.get('title') or ''} {rec.get('abstract') or ''}", rec.get("categories") or "")


def store_record(store: Store, tagger: Tagger, rec: dict, source: str, run: str,
                 origin: str = "", require_match: bool = False) -> tuple[bool, bool]:
    """Tag and store one record. Returns ``(kept, added)``. A record may carry ``_signals``: a list of
    ``(kind, value, url)`` attention signals stored with it."""
    signals = rec.pop("_signals", None) or []
    tags = tagger.tags(rec)
    if origin and origin not in tags and not require_match:
        tags.append(origin)
    if require_match and not tags:
        return False, False
    if not rec.get("title"):
        return False, False
    pid, created = store.upsert(rec, source, tags[0] if tags else "", run)
    for t in tags[1:]:
        store.tag(pid, source, t, run)
    for kind, value, url in signals:
        store.signal(pid, kind, value, url)
    return True, created


class Progress:
    def __init__(self, path: str | None, run: str) -> None:
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        self.state = {"run": run, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "phase": "running",
                      "done": False, "sources": {}}

    def update(self, source: str, **kw) -> None:
        with self.lock:
            self.state["sources"].setdefault(source, {}).update(kw)
            self._write()

    def finish(self, **kw) -> None:
        with self.lock:
            self.state.update(kw, done=True, phase="done", finished=time.strftime("%Y-%m-%dT%H:%M:%S"))
            self._write()

    def _write(self) -> None:
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, indent=1))
            tmp.replace(self.path)


def status_of(h: dict) -> str:
    if h.get("disabled"):
        return "WARN"
    if h["queries"] and h["errors"] >= h["queries"]:
        return "WARN" if h.get("blocked") else "FAIL"
    if h.get("blocked") or h["fetched"] == 0 or h["errors"]:
        return "WARN"
    return "OK"


def overall(health: dict) -> str:
    states = [h["status"] for h in health.values()]
    return "FAIL" if "FAIL" in states else "WARN" if "WARN" in states else "OK"


def run_source(src: Source, probes: dict[str, str], *, set_name: str, start: str, end: str, limit: int,
               store: Store, tagger: Tagger, run: str, progress: Progress) -> dict:
    h = {"queries": 0, "fetched": 0, "kept": 0, "added": 0, "errors": 0, "blocked": False, "messages": []}
    ok, why = src.available()
    if not ok:
        h.update(disabled=why, status="WARN")
        progress.update(src.name, **h)
        return h
    lock = threading.Lock()
    blocked = threading.Event()

    def one(name: str, q: str) -> None:
        if blocked.is_set():           # never retry a bot wall within one run
            return
        with lock:
            h["queries"] += 1
        try:
            recs = src.search(q, start=start, end=end, limit=limit)
        except Blocked as exc:
            blocked.set()
            with lock:
                h["errors"] += 1
                h["blocked"] = True
                h["messages"].append(f"{name}: {exc}")
            return
        except Exception as exc:
            with lock:
                h["errors"] += 1
                h["messages"].append(f"{name}: {exc.__class__.__name__}: {str(exc)[:120]}")
            return
        kept = added = 0
        for rec in recs:
            k, a = store_record(store, tagger, rec, src.name, run, origin=f"{set_name}/{name}",
                                require_match=not src.boolean)
            kept, added = kept + k, added + a
        with lock:
            h["fetched"] += len(recs)
            h["kept"] += kept
            h["added"] += added
            progress.update(src.name, **{k: v for k, v in h.items() if k != "messages"}, total=len(probes))

    # Probes of one source run in parallel; eidothea.http still paces the source's host, so this only
    # overlaps response time and local processing, never exceeds the host's rate. Blocked hosts stop at once.
    workers = 1 if src.name in ("dblp", "scholar") else max(1, getattr(src, "workers", 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(lambda kv: one(*kv), probes.items()))
    if getattr(src, "cost", 0):
        h["cost_usd"] = round(src.cost, 4)
    h["messages"] = h["messages"][:10]
    h["status"] = status_of(h)
    progress.update(src.name, **h)
    return h


def format_health(health: dict, state: str) -> str:
    lines = [f"run status: {state}", f"  {'source':<10} {'status':<6} {'fetched':>8} {'kept':>7} {'added':>7} {'errors':>6}"]
    for name, h in health.items():
        note = h.get("disabled") or ("bot check: skipped" if h.get("blocked") else "")
        cost = f"  ${h['cost_usd']}" if h.get("cost_usd") else ""
        lines.append(f"  {name:<10} {h['status']:<6} {h['fetched']:>8} {h['kept']:>7} {h['added']:>7} "
                     f"{h['errors']:>6}  {note}{cost}")
    return "\n".join(lines)


def last_run(set_name: str) -> dict | None:
    """The latest discover run of ``set_name`` that did not fail (from ``$EIDOTHEA_DATA/runs``)."""
    runs = data_dir() / "runs"
    best = None
    for path in runs.glob("*.json") if runs.exists() else []:
        if path.name.startswith(("build-", "recall")):
            continue
        try:
            r = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if r.get("set") == set_name and r.get("run_status") in ("OK", "WARN") and r.get("to"):
            if best is None or (r["to"], r["run"]) > (best["to"], best["run"]):
                best = r
    return best


def discover(store: Store, *, set_name: str | None = None, query: str | None = None, name: str = "query",
             only: list[str] | None = None, sources: list[str] | None = None, start: str | None = None,
             end: str | None = None, per_query: int = 200, progress: str | None = None,
             run: str | None = None, incremental: bool = False) -> dict:
    """Run a probe set (or one query) on the sources in parallel into ``store``; returns the run's health.

    ``start``/``end`` are months (``YYYY-MM``; default: the last 24 months). ``sources`` defaults to
    every source marked default (``eidothea.discover.sources.ALL``). ``incremental``: start from the
    month before the last successful run of the same set ended (if that is later than ``start``), so a
    daily run asks only for recent papers (fewer records; the number of requests stays the same).
    """
    if not set_name and not query:
        raise ValueError("pass set_name or query")
    end = end or dates.this_month()
    start = start or dates.shift(end, -23)
    if incremental:
        last = last_run(set_name or name)
        if last and dates.shift(last["to"], -1) > start:
            start = min(dates.shift(last["to"], -1), end)
            print(f"incremental: from {start} (last run {last['run']} ended {last['to']})", file=sys.stderr)
    if query:
        set_name, probes = name, {name: query}
    else:
        probes = sets.select(sets.load(set_name), only)
    run = run or time.strftime("%Y%m%d-%H%M%S")
    tagger = Tagger()
    prog = Progress(progress, run)
    srcs = make(sources)
    print(f"run {run}: {len(probes)} probes x {len(srcs)} sources ({', '.join(s.name for s in srcs)}), "
          f"{start} to {end}", file=sys.stderr, flush=True)
    with ThreadPoolExecutor(max_workers=len(srcs)) as pool:
        futures = {s.name: pool.submit(run_source, s, probes, set_name=set_name, start=start, end=end,
                                       limit=per_query, store=store, tagger=tagger, run=run, progress=prog)
                   for s in srcs}
        health = {n: f.result() for n, f in futures.items()}
    state = overall(health)
    prog.finish(health=health, run_status=state, store=store.stats())
    result = {"run": run, "set": set_name, "from": start, "to": end, "run_status": state, "health": health}
    runs = data_dir() / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{run}.json").write_text(json.dumps(result, indent=1))
    return {**result, "store": store.stats(), "store_path": str(store.path)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea discover", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", help=f"probe set: {', '.join(sets.BUILTIN)}")
    ap.add_argument("--only", nargs="*", help="only these probes, or group prefixes")
    ap.add_argument("--query", help="one arXiv-syntax query instead of a set")
    ap.add_argument("--name", default="query", help="tag for --query (default: query)")
    ap.add_argument("--sources", nargs="*", help="arxiv openalex s2 europepmc crossref dblp scholar "
                                                 "(default: arxiv openalex s2 europepmc)")
    ap.add_argument("--from", dest="start", default=None, help="first month, YYYY-MM (default: 24 months ago)")
    ap.add_argument("--to", dest="end", default=None, help="last month, YYYY-MM (default: this month)")
    ap.add_argument("--per-query", type=int, default=200, help="most records per probe and source")
    ap.add_argument("--store", default=None, help="paper store (default: $EIDOTHEA_DATA/papers.db)")
    ap.add_argument("--progress", default=None, help="progress file, rewritten during the run")
    ap.add_argument("--run", default=None, help="run id (default: a timestamp)")
    ap.add_argument("--incremental", action="store_true", help="only months since the last run of this set")
    args = ap.parse_args(argv)
    if not args.set and not args.query:
        ap.error("pass --set or --query")
    result = discover(Store(args.store), set_name=args.set, query=args.query, name=args.name, only=args.only,
                      sources=args.sources, start=args.start, end=args.end, per_query=args.per_query,
                      progress=args.progress, run=args.run, incremental=args.incremental)
    print(format_health(result["health"], result["run_status"]))
    print(f"store {result['store_path']}: {result['store']['papers']} papers")
    return 0 if result["run_status"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
