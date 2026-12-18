"""Get the full text of every paper in a scan, catalog or id list: local files first, then the network.

    eidothea fetch-fulltext --scan data/scans/neuro
    eidothea fetch-fulltext --catalog data/sweeps/robotics/catalog.tsv.gz --limit 2000 --workers 12
    eidothea fetch-fulltext --ids 2503.00713 10.1101/2024.05.20.595049
    eidothea fetch-fulltext --list-sources

For each paper the sources of ``eidothea.fulltext.sources`` are tried in order until one returns a
usable full text (enough body text in more than one section). Every paper gets ``<out>/<id>.json``
(the parsed document) and ``<out>/<id>.md`` (readable), and one line in ``<out>/index.jsonl``:
status ``full``, ``partial`` (only a fragment was found) or ``missing``, and which source produced it.
Papers already fetched are skipped, so a stopped run resumes and a rerun only fetches new papers.

Speed: papers are fetched in parallel (``--workers``) while ``eidothea.http`` paces each host on its
own. arXiv content comes from ``export.arxiv.org`` at arXiv's harvesting rate (about two requests a
second): about 2,000 papers in an hour from the network, or minutes from local bulk downloads
(``--local``) and S2ORC (``--s2orc``).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from eidothea import config, scans
from eidothea.fulltext.document import Document, path_for
from eidothea.fulltext.sources import Paper, S2orcSource, Source, default_chain
from eidothea.paths import data_dir


def read_papers(args: argparse.Namespace) -> list[Paper]:
    papers: dict[str, Paper] = {}
    if args.scan:
        _meta, _counts, found = scans.load(args.scan)
        for p in sorted(found.values(), key=lambda p: p.get("created", ""), reverse=True):
            papers.setdefault(p["id"], Paper(p["id"], p.get("doi", ""), p.get("title", "")))
    if args.catalog:
        opener = gzip.open if args.catalog.endswith(".gz") else open
        with opener(args.catalog, "rt") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                pid = r.get("id") or r.get("arxiv_id") or ""
                if pid:
                    papers.setdefault(pid, Paper(pid, r.get("doi", ""), r.get("title", "")))
    if args.store is not None:
        from eidothea.store import Store

        store = Store(args.store or None)
        for p in store.papers(tag=args.tag or "", order="cited", limit=args.limit or 0):
            if not p["id"].startswith("pid:"):
                papers.setdefault(p["id"], Paper(p["id"], p.get("doi") or "", p.get("title") or ""))
    ids = list(args.ids or [])
    if args.ids_file:
        ids += [ln.split("|")[0].strip() for ln in Path(args.ids_file).read_text().splitlines() if ln.strip()]
    for pid in ids:
        papers.setdefault(pid, Paper(pid))
    out = list(papers.values())
    return out[:args.limit] if args.limit else out


def fetch_one(paper: Paper, chain: list[Source]) -> tuple[Document | None, list[str]]:
    tried, best = [], None
    for src in chain:
        if not src.applies(paper):
            continue
        tried.append(src.name)
        try:
            doc = src.fetch(paper)
        except Exception as exc:  # noqa: BLE001 - a broken source must not stop the run
            tried[-1] += f" ({exc.__class__.__name__})"
            continue
        if doc is None:
            continue
        doc.source = doc.source or src.name
        if doc.usable():
            return doc, tried
        if best is None or doc.body_chars > best.body_chars:
            best = doc
    return best, tried


def list_sources(chain: list[Source]) -> None:
    for s in chain:
        ok, why = s.available()
        print(f"  {'on ' if ok else 'off'}  {s.name:<13} needs: {s.needs}{'' if ok else '  [' + why + ']'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea fetch-fulltext", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scan", help="scan directory (scan-arxiv-topics, scan-arxiv-recent)")
    ap.add_argument("--catalog", help="catalog.tsv[.gz] from analyze-sweep, scan-to-sweep or build-catalog")
    ap.add_argument("--ids", nargs="*", help="arXiv ids or DOIs")
    ap.add_argument("--store", nargs="?", const="", default=None,
                    help="papers from the paper store (optionally its path), most cited first")
    ap.add_argument("--tag", default="", help="with --store: only papers of this set or set/probe")
    ap.add_argument("--ids-file", help="file with one arXiv id or DOI per line")
    ap.add_argument("--out", default=None, help="output directory (default: $EIDOTHEA_DATA/fulltext)")
    ap.add_argument("--local", action="append", default=[], metavar="DIR",
                    help="directory of bulk-downloaded full texts, searched first (repeatable)")
    ap.add_argument("--s2orc", default=config.get("EIDOTHEA_S2ORC_DIR") or None, help="directory of S2ORC shards")
    ap.add_argument("--sources", nargs="*", help="only these sources, in this order (see --list-sources)")
    ap.add_argument("--workers", type=int, default=8, help="papers fetched in parallel")
    ap.add_argument("--limit", type=int, default=0, help="only the first N papers")
    ap.add_argument("--force", action="store_true", help="fetch again even if a full text exists")
    ap.add_argument("--list-sources", action="store_true", help="show the sources and what each needs")
    args = ap.parse_args(argv)

    local = [*args.local, *filter(None, config.get("EIDOTHEA_LOCAL_FULLTEXT").split(os.pathsep))]
    chain = default_chain(local, args.s2orc)
    if args.sources:
        by_name = {s.name: s for s in chain}
        unknown = [n for n in args.sources if n not in by_name]
        if unknown:
            ap.error(f"unknown sources: {', '.join(unknown)}")
        chain = [by_name[n] for n in args.sources]
    if args.list_sources:
        list_sources(chain)
        return 0
    active = [s for s in chain if s.available()[0]]
    papers = read_papers(args)
    if not papers:
        ap.error("no papers: pass --scan, --catalog, --store, --ids or --ids-file")
    out = Path(args.out) if args.out else data_dir() / "fulltext"
    out.mkdir(parents=True, exist_ok=True)
    todo = [p for p in papers if args.force or not path_for(out, p.id, ".json").exists()]
    print(f"{len(papers)} papers, {len(papers) - len(todo)} already fetched; sources: "
          f"{', '.join(s.name for s in active)}")
    for s in active:
        if isinstance(s, S2orcSource):
            s.prepare(todo)

    lock = threading.Lock()
    tally: dict[str, int] = {}
    missing: list[str] = []
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool, (out / "index.jsonl").open("a") as index:
        futures = {pool.submit(fetch_one, p, active): p for p in todo}
        for n, fut in enumerate(as_completed(futures), 1):
            paper = futures[fut]
            doc, tried = fut.result()
            status = "missing" if doc is None else "full" if doc.usable() else "partial"
            row = {"id": paper.id, "status": status, "tried": tried}
            if doc is not None:
                doc.save(out)
                row.update(source=doc.source, format=doc.format, chars=doc.body_chars, sections=len(doc.sections))
            with lock:
                index.write(json.dumps(row) + "\n")
                index.flush()
                key = f"{status}:{row.get('source', '-')}"
                tally[key] = tally.get(key, 0) + 1
                if status == "missing":
                    missing.append(paper.id)
            if n % 25 == 0 or n == len(todo):
                rate = n / max(time.monotonic() - t0, 1e-9) * 60
                print(f"  {n}/{len(todo)} papers, {rate:.0f} per minute", flush=True)
    if missing:
        (out / "missing.txt").write_text("\n".join(missing) + "\n")
    for key, count in sorted(tally.items(), key=lambda kv: -kv[1]):
        print(f"  {count:5d}  {key}")
    print(f"full texts in {out}" + (f"; {len(missing)} missing, listed in missing.txt" if missing else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
