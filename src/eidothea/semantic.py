"""Meaning, not keywords: rank a field's papers, find the ones its probes missed, similar papers, duplicates.

    eidothea semantic rank --set medical_robotics              # the set's papers, closest to its core first
    eidothea semantic find --set medical_robotics --top 50     # untagged papers in the store that belong to it
    eidothea semantic similar 2303.04137 --top 20              # papers like one paper
    eidothea semantic duplicates --set robot_learning          # near-identical title + abstract pairs
    eidothea semantic index --set robot_learning               # embed ahead of time (cached in the store)

A set's *profile* is the mean vector of its most cited papers (or of ``--seeds`` you give). Every
paper is scored by cosine similarity to it. ``find`` is the useful one for coverage: papers that
arrived through snowballing, venues or feeds without matching a probe, but read like the field.

Two backends, chosen automatically:

* ``embed`` (``pip install "eidothea[semantic]"``): a sentence-embedding model run on your machine,
  default ``BAAI/bge-small-en-v1.5`` (fast, 384 dimensions); set ``EIDOTHEA_EMBED_MODEL`` for another,
  for example ``allenai/specter2_base`` (trained on citations). Vectors are cached in the store, so
  each paper is embedded once.
* ``tfidf``: no dependencies; TF-IDF over title + abstract. Coarser, but needs nothing.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import struct
import sys
from collections import Counter
from collections.abc import Sequence
from typing import Any

from eidothea import config
from eidothea.store import Store

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
_STOP = set("""a an and are as at be by for from has have in into is it its of on or our that the their this to
we with which via using use used based new show shows study paper approach method methods results propose
proposed can also than these such both while over between""".split())


def text_of(p: dict) -> str:
    return f"{p.get('title') or ''}. {p.get('abstract') or ''}".strip()


def backend_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("sentence_transformers") is not None


# --------------------------------------------------------------------------------------------- vectors
class TfIdf:
    """Sparse TF-IDF vectors (dicts), L2-normalised, over one corpus."""

    name = "tfidf"

    def __init__(self, texts: Sequence[str]) -> None:
        self.docs = [self._terms(t) for t in texts]
        df = Counter(w for d in self.docs for w in set(d))
        n = len(self.docs) or 1
        self.idf = {w: math.log((1 + n) / (1 + c)) + 1 for w, c in df.items()}

    @staticmethod
    def _terms(text: str) -> Counter:
        words = [w for w in re.findall(r"[a-z][a-z0-9-]{2,}", text.lower()) if w not in _STOP]
        return Counter(words + [f"{a} {b}" for a, b in itertools.pairwise(words)])

    def vector(self, terms: Counter) -> dict[str, float]:
        v = {w: (1 + math.log(c)) * self.idf.get(w, 1.0) for w, c in terms.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / norm for w, x in v.items()}

    def vectors(self) -> list[dict[str, float]]:
        return [self.vector(d) for d in self.docs]

    @staticmethod
    def mean(vs: list[dict[str, float]]) -> dict[str, float]:
        out: Counter = Counter()
        for v in vs:
            out.update(v)
        norm = math.sqrt(sum(x * x for x in out.values())) or 1.0
        return {w: x / norm for w, x in out.items()}

    @staticmethod
    def cos(a: dict[str, float], b: dict[str, float]) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(w, 0.0) for w, x in a.items())


class Embeddings:
    """Dense sentence embeddings, cached per paper and model in the store's ``embeddings`` table."""

    name = "embed"

    def __init__(self, store: Store, model: str | None = None) -> None:
        self.store, self.model_name = store, model or config.get("EIDOTHEA_EMBED_MODEL") or DEFAULT_MODEL
        self._model: Any = None
        with store.lock, store.db:
            store.db.execute("CREATE TABLE IF NOT EXISTS embeddings (pid INTEGER NOT NULL, model TEXT NOT NULL, "
                             "vec BLOB NOT NULL, PRIMARY KEY (pid, model))")

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # optional dependency
            self._model = SentenceTransformer(self.model_name)
        return [list(map(float, v)) for v in self._model.encode(texts, batch_size=64, normalize_embeddings=True,
                                                                  show_progress_bar=len(texts) > 2000)]

    def vectors_for(self, papers: list[dict]) -> list[list[float]]:
        db = self.store.db
        have = dict(db.execute(
            "SELECT pid, vec FROM embeddings WHERE model=?", (self.model_name,)))
        todo = [p for p in papers if p["pid"] not in have]
        for i in range(0, len(todo), 512):
            chunk = todo[i:i + 512]
            vecs = self._encode([text_of(p)[:2000] for p in chunk])
            rows = [(p["pid"], self.model_name, struct.pack(f"{len(v)}f", *v)) for p, v in zip(chunk, vecs, strict=True)]
            with self.store.lock, db:
                db.executemany("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)", rows)
            have.update({pid: blob for pid, _m, blob in rows})
        return [list(struct.unpack(f"{len(have[p['pid']]) // 4}f", have[p["pid"]])) for p in papers]

    @staticmethod
    def mean(vs: list[list[float]]) -> list[float]:
        m = [sum(col) / len(vs) for col in zip(*vs, strict=True)]
        norm = math.sqrt(sum(x * x for x in m)) or 1.0
        return [x / norm for x in m]

    @staticmethod
    def cos(a: list[float], b: list[float]) -> float:
        return sum(x * y for x, y in zip(a, b, strict=True))


