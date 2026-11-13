"""Tag, count and rank a paper corpus against a whole-robot taxonomy; write per-sub-repository reading lists.

    eidothea robot-map --out data/papers/humanoid_map_2026-10 \
        --extra /tmp/oai/cs_RO_2020/records.jsonl.gz /tmp/oai/eess_SY_2020/records.jsonl.gz \
                /tmp/oai/cs_HC/records.jsonl.gz /tmp/oai/cs_SE/records.jsonl.gz ...

Generalises ``actuator_map.py``. ``--taxonomy`` names a module in this directory with ``SUBFIELDS``
(default ``humanoid_taxonomy``: one group per sub-repository of an open-source humanoid). Corpora are the saved cs.RO
sweep (Oct 2024 on) plus any ``records.jsonl.gz`` from ``harvest_arxiv_oai.py``.

Rules, so one passing mention does not tag a paper and unrelated fields do not leak in:

* a paper must mention a robot-like thing (``ROBOT``) unless its primary category is cs.RO or cs.SY-with-robot;
* a subfield needs two hits in title + abstract, or one hit in the title;
* ``EXCLUDE`` drops radio, grid and dental papers that reuse robotics words.

Per subfield it writes the top papers by a transparent reading-priority score (hits, a title match, a measured number,
a code link, a journal reference, recency; a survey is flagged and listed separately), with the repository or project
page when the authors gave one. The score is triage, not quality: it cannot tell you a method is the best, only which
abstracts to read first. Reading the abstract and the full text is what turns a candidate into a finding.

Outputs: ``tables.md`` (counts by year, then per group the top papers), ``ranked.tsv`` (every listed paper),
``with_code.tsv`` (papers that link code or a project page), ``surveys.tsv`` and ``counts.json``.
"""

from __future__ import annotations

import argparse
import gzip
from eidothea.taxonomy import load as load_taxonomy
import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from pathlib import Path

from eidothea.analysis.body_map import CUES, NUMBER, tldr  # noqa: E402
from eidothea.paths import data_dir

ROOT = data_dir() / "papers"
BASE = ROOT / "robotics_sweep_2026-10" / "abstracts.jsonl.gz"

ROBOT = re.compile(
    r"robot|legged|humanoid|biped|quadruped|exoskeleton|prosthe|manipulator|gripper|teleoperat|telepresence|avatar|"
    r"embodied|locomotion|actuator|end-effector|mocap|motion capture|whole-body")
EXCLUDE = re.compile(
    r"\b(6g|noma|wireless sensor|satellite|constellation|data cent(er|re)|dental|implant|power grid|smart grid|"
    r"district heating|ris-aided|internet of things|iot|blockchain|cryptocurrenc\w*)\b")
SURVEY = re.compile(r"\b(survey|review|overview|state of the art|state-of-the-art|taxonomy|roadmap|tutorial|systematic literature)\b")
FOCUS = re.compile(r"humanoid|biped|legged|quadruped|whole-body")  # a title about the target robot class
JUNK = re.compile(r"\b(llm agent benchmark|autonomous driving|nuscenes|medical imaging)\b")
URL = re.compile(r"https?://[^\s)\]}>,\"']+", re.I)
CODE_HOST = re.compile(r"(github|gitlab|huggingface)\.(com|io|co)|\.github\.io|project page", re.I)
SOURCE_CODE_ONLY = re.compile(r"(github\.com|gitlab\.com|huggingface\.co)/", re.I)

_TAX = None  # set in main() before the pool forks, so workers inherit it
_RX: list = []
_GATE: dict = {}


def _load(name: str) -> None:
    global _TAX, _RX, _GATE
    _TAX = load_taxonomy(name)
    gates = {g: re.compile(rx) for g, rx in getattr(_TAX, "GATES", {}).items()}
    _RX = [(sid, re.compile(rx)) for sid, _g, _l, rx in _TAX.SUBFIELDS]
    _GATE = {sid: gates[g] for sid, g, _l, _rx in _TAX.SUBFIELDS if g in gates}


def _month(rec: dict) -> str:
    m = re.match(r"(\d{2})(\d{2})\.\d+$", rec["id"])
    return f"20{m.group(1)}-{m.group(2)}" if m else str(rec.get("month") or rec.get("created", ""))[:7]


