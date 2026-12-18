"""Taxonomy of medical and surgical robotics and medical image computing (the MICCAI field).

Groups: A surgical robots (platforms, autonomy, learning, perception, haptics), B surgical data science
(video, workflow, skill), C interventional robots (continuum, catheter, magnetic, micro, needles,
ultrasound), D rehabilitation, assistive and prosthetic robots, E medical image computing (segmentation,
registration, reconstruction, foundation models) and F validation (phantom, ex vivo, in vivo, clinical).

Same contract as ``robotics_taxonomy.py`` (``SUBFIELDS``, ``tag``, ``tag_title``), so it plugs into
``eidothea analyze-sweep --taxonomy medical_robotics``. Regexes are lowercase ASCII, as
``tests/test_taxonomy.py`` enforces; they are a triage aid, not a classifier.
"""

# ruff: noqa: E501  (regex tables read better on one line)

from __future__ import annotations

import re

SUBFIELDS: list[tuple[str, str, str, str]] = [
    # --- A. Surgical robots
    ("surg_platform", "A surgical robots", "Surgical robot platforms (da Vinci, dVRK, laparoscopic, orthopedic)",
     r"surgical robot|robotic surgery|robot-assisted (surgery|laparoscop|surgical)|da vinci|\bdvrk\b|laparoscop|orthopa?edic robot|neurosurgical robot"),
    ("surg_autonomy", "A surgical robots", "Autonomy in surgery: suturing, retraction, task automation, autonomy levels",
     r"autonomous (surg|suturing|retraction|robot)|surgical (task )?automation|levels? of autonomy|suturing|knot[- ]tying|tissue retraction|shared control"),
    ("surg_learning", "A surgical robots", "Learning surgical skills: imitation, RL, simulators (SurRoL, ORBIT-Surgical)",
     r"surrol|orbit-surgical|lapgym|surgical (gym|simulator)|(imitation|reinforcement) learning.{0,60}surg|surg.{0,60}(imitation|reinforcement) learning"),
    ("surg_perception", "A surgical robots", "Surgical scene perception: instruments, depth, 3D reconstruction",
     r"instrument (tracking|segmentation|pose)|tool (tracking|segmentation|pose)|endoscopic (depth|reconstruction|video|scene)|stereo endoscop|tissue tracking|deformable tissue reconstruction"),
    ("surg_haptics", "A surgical robots", "Haptics, force sensing and teleoperation",
     r"haptic|force feedback|force sensing|telesurg|teleoperat|master-slave|leader-follower"),
    # --- B. Surgical data science
    ("surg_workflow", "B surgical data science", "Surgical video, phase and workflow recognition",
     r"surgical (video|workflow|phase|scene graph|action)|phase recognition|action triplet|cholec80|cholect|operating room"),
    ("surg_skill", "B surgical data science", "Surgical skill assessment and gestures",
     r"skill assessment|surgical skill|surgical gesture|jigsaws|surgical training|surgeon (performance|expertise)"),
    # --- C. Interventional robots
    ("continuum", "C interventional robots", "Continuum and concentric-tube robots",
     r"continuum robot|concentric[- ]tube|tendon[- ]driven|flexible (robot|manipulator|endoscop)|snake robot"),
    ("catheter", "C interventional robots", "Catheter and endovascular robots",
     r"catheter|endovascular|vascular intervention|guidewire|cardiac ablation|percutaneous coronary"),
    ("magnetic_micro", "C interventional robots", "Magnetic actuation, microrobots, capsule endoscopy",
     r"magnetic(ally)? (actuat|steer|navigat|guid|manipulat)|microrobot|micro-robot|nanorobot|capsule endoscop"),
    ("needle", "C interventional robots", "Needle steering, insertion, biopsy, brachytherapy",
     r"needle (steering|insertion|guidance|placement)|steerable needle|biopsy|brachytherapy|percutaneous"),
    ("ultrasound_robot", "C interventional robots", "Robotic ultrasound",
     r"robotic ultrasound|ultrasound robot|autonomous ultrasound|robot-assisted ultrasound|(ultrasound|sonograph).{0,40}robot|robot.{0,40}(ultrasound|sonograph)"),
    ("image_guided", "C interventional robots", "Image-guided intervention and surgical navigation, AR",
     r"image-guided|surgical navigation|intraoperative (imaging|registration|navigation|guidance)|augmented reality.{0,40}surg|surg.{0,40}augmented reality"),
    # --- D. Rehabilitation, assistive, prosthetics
    ("exoskeleton", "D rehabilitation and assistive", "Exoskeletons and rehabilitation robots",
     r"exoskeleton|rehabilitation robot|robotic rehabilitation|gait (rehabilitation|training)|wearable robot|exosuit"),
    ("prosthetics", "D rehabilitation and assistive", "Prosthetics and myoelectric control",
     r"prosthes|prosthetic|myoelectric|\bemg\b|electromyograph|osseointegrat"),
    ("assistive", "D rehabilitation and assistive", "Assistive and care robots",
     r"assistive robot|robotic wheelchair|feeding (assist|robot)|caregiving|nursing robot|elderly care|robot-assisted (feeding|dressing|bathing)"),
    # --- E. Medical image computing
    ("med_seg", "E medical image computing", "Medical image segmentation",
     r"medical image segmentation|(organ|tumou?r|lesion|vessel|polyp) segmentation|nnu-?net|medsam|segment anything.{0,40}medical"),
    ("med_reg", "E medical image computing", "Registration and reconstruction (CT, MRI, 2D/3D)",
     r"(image|deformable|2d/3d|multimodal) registration|mri reconstruction|ct reconstruction|sparse-view ct|low-dose ct|accelerated mri"),
    ("med_fm", "E medical image computing", "Medical foundation and vision-language models, report generation",
     r"medical foundation model|(medical|clinical|radiology|pathology).{0,40}(foundation model|vision-language|language model)|report generation|medical vqa|med-?(clip|palm|flamingo)"),
    ("med_modalities", "E medical image computing", "Imaging modalities (CT, MRI, endoscopy, histopathology, X-ray)",
     r"\bct\b|computed tomography|\bmri\b|magnetic resonance|endoscop|histopatholog|whole[- ]slide|x-ray|radiograph|\boct\b|fundus"),
    # --- F. Validation
    ("validation", "F validation", "Phantom, ex vivo, in vivo, cadaver and clinical validation",
     r"phantom|ex vivo|ex-vivo|in vivo|in-vivo|cadaver|porcine|clinical (trial|study|evaluation|validation)|patients?\b"),
]

GROUPS: dict[str, tuple[str, ...]] = {}
for _i, _g, _l, _rx in SUBFIELDS:
    GROUPS.setdefault(_g, ())
    GROUPS[_g] += (_i,)

_COMPILED = [(i, g, lab, re.compile(rx)) for i, g, lab, rx in SUBFIELDS]


def tag(title: str, abstract: str) -> list[str]:
    text = f"{title} {abstract}".lower()
    return [i for i, _g, _l, rx in _COMPILED if rx.search(text)]


def tag_title(title: str) -> set[str]:
    """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
    return {i for i, _g, _l, rx in _COMPILED if rx.search(title.lower())}