# --------------------------------------------------------------------------------------------- operations
def _all_papers(store: Store) -> list[dict]:
    return [p for p in store.iter_all() if p.get("title")]


def _space(store: Store, papers: list[dict], backend: str):
    """``(vectors, mean, cos, name)`` for the papers in the chosen backend."""
    use_embed = backend == "embed" or (backend == "auto" and backend_available())
    if use_embed:
        e = Embeddings(store)
        return e.vectors_for(papers), e.mean, e.cos, f"embed:{e.model_name}"
    t = TfIdf([text_of(p) for p in papers])
    return t.vectors(), t.mean, t.cos, "tfidf"


def _brief(p: dict, score: float) -> dict:
    return {"score": round(score, 4), "id": p.get("id"), "title": p.get("title"), "year": p.get("year"),
            "venue": p.get("venue") or "", "cited_by": p.get("cited_by")}


def _profile_rows(store: Store, tag: str, seeds: list[str] | None, n: int) -> list[dict]:
    if seeds:
        rows = store.get_many(seeds)
    else:
        rows = store.papers(tag=tag, order="cited", limit=n)
    return [r for r in rows if r and r.get("title")]


def rank(store: Store, tag: str, *, seeds: list[str] | None = None, profile: int = 50, top: int = 0,
         backend: str = "auto", outside: bool = False) -> dict:
    """Papers scored by similarity to the profile of ``tag``: the tagged ones (``outside=False``) or the
    untagged ones (``outside=True``, what the probes missed)."""
    core = _profile_rows(store, tag, seeds, profile)
    if not core:
        raise ValueError(f"no papers tagged {tag!r} to build a profile from")
    tagged = {p["pid"] for p in store.papers(tag=tag)}
    pool = [p for p in _all_papers(store) if (p["pid"] not in tagged) == outside]
    core_ids = {p["pid"] for p in core}
    papers = core + [p for p in pool if p["pid"] not in core_ids]
    vecs, mean, cos, name = _space(store, papers, backend)
    centre = mean(vecs[:len(core)])
    scored = sorted(((cos(centre, v), p) for v, p in zip(vecs[len(core):], papers[len(core):], strict=True)),
                    key=lambda sp: -sp[0])
    if top:
        scored = scored[:top]
    return {"tag": tag, "backend": name, "profile": len(core), "scored": len(scored),
            "papers": [_brief(p, s) for s, p in scored]}


