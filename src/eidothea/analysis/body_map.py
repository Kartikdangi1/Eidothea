"""Tag papers by the *body system* they concern, rank them inside each system, write short tables.

    eidothea body-map --out data/maps/body \
        --corpus robotics=data/sweeps/robotics/abstracts.jsonl.gz \
        --corpus arxiv_neuro=data/sweeps/neuro/abstracts.jsonl.gz \
        --corpus biorxiv=data/sweeps/biorxiv_neuro/abstracts.jsonl.gz

A second taxonomy over saved corpora (``abstracts.jsonl.gz`` from ``analyze-sweep``), each given a
label: ``robotics`` for a robotics corpus, any other label for neuroscience (``biorxiv`` also skips
the journal-reference bonus, since every bioRxiv record has a DOI). Where ``neuro_taxonomy.py`` and ``robotics_taxonomy.py`` count the fields, this one asks "which
part of the body does this paper's mechanism belong to", so each human system can be set beside its robot
counterpart. Ranking is from the abstract only: a transparent score, a
reading priority and not a quality judgement. The short summary column is the sentence of the abstract that
carries a result, picked by cue words.
"""

# ruff: noqa: E501  (regex tables read better on one line)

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

from eidothea import dates

RECENT = dates.months_ago(6)  # papers from the last six months get a small reading-priority bonus
SOURCES: dict[str, Path] = {}  # label -> abstracts.jsonl.gz, from --corpus

# (id, human part, robot counterpart, regex over title + abstract)
SYSTEMS: list[tuple[str, str, str, str]] = [
    ("eye", "Eye and retina (photoreceptors, ganglion cells, fovea, saccades)", "Camera and image front end",
     r"\bretina|retinal|photoreceptor|ganglion cell|\bfovea|foveat|center[- ]surround|centre[- ]surround|lateral geniculate|\blgn\b|efficient coding|\bsaccad|eye movement|active vision|event[- ]based (camera|vision)|event camera|dynamic vision sensor|log[- ]polar|visual (cortex|pathway)|\bv1\b|receptive field"),
    ("ear", "Ear and cochlea", "Microphone array and audio front end",
     r"cochlea|auditory nerve|hair cell|auditory (cortex|pathway|system)|sound localiz|binaural|spectrotemporal|tonotop"),
    ("skin", "Skin and touch (mechanoreceptors)", "Tactile sensors and force-torque sensing",
     r"tactile|mechanoreceptor|somatosens|haptic|electronic skin|\be-skin|touch sens|slip detection|texture (recognition|perception)"),
    ("proprio", "Proprioception and balance (muscle spindle, Golgi organ, vestibular)", "Encoders, IMU, joint torque sensing",
     r"proprioce|muscle spindle|golgi|vestibular|kinesthe|efference copy|corollary discharge|body schema|sensory prediction|state estimation.{0,40}(body|limb)|forward model"),
    ("spinal", "Spinal cord (reflexes, central pattern generators)", "Low-level real-time controller, reflex layer",
     r"spinal cord|central pattern generator|\bcpg\b|\breflex|locomotor (circuit|network)|motor ?neuron|spinal (circuit|interneuron)"),
    ("muscle", "Muscle, tendon and joint (elastic, redundant, compliant)", "Actuators, gearboxes, series elasticity",
     r"musculoskeletal|muscle (model|synerg|activation|force|actuator|fatigue)|tendon|series elastic|variable stiffness|compliant (actuator|joint)|co-?contraction|muscle synerg|artificial muscle|myoelectric|exoskeleton|biomechanic|joint stiffness|impedance control|soft actuator|pneumatic muscle"),
    ("cerebellum", "Cerebellum (fast error-driven internal models)", "Residual controller, learned dynamics and feedforward model",
     r"cerebell|purkinje|granule cell|climbing fib|mossy fib|internal model|feedforward (control|model)"),
    ("basal", "Basal ganglia and dopamine (action selection, reward)", "Policy selection, reward and value learning",
     r"basal ganglia|striatum|striatal|dopamin|reward prediction error|action selection|habit(ual)?|actor[- ]critic.{0,40}(brain|neural)"),
    ("motor_cortex", "Motor cortex (movement planning and generation)", "High-level policy, trajectory generation",
     r"motor cortex|premotor|motor (planning|preparation|primitive|command)|neural population dynamics|neural manifold|movement generation|reach(ing)? (task|movement)"),
    ("cortex_pred", "Cortical hierarchy (predictive coding, inference)", "World model and perception stack",
     r"predictive coding|predictive processing|free[- ]energy|active inference|cortical hierarchy|prediction error|top[- ]down.{0,30}(feedback|modulation)|canonical microcircuit|hierarchical (inference|generative)"),
    ("attention", "Thalamus and attention (gating what gets processed)", "Attention, saliency, sensor gating",
     r"thalam|pulvinar|selective attention|attention(al)? (gating|control|mechanism)|saliency|salience|top[- ]down attention"),
    ("memory", "Hippocampus and memory (maps, replay, consolidation)", "Replay buffer, maps, episodic memory",
     r"hippocamp|place cell|grid cell|cognitive map|memory replay|sleep replay|consolidation|episodic memory|complementary learning|engram"),
    ("neuron", "Neuron, dendrite and synapse (the computing unit)", "Network layer, activation, precision",
     r"dendrit|synaptic (transmission|plasticity|weight)|spiking neuron|axon|myelin|ion channel|neuron model|biophysical|integrate[- ]and[- ]fire|sparse (coding|activity|firing)|event[- ]driven"),
    ("wiring", "Wiring and metabolism (connectome, energy budget)", "Compute budget, bandwidth, power",
     r"connectome|wiring (cost|diagram|economy)|metabolic (cost|constraint|energy|efficiency)|energy[- ]efficien|energy budget|small[- ]world|conduction delay|rate[- ]distortion|information bottleneck|neuromorphic"),
    ("plasticity", "Neuromodulation and plasticity (learning on the fly)", "Online adaptation, continual learning",
     r"neuromodulat|\bstdp\b|hebbian|three-factor|metaplasticity|critical period|continual learning|catastrophic forgetting|plasticity loss|dormant neuron|test-time (adaptation|training)"),
    ("prefrontal", "Prefrontal cortex (working memory, control, planning)", "Planner, task decomposition, language model",
     r"prefrontal|working memory|executive (function|control)|cognitive control|metacognit|task switching|model-based planning"),
    ("embodied", "Whole-body embodiment (body and brain co-designed)", "Morphology and controller co-design",
     r"embodiment|morphological computation|neurorobot|bio[- ]?inspired|biomimetic|neuromechanic|sensorimotor (loop|contingenc)|brain[- ]body"),
]

