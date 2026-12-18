"""Ask the papers a question: the passages that answer it, and an answer whose quotes are checked.

    eidothea ask "How is autonomy evaluated for suturing robots?" --tag medical_robotics
    eidothea ask "What action chunk sizes work best?" --tag robot_learning --top 12 --json

Retrieval runs over the full texts in ``$EIDOTHEA_DATA/fulltext`` (``eidothea fetch-fulltext``; papers
without one contribute their abstract): every paragraph is scored with BM25, and reranked by meaning
when the embedding backend is installed (``eidothea[semantic]``). With a model server configured
(``EIDOTHEA_LLM_URL``), the model answers from those passages only, quoting them; every quote is then
checked against its paper's text, as summaries are, and claims whose quote is not there are marked
unverified. Without a model, the ranked passages are the answer.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter

from eidothea.fulltext.document import Document, path_for
from eidothea.paths import data_dir
from eidothea.store import Store

SYSTEM = """You answer a research question using only the numbered passages given. Reply with one JSON
object: {"answer": "two to five sentences", "claims": [{"claim": "...", "quote": "exact words copied from one
passage", "passage": <number>}]}. Every claim needs a verbatim quote from the passage it cites. If the passages
do not answer the question, say so in "answer" and give no claims."""

_WORD = re.compile(r"[a-z0-9][a-z0-9-]+")
_STOP = set("the a an of and or to in for on with is are was were be by as at that this these from we our it its "
            "which can not than into using use used have has".split())


def _terms(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


def passages(store: Store, tag: str = "", *, ids: list[str] | None = None, limit_papers: int = 0) -> list[dict]:
    """Paragraphs (with section names) of the tag's papers: full text where fetched, else the abstract."""
    rows = store.get_many(ids) if ids else store.papers(tag=tag, order="cited", limit=limit_papers)
    folder = data_dir() / "fulltext"
    out = []
    for p in rows:
        if not p:
            continue
        path = path_for(folder, p["id"], ".json")
        if path.exists():
            doc = Document.load(path)
            if doc.abstract:
                out.append({"id": p["id"], "title": p["title"], "section": "Abstract", "text": doc.abstract})
            for sec in doc.sections:
                out += [{"id": p["id"], "title": p["title"], "section": sec.title, "text": para}
                        for para in sec.paragraphs if len(para) > 80]
        elif p.get("abstract"):
            out.append({"id": p["id"], "title": p["title"], "section": "Abstract (no full text)",
                        "text": p["abstract"]})
    return out


def bm25(question: str, docs: list[dict], *, k1: float = 1.5, b: float = 0.75) -> list[tuple[float, dict]]:
    q = set(_terms(question))
    toks = [_terms(f"{d['title']} {d['text']}") for d in docs]
    n = len(toks) or 1
    avg = sum(map(len, toks)) / n or 1
    df = Counter(w for t in toks for w in set(t) if w in q)
    idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}
    scored = []
    for d, t in zip(docs, toks, strict=True):
        tf = Counter(w for w in t if w in q)
        s = sum(idf[w] * f * (k1 + 1) / (f + k1 * (1 - b + b * len(t) / avg)) for w, f in tf.items())
        if s > 0:
            scored.append((s, d))
    return sorted(scored, key=lambda x: -x[0])


def _rerank(question: str, scored: list[tuple[float, dict]], keep: int) -> list[tuple[float, dict]]:
    from eidothea import semantic
    if not semantic.backend_available() or not scored:
        return scored[:keep]
    from sentence_transformers import SentenceTransformer

    from eidothea import config
    model = SentenceTransformer(config.get("EIDOTHEA_EMBED_MODEL"))
    pool = scored[:max(keep * 4, 40)]
    vecs = model.encode([question] + [d["text"][:1500] for _s, d in pool], normalize_embeddings=True)
    top = max(s for s, _d in pool)
    mixed = [(0.5 * float(vecs[0] @ vecs[i + 1]) + 0.5 * s / top, d) for i, (s, d) in enumerate(pool)]
    return sorted(mixed, key=lambda x: -x[0])[:keep]


def ask(store: Store, question: str, *, tag: str = "", ids: list[str] | None = None, top: int = 8,
        model: bool = True) -> dict:
    """The best passages for ``question``, and a verified model answer when a model server is set."""
    docs = passages(store, tag, ids=ids)
    best = _rerank(question, bm25(question, docs), top)
    found = [{"n": i + 1, "score": round(s, 3), **d} for i, (s, d) in enumerate(best)]
    result: dict = {"question": question, "searched": len(docs), "passages": found}
    from eidothea.summarize import llm
    if not model or not best or not llm.available()[0]:
        result["answer"] = None
        return result
    from eidothea.summarize.verify import Paper, check_item
    body = "\n\n".join(f"[{p['n']}] {p['title']} ({p['section']}): {p['text']}" for p in found)
    answer, name = llm.chat_json(SYSTEM, f"Question: {question}\n\nPassages:\n{body}")
    claims = []
    for c in answer.get("claims") or []:
        n = int(c.get("passage") or 0) if str(c.get("passage", "")).isdigit() else 0
        src = found[n - 1] if 0 < n <= len(found) else None
        checked = check_item(Paper(src["text"]), c) if src else {**c, "verified": False, "quote_match": "none"}
        claims.append({**checked, "paper": src["id"] if src else "", "title": src["title"] if src else ""})
    result.update(answer=str(answer.get("answer", "")).strip(), model=name, claims=claims,
                  verified=sum(c["verified"] for c in claims))
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea ask", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question")
    ap.add_argument("--tag", default="", help="search this set's papers (default: the whole store)")
    ap.add_argument("--ids", nargs="*", help="search only these papers")
    ap.add_argument("--top", type=int, default=8, help="passages to keep")
    ap.add_argument("--no-model", action="store_true", help="passages only, even if a model server is set")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--store")
    args = ap.parse_args(argv)
    r = ask(Store(args.store), args.question, tag=args.tag, ids=args.ids, top=args.top, model=not args.no_model)
    if args.json:
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0
    if r.get("answer"):
        print(f"{r['answer']}\n")
        for c in r["claims"]:
            mark = "verified" if c["verified"] else "UNVERIFIED"
            print(f"  [{mark}] {c.get('claim', '')}\n      \"{c.get('quote', '')}\" ({c['paper']})")
        print()
    print(f"{len(r['passages'])} best of {r['searched']} passages:")
    for p in r["passages"]:
        print(f"\n[{p['n']}] {p['title'][:80]}  [{p['id']}]  {p['section']}\n    {p['text'][:400]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
