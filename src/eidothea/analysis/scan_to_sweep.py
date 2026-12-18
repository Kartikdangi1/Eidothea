"""Turn a probe scan into a sweep (catalog, abstracts, summary), tagged with a taxonomy, ready for the graph.

    eidothea scan-arxiv-topics --set physics --from 2011-01 --window 30 --out data/scans/physics
    eidothea scan-to-sweep data/scans/physics --taxonomy physics --out data/sweeps/physics
    eidothea fetch-citations data/sweeps/physics/catalog.tsv.gz --out data/cites/physics --primary ''
    eidothea graph build data/sweeps/physics/catalog.tsv.gz --taxonomy physics --out data/physics.json.gz

A probe scan keeps the most relevant papers per probe; ``analyze-sweep`` expects a whole harvest. This
merges the probes' papers (one per arXiv id, with the probes that found it), tags them with
``--taxonomy`` and writes the files ``analyze-sweep`` writes: ``catalog.tsv.gz``, ``abstracts.jsonl.gz``,
``summary.json`` and ``top/<subfield>.jsonl``. Salience is that of ``analyze-sweep`` plus up to 3 for
being found by several probes.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import json
import sys
from pathlib import Path

from eidothea import scans
from eidothea.analysis.analyze_sweep import salience, venue
from eidothea.taxonomy import load as load_taxonomy

FIELDS = ("comments", "journal_ref", "doi")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea scan-to-sweep", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan_dir", help="directory written by scan-arxiv-topics or scan-arxiv-recent")
    ap.add_argument("--taxonomy", required=True, help="taxonomy to tag with (built-in name or module path)")
    ap.add_argument("--out", required=True, help="output sweep directory")
    ap.add_argument("--top", type=int, default=60, help="papers kept per subfield in top/")
    args = ap.parse_args(argv)
    tax = load_taxonomy(args.taxonomy)
    _meta, _counts, papers = scans.load(args.scan_dir)
    out = Path(args.out)
    (out / "top").mkdir(parents=True, exist_ok=True)
    plist = sorted(papers.values(), key=lambda r: (r.get("created", ""), r["id"]), reverse=True)
    by_year: collections.Counter[str] = collections.Counter()
    cats: collections.Counter[str] = collections.Counter()
    venues: collections.Counter[str] = collections.Counter()
    tagged: dict[str, list[dict]] = {i: [] for i, *_ in tax.SUBFIELDS}
    untagged = 0
    with gzip.open(out / "catalog.tsv.gz", "wt") as cat:
        cat.write("id\tcreated\tcategories\ttags\tsalience\tvenue\tcode\ttitle\n")
        for r in plist:
            for k in FIELDS:
                r.setdefault(k, "")
            r.setdefault("n_authors", len(r.get("authors") or []))
            r["tags"] = tax.tag(r.get("title", ""), r.get("abstract", ""))
            r["salience"] = salience(r) + min(len(r["probes"]) - 1, 3)
            by_year[(r.get("created") or "unknown")[:4]] += 1
            cats.update((r.get("categories") or "").split())
            v = venue(r)
            if v:
                venues[v] += 1
            untagged += not r["tags"]
            for t in r["tags"]:
                tagged[t].append(r)
            cat.write("\t".join([r["id"], r.get("created", ""), r.get("categories", ""), ",".join(r["tags"]),
                                 str(r["salience"]), v, "1" if r.get("code") else "",
                                 (r.get("title") or "").replace("\t", " ")]) + "\n")
    keys = ("id", "created", "categories", "title", "authors", "n_authors", *FIELDS, "code", "probes", "tags",
            "salience", "abstract")
    with gzip.open(out / "abstracts.jsonl.gz", "wt") as f:
        for r in plist:
            f.write(json.dumps({"month": (r.get("created") or "")[:7], **{k: r.get(k) for k in keys}}) + "\n")
    months = sorted((r.get("created") or "")[:7] for r in plist if r.get("created"))
    summary = {"n_papers": len(plist), "taxonomy": args.taxonomy,
               "window": f"{months[0]} to {months[-1]}" if months else "", "untagged": untagged,
               "years": dict(sorted(by_year.items())), "categories": dict(cats.most_common(40)),
               "venues": dict(venues.most_common(30)), "subfields": {}}
    for sid, group, label, _rx in tax.SUBFIELDS:
        tp = tagged[sid]
        summary["subfields"][sid] = {"group": group, "label": label, "count": len(tp),
                                     "with_code": sum(1 for p in tp if p.get("code"))}
        best = sorted(tp, key=lambda p: (sid in tax.tag_title(p.get("title", "")), p["salience"],
                                         p.get("created", "")), reverse=True)
        with open(out / "top" / f"{sid}.jsonl", "w") as f:
            f.writelines(json.dumps({k: p.get(k) for k in keys}) + "\n" for p in best[:args.top])
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"{len(plist)} papers, {untagged} untagged ({untagged / max(len(plist), 1):.1%}) -> {out}")
    for sid, s in sorted(summary["subfields"].items(), key=lambda kv: -kv[1]["count"]):
        print(f"  {sid:<22s} {s['count']:5d} papers {s['with_code']:4d} with code  {s['label']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