CUES = re.compile(r"\b(we (show|find|found|demonstrate|report|propose|introduce)|results? (show|indicate|suggest|reveal)|outperform|reduc\w+|improv\w+|achiev\w+|faster|fewer|less|efficien\w+|robust\w*)\b", re.I)
NUMBER = re.compile(r"\d+(\.\d+)?\s?(%|x\b|×|fold|times|orders? of magnitude|ms\b|hz\b)", re.I)
TRANSFER_NEURO = re.compile(r"\b(model|network|algorithm|controller|robot|agent|reinforcement|deep learning|neural network|architecture|artificial|machine learning|policy|simulation)\b", re.I)
TRANSFER_ROBOT = re.compile(r"\b(bio[- ]?inspired|biolog\w+|human|animal|brain|neuro\w*|muscle|retina|cortex|cerebell|reflex|biomimetic)\b", re.I)


CLINICAL = re.compile(r"\b(patients?|clinical|therap\w+|disease|disorder|diagnos\w+|drug|stimulation|prosthe\w+|surgery|sleep stage|seizure|tumou?r|lesion|deficit|symptom|mice with|retinitis|degeneration)\b", re.I)
EFFICIENCY = re.compile(r"\b(encod\w+|compress\w+|efficien\w+|sparse|sparsity|bandwidth|latency|energy|power|redundan\w+|bottleneck|coding|budget|low-?cost|fewer|real-?time)\b", re.I)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if len(s.strip()) > 25]


def tldr(abstract: str) -> str:
    sents = sentences(abstract)
    if not sents:
        return abstract[:200]
    pick = next((s for s in sents[1:] if NUMBER.search(s)), None) or next(
        (s for s in sents[1:] if CUES.search(s)), None) or sents[-1]
    return pick[:230]


def score(rec: dict, source: str, hits: int, title_hit: bool) -> float:
    text = rec["abstract"]
    s = 1.0 * min(hits, 3) + (2.0 if title_hit else 0.0)
    s += 2.0 if NUMBER.search(text) else 0.0
    s += 1.0 if CUES.search(text) else 0.0
    s += 2.0 if (TRANSFER_ROBOT if source == "robotics" else TRANSFER_NEURO).search(text) else 0.0
    s += 2.0 if EFFICIENCY.search(text) else 0.0
    s -= 4.0 if CLINICAL.search(text) else 0.0
    code = rec.get("code")
    s += 1.0 if code and code not in ("[]", []) else 0.0
    s += 1.0 if (rec.get("journal_ref") or rec.get("doi")) and source != "biorxiv" else 0.0
    s += 0.5 if str(rec.get("month", "")) >= RECENT else 0.0
    return s


