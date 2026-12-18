"""Download arXiv PDFs for your own reading: from a scan, a bibliography manifest, or a list of ids.

    eidothea download-pdfs --scan data/scans/robot_learning --probe libero_benchmark_manipulation_methods
    eidothea download-pdfs --scan data/scans/neuro --with-code-only --limit 10
    eidothea download-pdfs --manifest data/bibliography/manifest.json --no-limit
    eidothea download-pdfs --ids 2507.07969,2502.02538

PDFs go to ``--out`` (default ``$EIDOTHEA_DATA/pdfs``) as ``<id>_<title>.pdf``; files already there
are skipped, so reruns are cheap. Nothing is selected unless you ask (``--probe``, ``--with-code-only``,
``--all``, ``--manifest`` or ``--ids``), and ``--limit`` caps a run at 20 PDFs unless you pass
``--no-limit``. Downloads are sequential and paced like every other arXiv request in this package.

PDFs are copyrighted by their authors or publishers: keep them for your own reading, never commit or
redistribute them (``data/`` is git-ignored).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eidothea import arxiv, scans
from eidothea.paths import data_dir


def candidates(args: argparse.Namespace) -> dict[str, str]:
    """``{arxiv id: title}`` in the order chosen."""
    out: dict[str, str] = {}
    if args.scan:
        _meta, _counts, papers = scans.load(args.scan)
        for p in sorted(papers.values(), key=lambda p: p["created"], reverse=True):
            if args.probe and not set(args.probe) & set(p["probes"]):
                continue
            if args.with_code_only and not p.get("code"):
                continue
            if args.probe or args.with_code_only or args.all:
                out.setdefault(p["id"], p["title"])
    if args.manifest:
        for pid, info in json.loads(Path(args.manifest).read_text()).items():
            out.setdefault(arxiv.base_id(pid), info.get("title", pid))
    ids = [i for i in args.ids.split(",") if i.strip()]
    if args.ids_file:
        ids += [ln.split("|")[0] for ln in Path(args.ids_file).read_text().splitlines() if ln.strip()]
    for pid in ids:
        out.setdefault(arxiv.base_id(pid), arxiv.base_id(pid))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea download-pdfs", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scan", help="scan directory from scan-arxiv-topics or scan-arxiv-recent")
    ap.add_argument("--probe", action="append", default=[], help="only papers found by this probe (repeatable)")
    ap.add_argument("--with-code-only", action="store_true", help="only papers with a code link")
    ap.add_argument("--all", action="store_true", help="every paper in the scan (still capped by --limit)")
    ap.add_argument("--manifest", help="manifest.json from build-bibliography")
    ap.add_argument("--ids", default="", help="comma-separated arXiv ids")
    ap.add_argument("--ids-file", help="file with one arXiv id per line (text after '|' is ignored)")
    ap.add_argument("--out", default=None, help="directory for the PDFs (default: $EIDOTHEA_DATA/pdfs)")
    ap.add_argument("--limit", type=int, default=20, help="most PDFs to download this run")
    ap.add_argument("--no-limit", action="store_true")
    args = ap.parse_args(argv)
    todo = candidates(args)
    if not todo:
        ap.error("nothing selected: pass --scan with --probe/--with-code-only/--all, --manifest, --ids or --ids-file")
    items = list(todo.items())
    if not args.no_limit and len(items) > args.limit:
        print(f"{len(items)} selected, downloading the first {args.limit} (--no-limit for all)")
        items = items[:args.limit]
    out = Path(args.out) if args.out else data_dir() / "pdfs"
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "download_log.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {}
    tally = {"downloaded": 0, "already had": 0, "failed": 0}
    for pid, title in items:
        dest = out / f"{pid.replace('/', '_')}_{arxiv.slug(title)}.pdf"
        if dest.exists() or any(out.glob(f"{pid.replace('/', '_')}_*.pdf")):
            tally["already had"] += 1
            continue
        print(f"[downloading] {pid} {title[:70]}")
        ok, detail = arxiv.download_pdf(pid, dest)
        tally["downloaded" if ok else "failed"] += 1
        log[pid] = {"title": title, "status": "downloaded" if ok else "failed", "detail": detail}
        print(f"  -> {'saved ' + dest.name if ok else 'FAILED'} ({detail})")
        log_path.write_text(json.dumps(log, indent=1))
    print(", ".join(f"{k}: {v}" for k, v in tally.items()))
    return 1 if tally["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
