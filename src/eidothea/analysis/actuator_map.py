"""Tag, count and rank the actuator literature, write short tables.

    eidothea actuator-map --out data/maps/actuator data/sweeps/robotics/abstracts.jsonl.gz \
        [data/harvest/cs_RO_2020/records.jsonl.gz data/harvest/eess_SY_2020/records.jsonl.gz]

A third taxonomy over a robotics corpus (``abstracts.jsonl.gz`` from ``analyze-sweep``) and,
optionally, wider harvests from ``harvest-arxiv-oai`` (for example cs.RO and eess.SY back to 2020). Where
``robotics_taxonomy.py`` has one coarse "hardware, actuators" tag, ``actuator_taxonomy.py`` splits it by the
decisions of a joint design (principle, transmission, compliance, motor and materials, sensing and drive,
system level). A paper must first look like an actuator paper (``CORE``: it names an actuator, a motor, a
transmission, a joint module or a muscle; ``ROBOT``: and it is about a robot, joint or wearable); then each subfield needs two hits or one title hit, as in
``body_map.py``, so one passing mention does not tag it. Ranking is from the abstract only: a transparent
reading-priority score, not a quality judgement.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from pathlib import Path

from eidothea.taxonomy.actuator_taxonomy import SUBFIELDS  # noqa: E402
from eidothea.analysis.body_map import CUES, NUMBER, tldr  # noqa: E402
from eidothea import dates

RECENT = dates.months_ago(6)  # papers from the last six months get a small reading-priority bonus

# A paper is an actuator paper only if it names the hardware itself. Lowercase ASCII, like the taxonomy.
CORE = re.compile(
    r"actuator|actuation|\bmotors?\b|gearbox|gear train|reducer|transmission|drivetrain|joint module|"
    r"joint design|artificial muscle|tendon|servo|exoskeleton|prosthe|torque (density|control|sens)|"
    r"hydraulic|pneumatic|\bseas?\b|variable stiffness|quasi-direct|direct[- ]drive|harmonic drive|strain wave")
# ... and it must be about a machine that moves: eess.SY is full of grid, battery and HVAC "actuators".
ROBOT = re.compile(
    r"robot|legged|humanoid|exoskeleton|prosthe|manipulator|gripper|biped|quadruped|\bjoints?\b|haptic|"
    r"wearable|mechatronic|orthosis|end-effector|exosuit|soft actuator|artificial muscle")
# Domains that use the same words for something else (radio, dental, grid); dropped, not just down-ranked.
EXCLUDE = re.compile(
    r"\b(6g|noma|wireless|satellite|constellation|data cent(er|re)|dental|implant|restoration|power grid|"
    r"smart grid|district heating|ris-aided|edge computing|internet of things|iot)\b")
# Reviews and surveys are worth reading first when entering a subfield.
SURVEY = re.compile(r"\b(survey|review|overview|state of the art|state-of-the-art|taxonomy|perspective|tutorial|roadmap)\b")
HARDWARE_RESULT = re.compile(
    r"\d+(\.\d+)?\s?(nm|n·m|n m|n\b|kg|g\b|w/kg|nm/kg|hz|khz|w\b|kw|%|mm|deg|°|rpm|kn)\b", re.I)
JUNK = re.compile(r"\b(llm|large language model|vision-language|diffusion polic|nerf|slam|point cloud|autonomous driving)\b")

_RX = [(sid, re.compile(rx)) for sid, _g, _l, rx in SUBFIELDS]
_LABEL = {sid: lab for sid, _g, lab, _rx in SUBFIELDS}
_GROUP = {sid: g for sid, g, _l, _rx in SUBFIELDS}


def score(rec: dict, hits: int, title_hit: bool) -> float:
    text = rec["abstract"]
    s = 1.0 * min(hits, 3) + (2.0 if title_hit else 0.0)
    s += 2.0 if HARDWARE_RESULT.search(text) else 0.0  # a measured hardware number
    s += 1.0 if NUMBER.search(text) else 0.0
    s += 1.0 if CUES.search(text) else 0.0
    s += 1.0 if SURVEY.search(rec["title"].lower()) else 0.0
    s += 1.0 if (rec.get("journal_ref") or rec.get("doi")) else 0.0
    code = rec.get("code")
    s += 1.0 if code and code not in ("[]", []) else 0.0
    s += 0.5 if str(rec.get("month", "")) >= RECENT else 0.0
    s -= 3.0 if JUNK.search(text.lower()) else 0.0
    return s


def _month(rec: dict) -> str:
    """First-submission month from the arXiv id (the OAI date is the last update)."""
    m = re.match(r"(\d{2})(\d{2})\.\d+$", rec["id"])
    return f"20{m.group(1)}-{m.group(2)}" if m else str(rec.get("month") or rec.get("created", ""))[:7]


def _tag_chunk(lines: list[str]) -> tuple[int, int, dict, dict, dict, dict, dict]:
    n = core = 0
    yr_all: Counter = Counter()
    yr_core: Counter = Counter()
    counts: Counter = Counter()
    per_year: dict[str, Counter] = defaultdict(Counter)
    best: dict[str, list] = defaultdict(list)
    for line in lines:
        rec = json.loads(line)
        title, abstract = rec.get("title", ""), rec.get("abstract", "")
        if not abstract:
            continue
        n += 1
        yr_all[_month(rec)[:4]] += 1
        blob = f"{title}. {abstract}".lower()
        if not (CORE.search(blob) and ROBOT.search(blob)) or EXCLUDE.search(blob):
            continue
        core += 1
        rec["month"] = _month(rec)
        yr_core[rec["month"][:4]] += 1
        title_low = title.lower()
        for sid, pat in _RX:
            hits = sum(1 for _ in islice(pat.finditer(blob), 3))
            title_hit = bool(pat.search(title_low))
            if not hits or (hits < 2 and not title_hit):
                continue
            counts[sid] += 1
            per_year[sid][rec["month"][:4]] += 1
            best[sid].append((score(rec, hits, title_hit), rec["id"], rec["month"], title, abstract,
                              ",".join(sorted(rec.get("categories", "").split()[:2]))))
    return n, core, dict(counts), {k: dict(v) for k, v in per_year.items()}, dict(best), dict(yr_all), dict(yr_core)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("corpora", nargs="+", help="abstracts.jsonl.gz from analyze-sweep and/or records.jsonl.gz from a harvest; the first file wins for a paper in several")
    ap.add_argument("--since", default="2020-01", help="drop papers first submitted before this month")
    ap.add_argument("--top", type=int, default=30)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    seen: dict[str, str] = {}  # id -> raw line; the first corpus that has a paper wins
    for path in args.corpora:
        with gzip.open(path, "rt") as f:
            for line in f:
                pid = json.loads(line)["id"]
                if pid not in seen and (re.match(r"(\d{2})(\d{2})\.\d+$", pid) or "/" in pid):
                    m = re.match(r"(\d{2})(\d{2})\.", pid)
                    if m and f"20{m.group(1)}-{m.group(2)}" < args.since:
                        continue
                    seen[pid] = line
    lines = list(seen.values())
    step = max(1, -(-len(lines) // (4 * (os.cpu_count() or 1))))
    total = core = 0
    yr_all: Counter = Counter()
    yr_core: Counter = Counter()
    counts: Counter = Counter()
    per_year: dict[str, Counter] = defaultdict(Counter)
    best: dict[str, list] = defaultdict(list)
    with ProcessPoolExecutor() as pool:
        for n, c, cc, py, bb, ya, yc_ in pool.map(_tag_chunk, [lines[i:i + step] for i in range(0, len(lines), step)]):
            total, core = total + n, core + c
            yr_all.update(ya)
            yr_core.update(yc_)
            counts.update(cc)
            for sid, yc in py.items():
                per_year[sid].update(yc)
            for sid, ent in bb.items():
                best[sid].extend(ent)

    years = sorted({y for c in per_year.values() for y in c})
    md = ["# Actuator literature map (generated by eidothea actuator-map)\n",
          f"{total} papers scanned (arXiv cs.RO, plus eess.SY when harvested, first submitted since "
          f"{args.since}); {core} look like actuator papers (`CORE` regex). Counts are keyword tags on "
          "title + abstract (two hits or a title hit); a paper can carry several tags. Scores are reading "
          "priority from the abstract, not quality.\n",
          "| group | subfield | total | " + " | ".join(years) + " |",
          "|---|---|---:|" + "---:|" * len(years)]
    md.insert(4, "| | papers scanned | " + str(total) + " | " + " | ".join(str(yr_all.get(y, 0)) for y in years) + " |")
    md.insert(5, "| | actuator papers (CORE+ROBOT) | " + str(core) + " | " + " | ".join(str(yr_core.get(y, 0)) for y in years) + " |")
    rows, summary = [], {"scanned": total, "actuator_papers": core, "scanned_by_year": dict(yr_all),
                         "actuator_by_year": dict(yr_core), "subfields": {}}
    last_group = ""
    for sid, group, label, _ in SUBFIELDS:
        yc = per_year[sid]
        md.append(f"| {group if group != last_group else ''} | {label} | {counts[sid]} | "
                  + " | ".join(str(yc.get(y, 0)) for y in years) + " |")
        last_group = group
        summary["subfields"][sid] = {"group": group, "label": label, "count": counts[sid],
                                     "by_year": {y: yc.get(y, 0) for y in years}}
    for sid, group, label, _ in SUBFIELDS:
        top = sorted(best[sid], key=lambda t: -t[0])[:args.top]
        md.append(f"\n## {group}: {label} ({counts[sid]} papers)\n")
        for sc, pid, month, title, abstract, cats in top[:10]:
            md.append(f"- `{pid}` ({month}, {cats}, {sc:.1f}) {title}. *{tldr(abstract)}*")
        for sc, pid, month, title, abstract, cats in top:
            rows.append("\t".join([sid, pid, month, cats, f"{sc:.1f}", title.replace("\t", " "),
                                   tldr(abstract).replace("\t", " ")]))
    (out / "ranked.tsv").write_text("subfield\tid\tmonth\tcategories\tscore\ttitle\tsummary\n"
                                    + "\n".join(rows) + "\n")
    (out / "actuator_tables.md").write_text("\n".join(md) + "\n")
    (out / "counts.json").write_text(json.dumps(summary, indent=1))
    print(f"scanned {total}, actuator papers {core}")
    for sid, group, label, _ in SUBFIELDS:
        print(f"{sid:16s} {counts[sid]:5d}  " + " ".join(f"{per_year[sid].get(y, 0):4d}" for y in years))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
