"""Summarise every fetched full text: an evidence card always, a verified model summary when a model is set.

    eidothea fetch-fulltext --scan data/scans/neuro
    eidothea summarize                                   # evidence cards only: no model, seconds
    EIDOTHEA_LLM_URL=http://localhost:8000/v1 EIDOTHEA_LLM_MODEL=<model> eidothea summarize --workers 32

For each paper in ``--fulltext`` (default ``$EIDOTHEA_DATA/fulltext``) this writes
``<out>/<id>.json`` and ``<out>/<id>.md`` (default ``$EIDOTHEA_DATA/summaries``):

* the **evidence card**: the paper's own sentences on contributions, method, results with numbers and
  limitations, with their sections (``eidothea.summarize.card``); no model needed;
* the **model summary** (with ``EIDOTHEA_LLM_URL`` and ``EIDOTHEA_LLM_MODEL``): one call per paper with
  fixed questions, every answer backed by a verbatim quote; then every quote is matched against the
  full text and every number in a claim must appear in the paper (``eidothea.summarize.verify``).

Status per paper: ``verified`` (every model claim passed), ``partly verified``, ``unverified``, or
``card`` (no model run). ``index.jsonl`` lists them all; ``build-catalog --summaries`` adds the status
to the catalog. Many papers go to the model at once (``--workers``): vLLM batches them on the GPU.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from eidothea.fulltext.document import Document, path_for
from eidothea.paths import data_dir
from eidothea.summarize import card, llm, verify

MARK = {True: "✓", False: "✗"}


def locate(doc: Document, quote: str) -> str:
    """The section whose text contains ``quote`` (after normalisation), if any."""
    q = verify.normalize(quote).strip(' ."\'')
    if not q:
        return ""
    if q in verify.normalize(doc.abstract):
        return "Abstract"
    for s in doc.sections:
        if q in verify.normalize(" ".join(s.paragraphs)):
            return s.title or "untitled section"
    if any(q in verify.normalize(c) for c in doc.captions):
        return "caption"
    return ""


def summarize_doc(doc: Document, *, use_model: bool, max_chars: int) -> dict:
    result = {"id": doc.id, "title": doc.title, "fulltext_source": doc.source, "fulltext_format": doc.format,
              "fulltext": "full" if doc.usable() else "partial", "card": card.card(doc), "status": "card"}
    if not use_model:
        return result
    t0 = time.monotonic()
    try:
        m = llm.summarize(doc.title, doc.text(), max_chars=max_chars)
    except Exception as exc:  # noqa: BLE001 - one failed call must not stop the run
        result["model_error"] = f"{exc.__class__.__name__}: {str(exc)[:200]}"
        return result
    paper = verify.Paper(doc.text())
    checked = {k: [dict(verify.check_item(paper, i), section=locate(doc, i["quote"])) for i in items]
               for k, items in m["fields"].items()}
    flat = [i for items in checked.values() for i in items]
    result.update(model=m["model"], truncated=m["truncated"], usage=m["usage"], seconds=round(time.monotonic() - t0, 1),
                  summary=checked, status=verify.status(flat),
                  checked={"items": len(flat), "verified": sum(i["verified"] for i in flat)})
    return result


def to_markdown(doc: Document, r: dict) -> str:
    lines = [f"# {doc.title or doc.id}", "",
             f"`{doc.id}` · full text: {r['fulltext']} ({doc.source}, {doc.format}) · summary: **{r['status']}**"]
    if r.get("model"):
        c = r["checked"]
        lines += [f"Model `{r['model']}`: {c['verified']} of {c['items']} claims verified against the full text"
                  + (" (paper truncated to fit the context window)" if r.get("truncated") else "") + ".", ""]
        for key, label in llm.FIELDS.items():
            items = r["summary"].get(key) or []
            if not items:
                continue
            lines += [f"**{key.replace('_', ' ').capitalize()}**: {label}", ""]
            for i in items:
                why = "" if i["verified"] else (" (quote not found in paper)" if i["quote_match"] == "none" else
                                                f" (numbers not in paper: {', '.join(i['missing_numbers'])})")
                where = f", {i['section']}" if i.get("section") else ""
                lines.append(f"- {MARK[i['verified']]} {i['claim']}{why}")
                lines.append(f"  > {i['quote']}{f' *({where[2:]})*' if where else ''}")
            lines.append("")
    elif r.get("model_error"):
        lines += [f"Model call failed: {r['model_error']}", ""]
    lines.append(card.to_markdown(doc, r["card"]))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea summarize", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fulltext", default=None, help="directory from fetch-fulltext (default: $EIDOTHEA_DATA/fulltext)")
    ap.add_argument("--out", default=None, help="output directory (default: $EIDOTHEA_DATA/summaries)")
    ap.add_argument("--ids", nargs="*", help="only these papers")
    ap.add_argument("--mode", choices=["auto", "card", "model"], default="auto",
                    help="card: no model; model: require the model; auto: model when configured (default)")
    ap.add_argument("--workers", type=int, default=8, help="papers sent to the model at once")
    ap.add_argument("--max-chars", type=int, default=60000, help="paper text sent to the model (about 4 chars a token)")
    ap.add_argument("--limit", type=int, default=0, help="only the first N papers")
    ap.add_argument("--force", action="store_true", help="summarise again even if a summary exists")
    args = ap.parse_args(argv)
    ok, why = llm.available()
    if args.mode == "model" and not ok:
        ap.error(why)
    use_model = ok and args.mode != "card"
    src = Path(args.fulltext) if args.fulltext else data_dir() / "fulltext"
    out = Path(args.out) if args.out else data_dir() / "summaries"
    out.mkdir(parents=True, exist_ok=True)
    paths = sorted(p for p in src.glob("*.json"))
    docs = [Document.load(p) for p in paths]
    if args.ids:
        wanted = set(args.ids)
        docs = [d for d in docs if d.id in wanted]
    if args.limit:
        docs = docs[:args.limit]

    def done(d: Document) -> bool:
        p = path_for(out, d.id, ".json")
        if args.force or not p.exists():
            return False
        return not use_model or "model" in json.loads(p.read_text())

    todo = [d for d in docs if not done(d)]
    print(f"{len(docs)} full texts, {len(docs) - len(todo)} already summarised; "
          f"{'model ' + llm.config()['model'] if use_model else 'evidence cards only (' + (why or 'card mode') + ')'}")
    lock, tally, t0 = threading.Lock(), {}, time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.workers if use_model else 4)) as pool, \
            (out / "index.jsonl").open("a") as index:
        futures = {pool.submit(summarize_doc, d, use_model=use_model, max_chars=args.max_chars): d for d in todo}
        for n, fut in enumerate(as_completed(futures), 1):
            d, r = futures[fut], fut.result()
            path_for(out, d.id, ".json").write_text(json.dumps(r, ensure_ascii=False))
            path_for(out, d.id, ".md").write_text(to_markdown(d, r))
            with lock:
                index.write(json.dumps({"id": d.id, "status": r["status"], **r.get("checked", {}),
                                        **({"error": r["model_error"]} if "model_error" in r else {})}) + "\n")
                index.flush()
                tally[r["status"]] = tally.get(r["status"], 0) + 1
            if n % 25 == 0 or n == len(todo):
                print(f"  {n}/{len(todo)} papers, {n / max(time.monotonic() - t0, 1e-9) * 60:.0f} per minute",
                      flush=True)
    for k, v in sorted(tally.items(), key=lambda kv: -kv[1]):
        print(f"  {v:5d}  {k}")
    print(f"summaries in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
