"""Download PDFs for papers found by scan_arxiv_papers.py — skipping anything
already on disk, so reruns are cheap and idempotent.

"If needed" is the operative phrase: a full scan can turn up dozens of
papers across all six buckets, and arXiv PDFs run from a few hundred KB to
tens of MB each — downloading every paper found by default could pull down
a real chunk of this session's disk budget and usually isn't the point. So
this script:

  1. Skips any arxiv id already cited in papers/README.md, if this repo
     grows one (a curated reading list, same convention as the thesis
     project this scanner/downloader pair was adapted from) — no point
     re-downloading something already saved under a descriptive name.
  2. Skips any id whose PDF is already present in --out-dir from a prior run.
  3. Requires you to say what you want (--bucket / --with-code-only / --ids),
     or explicitly opt into everything with --all. A --limit safety cap
     applies even to --all unless you pass --no-limit.

Reuses scan_arxiv_papers.py's RateLimiter/retry constants so PDF fetches
obey the same arXiv etiquette (<=1 request / 3s) as the metadata scan —
PDFs are a much heavier transfer than the Atom API responses, so the
etiquette matters more here, not less. Fetches are sequential (not
thread-pooled like the scanner's buckets): concurrent large-file transfers
against arXiv look a lot more like abuse than concurrent tiny XML requests
do, and there's no throughput win anyway since every request already waits
on the same shared limiter.

Usage:
  python download_arxiv_pdfs.py --with-code-only
  python download_arxiv_pdfs.py --bucket flow_matching_diffusion_policies_manipulation \\
                                 --bucket action_chunking_qchunking_long_horizon_rl
  python download_arxiv_pdfs.py --ids 2507.07969,2502.02538
  python download_arxiv_pdfs.py --all --limit 20
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time

from eidothea.probes.scan_arxiv_papers import (  # noqa: E402
    FETCH_RETRIES,
    RETRY_BACKOFF_S,
    TRANSIENT_ERRORS,
    RateLimiter,
    _curl_get,
)

REQUEST_TIMEOUT_S = 60  # PDFs are bigger than API responses; give them more time.
PDF_MIN_INTERVAL_S = 3.0  # same arXiv etiquette floor as the metadata scan.


def _base_id(arxiv_id: str) -> str:
    """Strip a trailing vN version suffix: '2507.07969v2' -> '2507.07969'."""
    return re.sub(r"v\d+$", "", arxiv_id)


def _slug(title: str, max_len: int = 80) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", title).strip("_").lower()
    return s[:max_len].rstrip("_") or "untitled"


def load_curated_ids(readme_path: pathlib.Path) -> set[str]:
    """Parse arXiv ids already cited (as 'arXiv:2507.07969') in papers/README.md
    — those papers are already downloaded under a descriptive name, don't
    re-fetch them under an id-based name too. Returns an empty set if this
    repo has no such curated list yet (not a requirement)."""
    if not readme_path.exists():
        return set()
    text = readme_path.read_text(encoding="utf-8")
    return set(re.findall(r"arXiv:(\d{4}\.\d{4,5})", text))


def build_candidates(
    scan: dict[str, list[dict]],
    buckets: list[str] | None,
    with_code_only: bool,
    use_all: bool,
    extra_ids: list[str],
) -> dict[str, dict]:
    """Return {base_id: {"arxiv_id", "title", "bucket", "code_links"}},
    deduped by base id (keeps the first bucket a paper appears under).

    Bucket-derived candidates only come from an explicit --bucket list, or
    from every bucket when --all/--with-code-only asks for the full pool.
    Omitting --bucket must NOT silently fall back to "every bucket" — that
    would make a bare --ids call quietly download the newest papers across
    the whole scan instead of just the ids asked for."""
    candidates: dict[str, dict] = {}
    if buckets:
        selected_buckets = buckets
    elif use_all or with_code_only:
        selected_buckets = list(scan.keys())
    else:
        selected_buckets = []
    for name in selected_buckets:
        for p in scan.get(name, []):
            if with_code_only and not p.get("code_links"):
                continue
            base = _base_id(p["arxiv_id"])
            candidates.setdefault(
                base,
                {
                    "arxiv_id": p["arxiv_id"],
                    "title": p["title"],
                    "bucket": name,
                    "code_links": p.get("code_links", []),
                },
            )

    all_papers_by_base = {_base_id(p["arxiv_id"]): p for papers in scan.values() for p in papers}
    for raw_id in extra_ids:
        base = _base_id(raw_id.strip())
        if not base:
            continue
        if base in all_papers_by_base:
            p = all_papers_by_base[base]
            candidates.setdefault(
                base,
                {
                    "arxiv_id": p["arxiv_id"],
                    "title": p["title"],
                    "bucket": "(explicit --ids)",
                    "code_links": p.get("code_links", []),
                },
            )
        else:
            candidates.setdefault(
                base,
                {"arxiv_id": base, "title": base, "bucket": "(explicit --ids)", "code_links": []},
            )
    return candidates


def download_pdf(limiter: RateLimiter, arxiv_id: str, dest: pathlib.Path) -> tuple[bool, str]:
    url = f"https://arxiv.org/pdf/{arxiv_id}"
    for attempt in range(1, FETCH_RETRIES + 1):
        limiter.wait()
        try:
            data = _curl_get(url, REQUEST_TIMEOUT_S)
            if not data.startswith(b"%PDF"):
                return False, "response was not a PDF (arXiv likely returned an error page)"
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(data)
            tmp.rename(dest)
            return True, f"{len(data) / 1024:.0f} KB"
        except TRANSIENT_ERRORS as exc:
            if attempt == FETCH_RETRIES:
                return False, f"{exc!r} (after {FETCH_RETRIES} attempts)"
            wait = RETRY_BACKOFF_S * attempt
            print(f"  (fetch failed: {exc!r}, retry {attempt}/{FETCH_RETRIES} in {wait:.0f}s)")
            time.sleep(wait)
    return False, "unreachable"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="scripts/research/out/arxiv_papers.json",
                     help="Scan output to read.")
    ap.add_argument("--out-dir", default="scripts/research/out/pdfs")
    ap.add_argument("--bucket", action="append", default=[],
                     help="Restrict to this bucket (repeatable).")
    ap.add_argument("--with-code-only", action="store_true",
                     help="Only papers with a detected code link.")
    ap.add_argument("--ids", default="", help="Comma-separated extra arXiv ids to include.")
    ap.add_argument("--all", action="store_true",
                     help="Use the full candidate pool (still capped by --limit).")
    ap.add_argument("--limit", type=int, default=20,
                     help="Max PDFs to download this run (safety cap).")
    ap.add_argument("--no-limit", action="store_true", help="Remove the --limit safety cap.")
    ap.add_argument("--min-interval", type=float, default=PDF_MIN_INTERVAL_S)
    ap.add_argument(
        "--include-curated",
        action="store_true",
        help="Also (re-)download papers already cited in papers/README.md. Off by default.",
    )
    ap.add_argument(
        "--curated-readme",
        default="papers/README.md",
        help="Where to read already-curated arXiv ids from, if this repo has one.",
    )
    ap.add_argument("--force", action="store_true",
                     help="Re-download even if the PDF file already exists.")
    args = ap.parse_args()

    if not (args.bucket or args.with_code_only or args.ids or args.all):
        print(
            "Nothing to do: pass --bucket NAME (repeatable), --with-code-only, "
            "--ids ID1,ID2, or --all to select papers to download.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    if args.min_interval < PDF_MIN_INTERVAL_S:
        print(
            f"WARNING: --min-interval {args.min_interval} is below arXiv's documented "
            f"etiquette of {PDF_MIN_INTERVAL_S}s/request. Proceeding, but this risks a "
            "temporary block from arXiv."
        )

    json_path = pathlib.Path(args.json)
    if not json_path.exists():
        print(f"ERROR: {json_path} not found — run scan_arxiv_papers.py first.", file=sys.stderr)
        raise SystemExit(1)
    scan = json.loads(json_path.read_text(encoding="utf-8"))

    extra_ids = [i for i in args.ids.split(",") if i.strip()]
    candidates = build_candidates(
        scan, args.bucket or None, args.with_code_only, args.all, extra_ids
    )

    curated_ids = (
        set() if args.include_curated
        else load_curated_ids(pathlib.Path(args.curated_readme))
    )

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "download_manifest.json"
    manifest: dict[str, dict] = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}

    ordered = sorted(candidates.items(), key=lambda kv: kv[0], reverse=True)
    limit = None if args.no_limit else args.limit
    if limit is not None and len(ordered) > limit:
        print(f"{len(ordered)} candidates selected, capping to --limit {limit} "
              "(use --no-limit to remove).")
        ordered = ordered[:limit]

    limiter = RateLimiter(args.min_interval)
    counts = {"downloaded": 0, "skipped_curated": 0, "skipped_exists": 0, "failed": 0}

    for base_id, info in ordered:
        dest = out_dir / f"{base_id}_{_slug(info['title'])}.pdf"
        if base_id in curated_ids:
            print(f"[skip: curated in {args.curated_readme}] {base_id} — {info['title'][:70]}")
            counts["skipped_curated"] += 1
            manifest[base_id] = {**info, "status": "skipped_curated"}
            continue
        if dest.exists() and not args.force:
            print(f"[skip: already have it] {dest.name}")
            counts["skipped_exists"] += 1
            manifest[base_id] = {**info, "status": "skipped_exists", "path": str(dest)}
            continue

        print(f"[downloading] {info['arxiv_id']} — {info['title'][:70]}")
        ok, detail = download_pdf(limiter, info["arxiv_id"], dest)
        if ok:
            print(f"  -> saved {dest.name} ({detail})")
            counts["downloaded"] += 1
            manifest[base_id] = {**info, "status": "downloaded", "path": str(dest), "size": detail}
        else:
            print(f"  -> FAILED: {detail}")
            counts["failed"] += 1
            manifest[base_id] = {**info, "status": "failed", "error": detail}

    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("\n=== SUMMARY ===")
    for k, v in counts.items():
        print(f"{k}: {v}")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