def similar(store: Store, paper_id: str, *, top: int = 20, backend: str = "auto") -> dict:
    pid = store.resolve(paper_id)
    if pid is None:
        raise KeyError(f"{paper_id} is not in the store")
    target = store.get(pid) or {}
    papers = [target] + [p for p in _all_papers(store) if p["pid"] != pid]
    vecs, _mean, cos, name = _space(store, papers, backend)
    scored = sorted(((cos(vecs[0], v), p) for v, p in zip(vecs[1:], papers[1:], strict=True)), key=lambda sp: -sp[0])
    return {"paper": target.get("title"), "backend": name, "papers": [_brief(p, s) for s, p in scored[:top]]}


def duplicates(store: Store, tag: str = "", *, threshold: float = 0.95, backend: str = "auto",
               limit: int = 5000) -> dict:
    """Pairs of different store entries whose title + abstract are nearly the same text."""
    papers = (store.papers(tag=tag, order="cited", limit=limit) if tag else _all_papers(store)[:limit])
    papers = [p for p in papers if len(p.get("abstract") or "") > 100]
    vecs, _mean, cos, name = _space(store, papers, backend)
    pairs = []
    for i in range(len(papers)):
        for j in range(i + 1, len(papers)):
            s = cos(vecs[i], vecs[j])
            if s >= threshold:
                pairs.append({"score": round(s, 4), "a": _brief(papers[i], s)["title"], "a_id": papers[i]["id"],
                              "b": papers[j]["title"], "b_id": papers[j]["id"]})
    return {"backend": name, "checked": len(papers), "pairs": sorted(pairs, key=lambda p: -p["score"])}


# --------------------------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea semantic", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store")
    ap.add_argument("--backend", choices=["auto", "embed", "tfidf"], default="auto")
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("rank", "find"):
        s = sub.add_parser(name)
        s.add_argument("--set", required=True, help="set or set/probe tag")
        s.add_argument("--seeds", nargs="*", help="papers that define the field (default: its most cited)")
        s.add_argument("--profile", type=int, default=50)
        s.add_argument("--top", type=int, default=30)
        s.add_argument("--tag-as", default="", help="with find: tag the top papers with this tag (e.g. set/_semantic)")
    s = sub.add_parser("similar")
    s.add_argument("paper")
    s.add_argument("--top", type=int, default=20)
    s = sub.add_parser("duplicates")
    s.add_argument("--set", default="")
    s.add_argument("--threshold", type=float, default=0.95)
    s = sub.add_parser("index")
    s.add_argument("--set", default="", help="only this set's papers (default: the whole store)")
    args = ap.parse_args(argv)
    store = Store(args.store)
    if args.cmd in ("rank", "find"):
        r = rank(store, args.set, seeds=args.seeds, profile=args.profile, top=args.top, backend=args.backend,
                 outside=args.cmd == "find")
        if args.cmd == "find" and args.tag_as:
            for p in r["papers"]:
                pid = store.resolve(p["id"])
                if pid:
                    store.tag(pid, "semantic", args.tag_as)
        rows = r["papers"]
        head = f"{r['scored']} papers scored against {r['profile']} profile papers ({r['backend']})"
    elif args.cmd == "similar":
        r = similar(store, args.paper, top=args.top, backend=args.backend)
        rows, head = r["papers"], f"like: {r['paper']} ({r['backend']})"
    elif args.cmd == "duplicates":
        r = duplicates(store, args.set, threshold=args.threshold, backend=args.backend)
        if args.json:
            print(json.dumps(r, indent=1))
            return 0
        print(f"{len(r['pairs'])} near-duplicate pairs among {r['checked']} papers ({r['backend']})")
        for p in r["pairs"][:50]:
            print(f"  {p['score']:.3f}  {p['a_id']}  {p['a'][:60]}\n         {p['b_id']}  {p['b'][:60]}")
        return 0
    else:
        if not backend_available():
            print('needs the embedding backend: pip install "eidothea[semantic]"', file=sys.stderr)
            return 1
        papers = store.papers(tag=args.set) if args.set else _all_papers(store)
        Embeddings(store).vectors_for(papers)
        print(f"{len(papers)} papers embedded")
        return 0
    if args.json:
        print(json.dumps(r, indent=1))
        return 0
    print(head)
    for p in rows:
        print(f"  {p['score']:.3f}  {p['year'] or '':<5} {p['title'][:90]}  [{p['id']}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
