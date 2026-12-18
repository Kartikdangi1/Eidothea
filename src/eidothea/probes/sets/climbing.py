"""Climbing robots: many-legged crawlers, wall climbers, steep terrain, dynamic climbing, minimal actuation.

Topic probes for ``eidothea scan-arxiv-topics --set climbing``. Probe names carry their group:

* ``spider_``  many-legged (hexapod, octopod, spider-inspired) walking robots;
* ``wall_``    legged and legless wall climbers and how they stick (magnet, suction, dry adhesive, microspine);
* ``steep_``   climbing without special adhesion: goat- and ibex-style steep terrain, force control at the foot;
* ``jump_``    dynamic climbing and leaping (bounding up a wall, perching, spined grippers);
* ``arch_``    fewer actuators than joints: underactuated, tendon- or linkage-coupled legs, one motor per leg.

"Spider" also matches text-to-SQL (the Spider benchmark) and graph theory (spider trees): expect noise
in ``spider_climb`` and read titles before trusting a count.
"""

PROBES: dict[str, str] = {
    # --- many-legged crawlers
    "spider_robot": '(abs:"spider robot" OR abs:"spider-inspired" OR abs:"spider-like" OR abs:hexapod OR abs:octopod OR abs:"eight-legged" OR abs:"eight legs" OR abs:"six-legged" OR abs:arachnid) AND (abs:robot* OR abs:locomotion)',
    "spider_climb": '(abs:spider OR abs:hexapod OR abs:"multi-legged" OR abs:"six-legged" OR abs:"eight-legged") AND (abs:climb* OR abs:"wall" OR abs:"ceiling" OR abs:"vertical")',
    # --- wall climbers
    "wall_climb_legged": '(abs:"wall-climbing" OR abs:"wall climbing" OR abs:"climbing robot" OR abs:"vertical surface" OR abs:"vertical wall") AND (abs:legged OR abs:legs OR abs:hexapod OR abs:gecko OR abs:insect OR abs:spider OR abs:crawling)',
    "wall_adhesion": '(abs:"wall-climbing" OR abs:"wall climbing" OR abs:"vertical climbing") AND (abs:adhesion OR abs:"suction" OR abs:microspine OR abs:"dry adhesive" OR abs:gecko OR abs:"electroadhesion" OR abs:"magnetic") AND abs:robot*',
    "wall_multimodal": '(abs:"multi-modal adhesion" OR abs:"multimodal adhesion" OR abs:"switchable adhesion" OR abs:"adaptive adhesion" OR abs:"arbitrary surfaces" OR abs:"diverse surfaces" OR abs:"various surfaces") AND (abs:climb* OR abs:adhesion) AND abs:robot*',
    # --- steep terrain without adhesion (goat, ibex, rock climbing)
    "steep_goat": '(abs:goat OR abs:ibex OR abs:chamois OR abs:"mountain goat" OR abs:"steep slope" OR abs:"steep terrain" OR abs:"steep incline" OR abs:"rock climbing") AND (abs:robot* OR abs:legged OR abs:quadruped OR abs:locomotion)',
    "steep_foot_force": '(abs:"contact force" OR abs:"friction cone" OR abs:"force control" OR abs:"foot force" OR abs:"grasp") AND (abs:climb* OR abs:"steep" OR abs:"vertical" OR abs:"incline") AND (abs:legged OR abs:quadruped OR abs:hexapod OR abs:"limbed")',
    # --- dynamic climbing / leaping
    "jump_climb": '(abs:"jump-climbing" OR abs:"leaping" OR abs:"perching" OR abs:"bounding" OR abs:"dynamic climbing" OR abs:"vertical jump") AND (abs:climb* OR abs:wall OR abs:vertical) AND abs:robot*',
    "jump_spined_gripper": '(abs:microspine OR abs:"spined gripper" OR abs:"spine gripper" OR abs:"claw" OR abs:"hook") AND (abs:climb* OR abs:perch*) AND abs:robot*',
    # --- actuator architecture: fewer motors than joints
    "arch_underactuated": '(abs:underactuated OR abs:"under-actuated" OR abs:"tendon-coupled" OR abs:"coupled joints" OR abs:"tendon-driven leg" OR abs:"linkage-driven leg" OR abs:"synergy" OR abs:"differential mechanism") AND (abs:legged OR abs:hexapod OR abs:"multi-legged" OR abs:"robot leg" OR abs:climbing)',
    "arch_min_actuation": '(abs:"one motor per leg" OR abs:"single actuator per leg" OR abs:"minimal actuation" OR abs:"fewer actuators" OR abs:"reduced actuation" OR abs:RHex OR abs:"whegs" OR abs:"one actuator") AND (abs:legged OR abs:hexapod OR abs:"six-legged" OR abs:"multi-legged" OR abs:locomotion) AND abs:robot*',
}

GROUPS: dict[str, tuple[str, ...]] = {
    'many-legged crawlers': (
        'spider_robot',
        'spider_climb',
    ),
    'wall climbers': (
        'wall_climb_legged',
        'wall_adhesion',
        'wall_multimodal',
    ),
    'steep terrain without adhesion (goat, ibex, rock climbing)': (
        'steep_goat',
        'steep_foot_force',
    ),
    'dynamic climbing / leaping': (
        'jump_climb',
        'jump_spined_gripper',
    ),
    'actuator architecture: fewer motors than joints': (
        'arch_underactuated',
        'arch_min_actuation',
    ),
}