def _code(rec: dict) -> str:
    """First code or project URL the record carries (the sweep stores a list; older files a string)."""
    c = rec.get("code")
    if isinstance(c, str):
        c = URL.findall(c)
    urls = [u.rstrip(".") for u in (c or [])]
    for u in urls:
        if SOURCE_CODE_ONLY.search(u):
            return u
    if urls:
        return urls[0]
    for u in URL.findall(f"{rec.get('comments', '')} {rec.get('journal_ref', '')}"):
        if CODE_HOST.search(u):
            return u.rstrip(".")
    return ""


def score(rec: dict, hits: int, title_hit: bool, code: str, month: str) -> float:
    text = rec["abstract"]
    s = 1.0 * min(hits, 3) + (3.0 if title_hit else 0.0)
    s += 1.5 if FOCUS.search(rec["title"].lower()) else 0.0
    s += 2.0 if NUMBER.search(text) else 0.0
    s += 1.0 if CUES.search(text) else 0.0
    s += 2.0 if code else 0.0
    s += 1.0 if (rec.get("journal_ref") or rec.get("doi")) else 0.0
    s += 0.5 if month >= "2026-04" else 0.0
    s -= 3.0 if JUNK.search(text.lower()) else 0.0
    return s


def _tag_chunk(lines: list[str]):
    n = kept = 0
    yr_all: Counter = Counter()
    yr_kept: Counter = Counter()
    counts: Counter = Counter()
    per_year: dict[str, Counter] = defaultdict(Counter)
    best: dict[str, list] = defaultdict(list)
    for line in lines:
        rec = json.loads(line)
        title, abstract = rec.get("title", ""), rec.get("abstract", "")
        if not abstract:
            continue
        n += 1
        month = _month(rec)
        yr_all[month[:4]] += 1
        blob = f"{title}. {abstract}".lower()
        cats = rec.get("categories", "").split()
        primary = cats[0] if cats else ""
        if EXCLUDE.search(blob) or not (primary == "cs.RO" or ROBOT.search(blob)):
            continue
        kept += 1
        yr_kept[month[:4]] += 1
        title_low = title.lower()
        code = _code(rec)
        is_survey = bool(SURVEY.search(title_low))
        for sid, pat in _RX:
            if sid in _GATE and not _GATE[sid].search(blob):
                continue
            hits = sum(1 for _ in islice(pat.finditer(blob), 3))
            title_hit = bool(pat.search(title_low))
            if not hits or (hits < 2 and not title_hit):
                continue
            counts[sid] += 1
            per_year[sid][month[:4]] += 1
            best[sid].append((score(rec, hits, title_hit, code, month), rec["id"], month, title, abstract,
                              ",".join(cats[:2]), code, is_survey))
    return n, kept, dict(yr_all), dict(yr_kept), dict(counts), {k: dict(v) for k, v in per_year.items()}, dict(best)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--taxonomy", default="humanoid_taxonomy")
    ap.add_argument("--extra", nargs="*", default=[], help="records.jsonl.gz from harvest_arxiv_oai.py")
    ap.add_argument("--since", default="2020-01")
    ap.add_argument("--top", type=int, default=8, help="papers listed per subfield in tables.md")
    ap.add_argument("--keep", type=int, default=40, help="papers kept per subfield in ranked.tsv")
    args = ap.parse_args()
    _load(args.taxonomy)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    seen: dict[str, str] = {}  # id -> raw line; the saved sweep wins over a harvest of the same paper
    for path in [BASE, *args.extra]:
        if not Path(path).exists():
            print(f"skip missing {path}")
            continue
        with gzip.open(path, "rt") as f:
            for line in f:
                pid = json.loads(line)["id"]
                m = re.match(r"(\d{2})(\d{2})\.", pid)
                if pid in seen or not (m or "/" in pid):
                    continue
                if m and f"20{m.group(1)}-{m.group(2)}" < args.since:
                    continue
                seen[pid] = line
    lines = list(seen.values())
    step = max(1, -(-len(lines) // (4 * (os.cpu_count() or 1))))
    total = kept = 0
    yr_all: Counter = Counter()
    yr_kept: Counter = Counter()
    counts: Counter = Counter()
    per_year: dict[str, Counter] = defaultdict(Counter)
    best: dict[str, list] = defaultdict(list)
    with ProcessPoolExecutor() as pool:
        for n, k, ya, yk, cc, py, bb in pool.map(_tag_chunk, [lines[i:i + step] for i in range(0, len(lines), step)]):
            total, kept = total + n, kept + k
            yr_all.update(ya)
            yr_kept.update(yk)
            counts.update(cc)
            for sid, yc in py.items():
                per_year[sid].update(yc)
            for sid, ent in bb.items():
                best[sid].extend(ent)

    years = sorted(y for y in yr_all if y >= args.since[:4])
    groups: list[str] = []
    for _i, g, _l, _r in _TAX.SUBFIELDS:
        if g not in groups:
            groups.append(g)
    md = ["# Whole-robot literature map (generated by scripts/research/robot_map.py)\n",
          f"{total} papers scanned since {args.since}; {kept} pass the robot-context gate. Taxonomy: `{args.taxonomy}`. "
          "A paper carries a tag with two hits or one title hit, so one passing mention does not count. Scores are reading "
          "priority from the abstract, not quality, and `code` is whatever repository or project page the authors listed.\n",
          "| group | subfield | total | " + " | ".join(years) + " |", "|---|---|---:|" + "---:|" * len(years),
          "| | papers scanned | " + str(total) + " | " + " | ".join(str(yr_all.get(y, 0)) for y in years) + " |",
          "| | pass robot gate | " + str(kept) + " | " + " | ".join(str(yr_kept.get(y, 0)) for y in years) + " |"]
    last = ""
    summary = {"scanned": total, "robot_gate": kept, "subfields": {}}
    for sid, g, lab, _r in _TAX.SUBFIELDS:
        yc = per_year[sid]
        md.append(f"| {g if g != last else ''} | {lab} | {counts[sid]} | " + " | ".join(str(yc.get(y, 0)) for y in years) + " |")
        last = g
        summary["subfields"][sid] = {"group": g, "label": lab, "count": counts[sid],
                                     "by_year": {y: yc.get(y, 0) for y in years}}
    rows, code_rows, survey_rows = [], [], []
    for g in groups:
        md.append(f"\n## {g}\n")
        for sid, gg, lab, _r in _TAX.SUBFIELDS:
            if gg != g:
                continue
            ranked = sorted(best[sid], key=lambda t: -t[0])
            surveys = [t for t in ranked if t[7]][:3]
            md.append(f"### {lab} ({counts[sid]} papers)\n")
            for sc, pid, month, title, abstract, cats, code, _sv in ranked[:args.top]:
                tail = f" [code]({code})" if code else ""
                md.append(f"- `{pid}` ({month}, {cats}, {sc:.1f}) {title}. *{tldr(abstract)}*{tail}")
            if surveys:
                md.append("  - surveys: " + "; ".join(f"`{t[1]}` {t[3][:80]}" for t in surveys))
            md.append("")
            for sc, pid, month, title, abstract, cats, code, sv in ranked[:args.keep]:
                rows.append("\t".join([g, sid, pid, month, cats, f"{sc:.1f}", code, "1" if sv else "",
                                       title.replace("\t", " "), tldr(abstract).replace("\t", " ")]))
            for sc, pid, month, title, abstract, cats, code, sv in [t for t in ranked if t[6]][:12]:
                code_rows.append("\t".join([g, sid, pid, month, f"{sc:.1f}", code, title.replace("\t", " ")]))
            for t in surveys:
                survey_rows.append("\t".join([g, sid, t[1], t[2], t[5], t[3].replace("\t", " ")]))
    (out / "ranked.tsv").write_text("group\tsubfield\tid\tmonth\tcategories\tscore\tcode\tsurvey\ttitle\tsummary\n"
                                    + "\n".join(rows) + "\n")
    (out / "with_code.tsv").write_text("group\tsubfield\tid\tmonth\tscore\tcode\ttitle\n" + "\n".join(code_rows) + "\n")
    (out / "surveys.tsv").write_text("group\tsubfield\tid\tmonth\tscore\ttitle\n" + "\n".join(survey_rows) + "\n")
    (out / "tables.md").write_text("\n".join(md) + "\n")
    (out / "counts.json").write_text(json.dumps(summary, indent=1))
    print(f"scanned {total}, robot gate {kept}")
    for g in groups:
        print(f"{g:24s} " + "  ".join(f"{sid}:{counts[sid]}" for sid, gg, _l, _r in _TAX.SUBFIELDS if gg == g))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
