"""The on-disk layout every probe scan shares, and its reader.

A scan directory holds

* ``meta.json``: ``{"set": ..., "kind": "topics" | "recent", ...}``, written by the scanner;
* ``<probe>.jsonl``: one arXiv record per line (fields as in ``eidothea.arxiv.parse``);
* ``counts.json`` (topic scans only): ``{probe: {"windows": [[label, n], ...], "total": n, "query": q}}``.

``scan-arxiv-topics`` and ``scan-arxiv-recent`` write it; ``build-catalog``, ``trend-counts`` and
``download-pdfs`` read it, whatever the field.
"""

from __future__ import annotations

import json
from pathlib import Path


def write_meta(out: Path, meta: dict) -> None:
    """Record what a scan is; refuse to mix two different scans in one directory."""
    path = out / "meta.json"
    if path.exists():
        old = json.loads(path.read_text())
        clash = {k: (old.get(k), v) for k, v in meta.items() if k in old and old[k] != v}
        if clash:
            raise SystemExit(f"{out} already holds a different scan ({clash}); use another --out")
        meta = {**old, **meta}
    path.write_text(json.dumps(meta, indent=1) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load(scan_dir: str | Path) -> tuple[dict, dict, dict[str, dict]]:
    """``(meta, counts, papers)``; each paper appears once and lists the probes that found it."""
    root = Path(scan_dir)
    meta = json.loads((root / "meta.json").read_text()) if (root / "meta.json").exists() else {}
    counts = json.loads((root / "counts.json").read_text()) if (root / "counts.json").exists() else {}
    papers: dict[str, dict] = {}
    for fp in sorted(root.glob("*.jsonl")):
        for r in read_jsonl(fp):
            papers.setdefault(r["id"], dict(r, probes=[]))["probes"].append(fp.stem)
    return meta, counts, papers
