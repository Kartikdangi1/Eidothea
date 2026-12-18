"""Citation snowballing: find papers through the references and citations of papers already found.

    eidothea snowball --set robot_learning                    # seeds: the 50 most cited papers of the set
    eidothea snowball --ids 2507.07969 10.1109/ICRA.2025.1 --direction forward

Keyword probes only find papers that use the probes' words. Snowballing finds the rest: the papers
the best papers build on (``backward``: their reference lists) and the newer papers building on them
(``forward``: papers citing them), through OpenAlex. A candidate is kept when it matches a probe of
any built-in set, or when at least ``--min-links`` seeds cite it (being cited by several of the
field's key papers is evidence enough, whatever words it uses; citing several is not, since anything
can cite a famous paper). Kept papers go into the store with source ``snowball:backward`` /
``snowball:forward`` (``snowball:opencitations`` with ``--via opencitations``); the rest are dropped
and counted.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from eidothea.discover.run import Progress, Tagger, store_record
from eidothea.discover.sources import OpenAlexSource
from eidothea.store import Store, norm_doi


def resolve_seeds(store: Store, oa: OpenAlexSource, seeds: list[dict]) -> list[str]:
    """OpenAlex ids for the seeds, looked up by DOI (arXiv papers by their arXiv DOI) when missing."""
    have = [s["openalex"] for s in seeds if s.get("openalex")]
    missing = {}
    for s in seeds:
        if s.get("openalex"):
            continue
        doi = s.get("doi") or (f"10.48550/arxiv.{s['arxiv'].lower()}" if s.get("arxiv") else "")
        if doi:
            missing[doi.lower()] = s
    for rec in oa.by_ids(list(missing), key="doi") if missing else []:
        if rec.get("openalex"):
            have.append(rec["openalex"].rsplit("/", 1)[-1])
            store.upsert(rec, "openalex")         # fills in the OpenAlex id and references
    return list(dict.fromkeys(have))


def snowball(store: Store, *, set_name: str | None = None, tag: str | None = None, ids: list[str] | None = None,
             seeds: int = 50, direction: str = "both", min_links: int = 2, per_seed: int = 100,
             progress: str | None = None, run: str | None = None, via: tuple[str, ...] = ("openalex",)) -> dict:
    """Follow the citation graph of seed papers through OpenAlex into ``store``; returns counts.

    Seeds are ``ids`` (arXiv ids, DOIs, openalex:W...) or the ``seeds`` most cited papers tagged
    ``tag`` or ``set_name``. ``direction``: both, backward (what they cite) or forward (what cites them).
    A candidate is kept if it matches a probe or is linked to at least ``min_links`` seeds.
    ``via``: citation graphs to follow, ``openalex`` and/or ``opencitations`` (open, by DOI).
    """
    run = run or "snowball-" + time.strftime("%Y%m%d-%H%M%S")
    prog = Progress(progress, run)
    oa = OpenAlexSource()
    tagger = Tagger()
    if ids:
        seed_rows = [store.get(pid) for pid in (store.resolve(i) for i in ids) if pid]
        missing = [i for i in ids if not store.resolve(i)]
        if missing:
            from eidothea.store import parse_id
            dois = [a.split(":", 1)[1] for i in missing for a in parse_id(i) if a.startswith("doi:")]
            dois += [f"10.48550/arxiv.{a.split(':', 1)[1].lower()}" for i in missing for a in parse_id(i)
                     if a.startswith("arxiv:")]
            for rec in oa.by_ids(dois, key="doi") if dois else []:
                pid, _ = store.upsert(rec, "openalex")
                seed_rows.append(store.get(pid))
    elif set_name or tag:
        seed_rows = store.papers(tag=tag or set_name, limit=seeds, order="cited")
    else:
        raise ValueError("pass set_name, tag or ids")
    seed_ids = resolve_seeds(store, oa, seed_rows)
    print(f"{len(seed_rows)} seeds, {len(seed_ids)} resolved in OpenAlex", file=sys.stderr, flush=True)
    links: Counter[str] = Counter()
    records: dict[str, tuple[dict, str]] = {}
    if "openalex" in via and direction in ("both", "backward"):
        for rec in oa.by_ids(seed_ids):
            for ref in rec.get("refs") or []:
                links[ref] += 1
        refs = [r for r in links if r not in seed_ids]
        prog.update("backward", candidates=len(refs))
        for rec in oa.by_ids(refs):
            records[rec["openalex"].rsplit("/", 1)[-1]] = (rec, "snowball:backward")
    if "opencitations" in via:
        from eidothea.discover.citations import opencitations_links
        dois = [d for d in (p.get("doi") or (f"10.48550/arxiv.{p['arxiv'].lower()}" if p.get("arxiv") else "")
                            for p in seed_rows) if d]
        cited = opencitations_links(dois, "backward") if direction in ("both", "backward") else {}
        citing = opencitations_links(dois, "forward") if direction in ("both", "forward") else {}
        prog.update("opencitations", candidates=len(cited) + len(citing))
        wanted = list(dict.fromkeys([*cited, *citing]))
        for rec in oa.by_ids(wanted, key="doi") if wanted else []:
            key = rec["openalex"].rsplit("/", 1)[-1]
            doi = norm_doi(rec.get("doi"))
            if doi in cited:
                links[key] += cited[doi]
                records.setdefault(key, (rec, "snowball:opencitations"))
            else:
                records.setdefault(key, (rec, "snowball:opencitations-citing"))
    if "openalex" in via and direction in ("both", "forward"):
        # seeds in parallel: OpenAlex's pace is enforced per host by eidothea.http
        with ThreadPoolExecutor(max_workers=8) as pool:
            for n, recs in enumerate(pool.map(lambda sid: oa.citing(sid, per_seed), seed_ids), 1):
                for rec in recs:
                    key = rec["openalex"].rsplit("/", 1)[-1]
                    links[key] += 1
                    records.setdefault(key, (rec, "snowball:forward"))
                prog.update("forward", seeds_done=n, total=len(seed_ids))
    origin = f"{set_name or (tag or 'snowball').split('/')[0]}/_snowball"
    tally: Counter[str] = Counter()
    for key, (rec, source) in records.items():
        # "cited by several of the field's papers" is strong evidence of belonging; "cites several of
        # them" is not (anything can cite a famous paper), so citing papers must match a probe
        strong = links[key] >= min_links and source in ("snowball:backward", "snowball:opencitations")
        if not tagger.tags(rec) and not strong:
            tally["dropped"] += 1
            continue
        kept, added = store_record(store, tagger, rec, source, run, origin=origin if strong else "")
        tally["kept"] += kept
        tally["added"] += added
    health = {"seeds": len(seed_ids), "candidates": len(records), "kept": 0, "added": 0, "dropped": 0, **tally,
              "cost_usd": round(oa.cost, 4)}
    prog.finish(health=health, run_status="OK" if seed_ids else "WARN", store=store.stats())
    return health


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea snowball", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", help="seed from this set's papers in the store (tag prefix)")
    ap.add_argument("--tag", help="seed from papers with this exact tag (set/probe)")
    ap.add_argument("--ids", nargs="*", help="seed papers by arXiv id, DOI or openalex:W...")
    ap.add_argument("--seeds", type=int, default=50, help="how many top-cited papers to use as seeds")
    ap.add_argument("--direction", choices=["both", "backward", "forward"], default="both")
    ap.add_argument("--min-links", type=int, default=2, help="keep a non-matching candidate linked by this many seeds")
    ap.add_argument("--per-seed", type=int, default=100, help="most citing papers fetched per seed (forward)")
    ap.add_argument("--via", nargs="+", default=["openalex"], choices=["openalex", "opencitations"],
                    help="citation graphs to follow (default: openalex)")
    ap.add_argument("--store", default=None)
    ap.add_argument("--progress", default=None)
    ap.add_argument("--run", default=None)
    args = ap.parse_args(argv)
    if not (args.ids or args.set or args.tag):
        ap.error("pass --set, --tag or --ids")
    h = snowball(Store(args.store), set_name=args.set, tag=args.tag, ids=args.ids, seeds=args.seeds,
                 direction=args.direction, min_links=args.min_links, per_seed=args.per_seed,
                 progress=args.progress, run=args.run, via=tuple(args.via))
    print(f"{h['candidates']} candidates: {h.get('kept', 0)} kept ({h.get('added', 0)} new to the store), "
          f"{h.get('dropped', 0)} dropped (no probe match, fewer than {args.min_links} links); "
          f"OpenAlex cost ${h['cost_usd']:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
