"""Collect public, anonymous submissions from OpenReview (papers that are not on arXiv yet).

    export OPENREVIEW_USERNAME=you@example.org
    export OPENREVIEW_PASSWORD=...          # read from the environment, never from the command line
    eidothea fetch-openreview --venue ICLR.cc/2027/Conference \
        --out data/openreview/iclr2027

Why: ICLR keeps every submission public on OpenReview during double-blind review
(``public_submissions`` is true in the venue's group settings, and withdrawn and desk-rejected
submissions stay public), so it is the freshest source of robot-learning work that has not reached
arXiv. NeurIPS 2026, ICML 2026, CoRL 2026 and RLC 2026 have ``public_submissions`` false.

Access: OpenReview currently answers anonymous API requests from some networks with
``403 ChallengeRequiredError`` (a bot challenge). This script does not try to get around that; it
logs in with the official ``openreview-py`` client using your own account, which is the supported
way to use the API. If you are still challenged, run it from a normal machine or a browser session.

For venues whose submissions stay private during review the same call returns whatever the venue
has made readable to you, normally the accepted papers after the decisions (not tested).
``--submission-name Withdrawn_Submission`` or ``Desk_Rejected_Submission`` selects those pools.

What it keeps and what it deliberately does not: title, abstract, keywords, TL;DR, primary area,
status, dates and the forum link. It never reads or stores author fields. Anonymous submissions are
unrefereed and under review: use them to see what is coming, do not cite them as evidence, and do
not try to identify the authors. ICLR reveals the authors of withdrawn submissions at once and of
accepted papers after the decision; the paper often reaches arXiv around then. Keep the output
outside the repository: it is a snapshot of work its authors can still change or withdraw.

Method: server-side search for each robotics term (cheap), de-duplicated, then a client-side regex
filter on title, abstract and keywords. ``--all`` instead downloads every submission and filters
locally (tens of thousands of notes for a large venue). ``--selftest`` checks the parsing and
filtering on a fake note without any network.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import ClassVar

from eidothea import config

TERMS = [
    "robot", "robotic", "manipulation", "humanoid", "locomotion", "embodied",
    "vision-language-action", "action chunk", "diffusion policy", "flow matching policy",
    "imitation learning",
    "reinforcement learning robot", "sim-to-real", "world model robot", "teleoperation",
    "legged", "quadruped", "dexterous", "grasp", "LIBERO", "VLA",
]
ROBOT_RE = re.compile(
    r"\brobot|\brobotic|manipulat|humanoid|locomotion|embodied|vision-language-action|\bvla\b|"
    r"action chunk|diffusion polic|imitation learning|sim-to-real|teleoperat|legged|quadruped|"
    r"dexterous|grasp|libero|mujoco|isaac", re.I)
KEEP = ("title", "abstract", "keywords", "TLDR", "TL;DR", "primary_area", "venue", "venueid")


def value(content: dict, key: str):
    """OpenReview API v2 wraps each field as ``{"value": ...}``."""
    v = content.get(key)
    return v.get("value") if isinstance(v, dict) else v


def note_to_record(note) -> dict:
    """Turn one OpenReview note into a record. Author fields are never read."""
    c = note.content or {}
    kw = value(c, "keywords") or []
    return {
        "id": f"openreview:{note.id}",
        "forum": note.forum,
        "number": getattr(note, "number", None),
        "created": str(getattr(note, "cdate", "") or "")[:13],
        "title": " ".join(str(value(c, "title") or "").split()),
        "abstract": " ".join(str(value(c, "abstract") or "").split()),
        "keywords": kw if isinstance(kw, list) else [kw],
        "tldr": value(c, "TLDR") or value(c, "TL;DR") or "",
        "primary_area": value(c, "primary_area") or "",
        "venue": value(c, "venue") or "",
        "venueid": value(c, "venueid") or "",
        "url": f"https://openreview.net/forum?id={note.forum}",
        "source": "openreview",
    }


def is_robotics(rec: dict) -> bool:
    text = " ".join([rec["title"], rec["abstract"], " ".join(rec["keywords"]), rec["tldr"]])
    return bool(ROBOT_RE.search(text))


def client_from_env():
    import openreview

    user, pw = config.get("OPENREVIEW_USERNAME"), config.get("OPENREVIEW_PASSWORD")
    token = config.get("OPENREVIEW_TOKEN")
    if token:
        return openreview.api.OpenReviewClient(baseurl="https://api2.openreview.net", token=token)
    if not (user and pw):
        sys.exit("set OPENREVIEW_USERNAME and OPENREVIEW_PASSWORD (or OPENREVIEW_TOKEN)")
    return openreview.api.OpenReviewClient(baseurl="https://api2.openreview.net",
                                           username=user, password=pw)


def collect(client, venue: str, submission_name: str, use_all: bool,
            per_term: int) -> dict[str, dict]:
    found: dict[str, dict] = {}
    invitation = f"{venue}/-/{submission_name}"
    if use_all:
        for note in client.get_all_notes(invitation=invitation):
            rec = note_to_record(note)
            if is_robotics(rec):
                found[rec["id"]] = rec
        return found
    for term in TERMS:
        offset = 0
        while offset < per_term:
            notes = client.search_notes(term=term, content="all", group=venue, source="forum",
                                        limit=min(1000, per_term - offset), offset=offset)
            if not notes:
                break
            for note in notes:
                if note.id != note.forum:  # a submission is the root note of its forum
                    continue
                rec = note_to_record(note)
                if rec["title"] and rec["abstract"] and is_robotics(rec):
                    found[rec["id"]] = rec
            offset += len(notes)
        print(f"{term!r}: {len(found)} kept so far", flush=True)
    return found


def selftest() -> int:
    class Note:  # minimal stand-in for an openreview Note
        id, forum, number, cdate = "abc123", "abc123", 7, 1790000000000
        content: ClassVar[dict] = {
            "title": {"value": "Q-chunked flow policies for humanoid manipulation"},
            "abstract": {"value": "We study action chunking with a critic. Robot experiments."},
            "keywords": {"value": ["reinforcement learning", "robotics"]},
            "primary_area": {"value": "applications to robotics"},
            "authors": {"value": ["Anonymous"]},
        }

    rec = note_to_record(Note())
    assert rec["title"].startswith("Q-chunked")
    assert rec["keywords"] == ["reinforcement learning", "robotics"]
    assert "authors" not in rec and is_robotics(rec)
    other = dict(rec, title="Graph transformers for molecules", abstract="Chemistry.",
                 keywords=[], tldr="")
    assert not is_robotics(other)
    print("selftest ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venue", default="ICLR.cc/2027/Conference")
    ap.add_argument("--submission-name", default="Submission")
    ap.add_argument("--out", help="output directory")
    ap.add_argument("--all", action="store_true", help="download every submission, filter locally")
    ap.add_argument("--per-term", type=int, default=3000)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.out:
        ap.error("--out is required")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    found = collect(client_from_env(), args.venue, args.submission_name, args.all, args.per_term)
    path = out / "submissions_robotics.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in found.values()))
    print(f"{len(found)} robotics-related public submissions -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
