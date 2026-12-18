"""Turn a probe scan of any field into a ranked catalog and growth tables.

    eidothea scan-arxiv-topics --set neuro --out data/scans/neuro
    eidothea build-catalog data/scans/neuro

Reads a scan directory (``eidothea.scans``) and writes, next to it or under ``--out``:

* ``catalog.tsv``: every paper once (id, date, group, score, themes, code, probes, title), best first;
* ``papers.jsonl.gz``: the same papers with abstracts, so the catalog can be rebuilt or re-scored offline;
* ``tables.md``: per probe, matches per window and growth from the first window to the last, then the
  top papers of each probe (by citation count when ``--citations`` gives a ``fetch-citations`` file,
  else by score), with each paper's summary status when ``--summaries`` points at a ``summarize`` run.

The score is a reading-priority aid, not a quality judgement: the set's ``THEMES`` (weighted regexes
over title and abstract), plus 2 for a code link and up to 3 for being found by several probes. A low
score can still matter, so the TSV keeps everything.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

from eidothea import dates, scans
from eidothea.probes import sets


def score(p: dict, themes: list[tuple[str, int, str]]) -> tuple[int, list[str]]:
    text = (p["title"] + " " + p["abstract"]).lower()
    hit = {name: w for rx, w, name in themes if re.search(rx, text)}
    return sum(hit.values()) + (2 if p.get("code") else 0) + min(len(p["probes"]) - 1, 3), sorted(hit)


def window_counts(papers: dict[str, dict], probes: list[str]) -> dict[str, dict]:
    """Per-window counts from the papers themselves, for scans without ``counts.json``."""
    months = sorted(p["created"][:7] for p in papers.values() if p.get("created"))
    if not months:
        return {}
    start = max(months[0], dates.shift(months[-1], -47))     # the last four years; older papers in one column
    wins = dates.windows(start, months[-1])
    out = {}
    for probe in probes:
        c = Counter(p["created"][:7] for p in papers.values() if probe in p["probes"])
        per = [[label, sum(n for m, n in c.items() if a <= m <= b)] for label, a, b in wins]
        if months[0] < start:   # same columns for every probe
            per.insert(0, [f"before {start}", sum(n for m, n in c.items() if m < start)])
        out[probe] = {"windows": per, "total": sum(c.values())}
    return out


def growth(windows: list[list]) -> str:
    windows = [w for w in windows if not str(w[0]).startswith("before")]
    first, last = windows[0][1], windows[-1][1]
    return f"x{last / first:.1f}" if first else "n/a"


def load_citations(path: str | None) -> dict[str, int]:
    if not path:
        return {}
    with open(path) as f:
        return {r["id"]: int(r.get("citations") or 0) for r in csv.DictReader(f, delimiter="\t")}


def load_summary_status(directory: str | None) -> dict[str, str]:
    """``{paper id: status}`` from a summarize run's ``index.jsonl`` (the latest line per paper wins)."""
    if not directory or not (Path(directory) / "index.jsonl").exists():
        return {}
    out = {}
    for line in (Path(directory) / "index.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["id"]] = r["status"]
    return out


def tables(title: str, probe_set, counts: dict, papers: dict[str, dict], top: int) -> str:
    lines = [f"# {title}", "", "Counts are keyword matches on arXiv; scores are reading priority, not quality.", ""]
    for label, names in sets.groups(probe_set).items():
        names = [k for k in names if k in counts]
        if not names:
            continue
        wins = [w[0] for w in counts[names[0]]["windows"]]
        lines += [f"## {label}", "", "| probe | total | " + " | ".join(wins) + " | growth |",
                  "|---|---:|" + "---:|" * len(wins) + "---:|"]
        for k in names:
            c = counts[k]
            lines.append(f"| `{k}` | {c['total']} | " + " | ".join(str(w[1]) for w in c["windows"])
                         + f" | {growth(c['windows'])} |")
        lines.append("")
        for k in names:
            best = sorted((p for p in papers.values() if k in p["probes"]),
                          key=lambda p: (-p.get("citations", 0), -p["score"], p["id"]))
            lines += [f"### `{k}`", ""]
            lines += [f"- [{p['id']}](https://arxiv.org/abs/{p['id']}) ({p['created']}, score {p['score']}"
                      + (f", {p['citations']} cites" if "citations" in p else "")
                      + (f", summary {p['summary']}" if p.get("summary") else "") + "): "
                      f"{p['title']}" for p in best[:top]]
            lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea build-catalog", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan_dir")
    ap.add_argument("--set", default=None, help="probe set for groups and scoring (default: the scan's own)")
    ap.add_argument("--out", default=None, help="output directory (default: the scan directory)")
    ap.add_argument("--top", type=int, default=8, help="papers listed per probe in tables.md")
    ap.add_argument("--citations", default=None, help="citations.tsv from fetch-citations, to rank by citations")
    ap.add_argument("--summaries", default=None, help="directory from summarize: adds each paper's summary status")
    args = ap.parse_args(argv)
    meta, counts, papers = scans.load(args.scan_dir)
    name = args.set or meta.get("set")
    if not name:
        ap.error("the scan has no meta.json; pass --set")
    probe_set = sets.load(name)
    probes = [k for k in probe_set.PROBES if any(k in p["probes"] for p in papers.values())]
    counts = {k: v for k, v in counts.items() if k in probes} or window_counts(papers, probes)
    cites = load_citations(args.citations)
    status = load_summary_status(args.summaries)
    for p in papers.values():
        p["score"], p["themes"] = score(p, sets.themes(probe_set))
        if cites:
            p["citations"] = cites.get(p["id"], 0)
        if status:
            p["summary"] = status.get(p["id"], "")
        p["group"] = ",".join(sorted({sets.group_of(probe_set, k) for k in p["probes"]} - {""}))
    ranked = sorted(papers.values(), key=lambda p: (-p["score"], p["id"]))
    out = Path(args.out or args.scan_dir)
    out.mkdir(parents=True, exist_ok=True)
    tsv = ["arxiv_id\tdate\tgroup\tscore\tthemes\tcode\tprobes\ttitle" + ("\tsummary" if status else "")]
    tsv += [f"{p['id']}\t{p['created']}\t{p['group']}\t{p['score']}\t{','.join(p['themes'])}\t"
            f"{'y' if p.get('code') else ''}\t{','.join(p['probes'])}\t{p['title'].replace(chr(9), ' ')}"
            + (f"\t{p.get('summary', '')}" if status else "")
            for p in ranked]
    (out / "catalog.tsv").write_text("\n".join(tsv) + "\n")
    with gzip.open(out / "papers.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(p) + "\n" for p in ranked)
    (out / "tables.md").write_text(tables(f"Probe tables: {name}", probe_set, counts, papers, args.top) + "\n")
    print(f"{len(papers)} papers across {len(probes)} probes -> {out}/catalog.tsv, tables.md, papers.jsonl.gz")
    return 0


if __name__ == "__main__":
    sys.exit(main())