# every SYSTEMS pattern is lowercase ASCII, so the text is lowercased once and matched without re.I
# (the slow path): tagging is ~95% of the run time
_RX = [(sid, re.compile(r)) for sid, _, _, r in SYSTEMS]


def _tag_chunk(source: str, lines: list[str]) -> tuple[str, int, dict[str, int], dict[str, list]]:
    n = 0
    counts: Counter = Counter()
    best: dict[str, list] = defaultdict(list)
    for line in lines:
        rec = json.loads(line)
        title, abstract = rec.get("title", ""), rec.get("abstract", "")
        if not abstract:
            continue
        n += 1
        blob = f"{title}. {abstract}".lower()
        title_low = title.lower()
        for sid, pat in _RX:
            # only min(hits, 3) is ever used, so stop counting at 3
            hits = sum(1 for _ in islice(pat.finditer(blob), 3))
            title_hit = bool(pat.search(title_low))
            if not hits or (hits < 2 and not title_hit):
                continue  # one passing mention in the abstract is not about the system
            counts[sid] += 1
            sc = score(rec, source, hits, title_hit)
            best[sid].append((sc, rec["id"], rec.get("month", ""), title, abstract))
    return source, n, dict(counts), dict(best)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--corpus", action="append", required=True, metavar="LABEL=PATH",
                    help="abstracts.jsonl.gz to tag, with a label (robotics, arxiv_neuro, biorxiv, ...); repeatable")
    ap.add_argument("--top", type=int, default=25)
    args = ap.parse_args()
    for spec in args.corpus:
        label, sep, path = spec.partition("=")
        if not sep:
            ap.error(f"--corpus needs LABEL=PATH, got {spec!r}")
        SOURCES[label] = Path(path)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    counts: dict[str, Counter] = defaultdict(Counter)
    best: dict[tuple[str, str], list] = defaultdict(list)
    totals: Counter = Counter()
    # records are independent, so tag ordered chunks in a process pool; merging the results in chunk
    # order keeps every `best` list in file order, which the stable sort below depends on for ties
    jobs = []
    for source, path in SOURCES.items():
        with gzip.open(path, "rt") as f:
            lines = f.readlines()
        step = max(1, -(-len(lines) // (4 * (os.cpu_count() or 1))))
        jobs += [(source, lines[i : i + step]) for i in range(0, len(lines), step)]
    with ProcessPoolExecutor() as pool:
        for source, n, chunk_counts, chunk_best in pool.map(_tag_chunk, [j[0] for j in jobs], [j[1] for j in jobs]):
            totals[source] += n
            for sid, n_tagged in chunk_counts.items():
                counts[sid][source] += n_tagged
            for sid, entries in chunk_best.items():
                best[(sid, source)].extend(entries)
    rows, md = [], ["# Papers by body system (generated by eidothea body-map)\n",
                    "Counts are keyword tags on title + abstract; a paper can carry several systems.\n",
                    "| system | arXiv neuro | bioRxiv | robotics |", "|---|---:|---:|---:|"]
    for sid, human, _robot, _ in SYSTEMS:
        c = counts[sid]
        md.append(f"| {human.split(' (')[0]} | {c['arxiv_neuro']} | {c['biorxiv']} | {c['robotics']} |")
    for sid, human, robot, _ in SYSTEMS:
        md.append(f"\n## {human}  ↔  {robot}\n")
        for source in SOURCES:
            top = sorted(best[(sid, source)], key=lambda t: -t[0])[: args.top]
            md.append(f"**{source}** ({counts[sid][source]} tagged), top by score:\n")
            for sc, pid, month, title, abstract in top[:8]:
                md.append(f"- `{pid}` ({month}, {sc:.1f}) {title}. *{tldr(abstract)}*")
            md.append("")
            for sc, pid, month, title, abstract in top:
                rows.append("\t".join([sid, source, pid, month, f"{sc:.1f}", title.replace("\t", " "),
                                       tldr(abstract).replace("\t", " ")]))
    (out / "ranked.tsv").write_text("system\tsource\tid\tmonth\tscore\ttitle\tsummary\n" + "\n".join(rows) + "\n")
    # abstracts contain TeX; a plain Markdown viewer shows it raw, so write it as Unicode text
    from eidothea.report import tex_to_unicode_md as tex

    (out / "body_tables.md").write_text("\n".join(tex.convert("\n".join(md).split("\n"))) + "\n")
    (out / "counts.json").write_text(json.dumps({"totals": totals, **{k: v for k, v in counts.items()}}, indent=1))
    print("totals", dict(totals))
    for sid, *_ in SYSTEMS:
        print(f"{sid:13s}", dict(counts[sid]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
