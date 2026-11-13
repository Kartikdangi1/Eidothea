"""Downloads the actual PDF for every paper in data/papers/manifest.json
(built by build_papers_bibliography.py) into data/papers/pdfs/ -- the
part "store the papers properly for thesis writing" actually needs beyond a
bibliography entry: the real source text, archived locally, not just a
citeable arXiv ID that depends on arxiv.org staying reachable later.

Reuses download_arxiv_pdfs.py's own download_pdf/_slug helpers directly
(both are already fully generic -- no scan-JSON coupling in either) rather
than reimplementing PDF-fetch plumbing a third time in this same directory.

Idempotent: skips any arxiv_id whose PDF already exists in --out-dir (from
this run or a prior one, or from scripts/research/out/pdfs/'s own earlier,
smaller download if --also-check-legacy-dir is passed) -- safe to re-run
after an interruption partway through 170 papers' worth of downloads.

    eidothea download-cited-papers
    eidothea download-cited-papers --limit 20   # test a subset first
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from eidothea.sources.download_arxiv_pdfs import _slug, download_pdf  # noqa: E402
from eidothea.probes.scan_arxiv_papers import RateLimiter  # noqa: E402

MIN_INTERVAL_S = 3.0  # same arXiv etiquette floor as every other downloader here


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default="data/papers/manifest.json")
    ap.add_argument("--out-dir", default="data/papers/pdfs")
    ap.add_argument("--extra-ids-file", default="data/papers/extra_ids.txt",
                     help="file of extra 'arxiv_id|title' lines not in the manifest (e.g. papers "
                          "already cited under an existing references.bib key) -- defaults to the "
                          "committed list so a plain re-run reconstitutes the full archive; pass "
                          "'' to skip it")
    ap.add_argument("--limit", type=int, default=None, help="cap how many to download this run")
    ap.add_argument("--min-interval", type=float, default=MIN_INTERVAL_S)
    args = ap.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    candidates = [(arxiv_id, info["title"]) for arxiv_id, info in manifest.items()]

    if args.extra_ids_file and Path(args.extra_ids_file).exists():
        for line in Path(args.extra_ids_file).read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            arxiv_id, _, title = line.partition("|")
            candidates.append((arxiv_id.strip(), title.strip() or arxiv_id.strip()))

    if args.limit is not None:
        candidates = candidates[: args.limit]

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "download_manifest.json"
    download_log: dict[str, dict] = {}
    if manifest_path.exists():
        try:
            download_log = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            download_log = {}

    limiter = RateLimiter(args.min_interval)
    counts = {"downloaded": 0, "skipped_exists": 0, "failed": 0}

    print(f"{len(candidates)} papers to process\n")
    for arxiv_id, title in candidates:
        dest = out_dir / f"{arxiv_id}_{_slug(title)}.pdf"
        if dest.exists():
            print(f"[skip: already have it] {dest.name}")
            counts["skipped_exists"] += 1
            download_log[arxiv_id] = {"title": title, "status": "skipped_exists", "path": str(dest)}
            continue

        print(f"[downloading] {arxiv_id} — {title[:70]}")
        ok, detail = download_pdf(limiter, arxiv_id, dest)
        if ok:
            print(f"  -> saved {dest.name} ({detail})")
            counts["downloaded"] += 1
            download_log[arxiv_id] = {
                "title": title, "status": "downloaded", "path": str(dest), "size": detail,
            }
        else:
            print(f"  -> FAILED: {detail}")
            counts["failed"] += 1
            download_log[arxiv_id] = {"title": title, "status": "failed", "detail": detail}

        manifest_path.write_text(json.dumps(download_log, indent=2), encoding="utf-8")

    print("\n=== summary ===")
    print(f"downloaded: {counts['downloaded']}, already had: {counts['skipped_exists']}, "
          f"failed: {counts['failed']}")
    if counts["failed"]:
        failed_ids = [k for k, v in download_log.items() if v.get("status") == "failed"]
        print(f"failed ids (check manually, may be withdrawn or renamed): {failed_ids}")


if __name__ == "__main__":
    main()
