"""Medical and surgical robotics, and the medical image computing behind them (the MICCAI field).

Probes for ``eidothea discover --set medical_robotics`` or ``scan-arxiv-recent --set medical_robotics``.
They follow surgical robots (laparoscopic, da Vinci and dVRK, autonomy levels), learning for surgical robots
(imitation and RL in SurRoL, ORBIT-Surgical and similar simulators), surgical video, phase and skill analysis,
image-guided intervention and navigation, continuum, catheter, magnetic and micro robots, needle steering,
robotic ultrasound, rehabilitation, assistive and prosthetic robotics, medical image segmentation and
registration, and medical foundation models. Venues worth scanning alongside: ``miccai-2025``,
``miccai-2024``, ``tmrb-2025``, ``ijcars-2025`` and ``media-2025`` (``eidothea venues list``).
"""

# ruff: noqa: E501  (query tables read better on one line)

_ROBOT = '(abs:robot* OR abs:"robot-assisted" OR abs:manipulator*)'

# Proceedings and journals ``eidothea build medical_robotics`` scans completely (``eidothea venues list``).
VENUES = ("miccai-2025", "miccai-2024", "tmrb-2025", "ijcars-2025", "media-2025")

PROBES: dict[str, str] = {
    # surgical robots
    "surgical_robot_autonomy": '((abs:"surgical robot*" OR abs:"robotic surgery" OR abs:"robot-assisted surgery" OR abs:"robotic surgical") AND (abs:autonom* OR abs:"shared control" OR abs:automat* OR abs:"task automation"))',
    "surgical_robot_learning": '((abs:"surgical robot*" OR abs:"robotic surgery" OR abs:dVRK OR abs:"da Vinci" OR abs:SurRoL OR abs:"ORBIT-Surgical" OR abs:"surgical task*") AND (abs:"imitation learning" OR abs:"reinforcement learning" OR abs:"policy learning" OR abs:"learning from demonstration" OR abs:"diffusion policy" OR abs:"vision-language-action"))',
    "surgical_robot_perception": '((abs:"surgical robot*" OR abs:"robotic surgery" OR abs:dVRK OR abs:"da Vinci" OR abs:endoscop* OR abs:laparoscop*) AND (abs:"instrument tracking" OR abs:"tool tracking" OR abs:"pose estimation" OR abs:"depth estimation" OR abs:"3D reconstruction" OR abs:"tissue tracking" OR abs:"Gaussian splatting" OR abs:NeRF))',
    "surgical_haptics_teleoperation": '((abs:"surgical robot*" OR abs:"robotic surgery" OR abs:"minimally invasive" OR abs:telesurg*) AND (abs:haptic* OR abs:"force feedback" OR abs:"force sensing" OR abs:teleoperat* OR abs:"master-slave" OR abs:latency))',
    # surgical data science
    "surgical_video_phase_workflow": '((abs:"surgical video*" OR abs:"surgical workflow" OR abs:"surgical phase*" OR abs:"surgical scene" OR abs:"operating room") AND (abs:recognition OR abs:segmentation OR abs:anticipation OR abs:"scene graph" OR abs:"action triplet*" OR abs:CholecT*))',
    "surgical_skill_assessment": '((abs:"surgical skill*" OR abs:"skill assessment" OR abs:JIGSAWS OR abs:"surgical gesture*" OR abs:"surgical training") AND (abs:assess* OR abs:recognition OR abs:evaluation OR abs:kinematic*))',
    # interventions
    "image_guided_intervention_navigation": '((abs:"image-guided" OR abs:"surgical navigation" OR abs:intraoperative OR abs:"augmented reality") AND (abs:surg* OR abs:intervention* OR abs:registration OR abs:tracking))',
    "continuum_catheter_magnetic_robots": '((abs:"continuum robot*" OR abs:"concentric tube*" OR abs:catheter* OR abs:"magnetic actuation" OR abs:"magnetically actuated" OR abs:"soft robot*" OR abs:microrobot* OR abs:"capsule endoscop*" OR abs:"flexible endoscop*") AND (abs:medical OR abs:surg* OR abs:intervention* OR abs:vascular OR abs:endovascular OR abs:control OR abs:navigation))',
    "needle_steering_insertion": '((abs:"needle steering" OR abs:"needle insertion" OR abs:"steerable needle*" OR abs:biopsy OR abs:brachytherapy OR abs:"percutaneous") AND (abs:robot* OR abs:planning OR abs:control OR abs:guidance))',
    "robotic_ultrasound": f'((abs:ultrasound OR abs:sonograph* OR abs:echocardiograph*) AND {_ROBOT} AND (abs:scanning OR abs:probe OR abs:autonom* OR abs:servo* OR abs:"force control" OR abs:imaging))',
    # rehabilitation and assistive
    "rehabilitation_exoskeleton_robots": '((abs:exoskeleton* OR abs:"rehabilitation robot*" OR abs:"robotic rehabilitation" OR abs:"gait rehabilitation" OR abs:"upper-limb rehabilitation" OR abs:"wearable robot*") AND (abs:control OR abs:patient* OR abs:stroke OR abs:assist* OR abs:"human-in-the-loop"))',
    "prosthetics_assistive_robotics": '((abs:prosthes* OR abs:prosthetic* OR abs:"assistive robot*" OR abs:"robotic wheelchair*" OR abs:"feeding robot*" OR abs:"caregiving robot*" OR abs:"nursing robot*") AND (abs:control OR abs:EMG OR abs:myoelectric OR abs:intent* OR abs:user* OR abs:patient*))',
    # medical image computing
    "medical_image_segmentation": '((abs:"medical image segmentation" OR abs:"organ segmentation" OR abs:"tumor segmentation" OR abs:"lesion segmentation" OR abs:nnU-Net OR (abs:segmentation AND (abs:CT OR abs:MRI OR abs:radiolog*))) AND (abs:deep OR abs:network* OR abs:transformer* OR abs:foundation OR abs:"semi-supervised" OR abs:SAM))',
    "medical_image_registration_reconstruction": '((abs:"medical image registration" OR abs:"deformable registration" OR abs:"image registration" OR abs:"MRI reconstruction" OR abs:"CT reconstruction" OR abs:"2D/3D registration") AND (abs:medical OR abs:clinical OR abs:patient* OR abs:MRI OR abs:CT OR abs:surg*))',
    "medical_foundation_models": '((abs:"medical foundation model*" OR abs:"foundation model*" OR abs:"vision-language" OR abs:"large language model*" OR abs:"multimodal large language") AND (abs:medical OR abs:radiolog* OR abs:patholog* OR abs:surg* OR abs:"medical imaging" OR abs:"clinical imaging"))',
    "medical_robot_simulation_digital_twin": '((abs:simulat* OR abs:"digital twin*" OR abs:"soft tissue model*" OR abs:"deformable tissue" OR abs:"tissue deformation") AND (abs:surg* OR abs:"medical robot*" OR abs:intervention*) AND (abs:robot* OR abs:learning OR abs:"real-time"))',
}

GROUPS: dict[str, tuple[str, ...]] = {
    "surgical robots": ("surgical_robot_autonomy", "surgical_robot_learning", "surgical_robot_perception",
                        "surgical_haptics_teleoperation"),
    "surgical data science": ("surgical_video_phase_workflow", "surgical_skill_assessment"),
    "interventions": ("image_guided_intervention_navigation", "continuum_catheter_magnetic_robots",
                      "needle_steering_insertion", "robotic_ultrasound"),
    "rehabilitation and assistive": ("rehabilitation_exoskeleton_robots", "prosthetics_assistive_robotics"),
    "medical image computing": ("medical_image_segmentation", "medical_image_registration_reconstruction",
                                "medical_foundation_models", "medical_robot_simulation_digital_twin"),
}

# Reading-priority score for ``build-catalog``: (regex over lowercased title + abstract, weight, theme).
THEMES = [
    ('surgical robot|robotic surgery|robot-assisted surg|dvrk|da vinci|surrol|orbit-surgical', 3, 'surgical'),
    ('autonom|shared control|task automation|suturing|knot tying|tissue retraction|needle (pick|hand)', 3, 'autonomy'),
    ('imitation learning|reinforcement learning|diffusion polic|vision-language-action|learning from demonstration', 2, 'learning'),
    ('continuum|concentric tube|catheter|magnetic(ally)? actuat|microrobot|endovascular', 2, 'continuum'),
    ('ultrasound|sonograph', 2, 'ultrasound'),
    ('exoskeleton|rehabilitation|prosthe|assistive|wearable robot', 2, 'rehab'),
    ('surgical (video|workflow|phase|scene)|skill assessment|gesture recognition|jigsaws|cholec', 2, 'sds'),
    ('segmentation|registration|reconstruction', 1, 'mic'),
    ('foundation model|vision-language|large language model|\\bllm', 1, 'fm'),
    ('in vivo|ex vivo|cadaver|clinical (trial|study|evaluation)|phantom', 1, 'validated'),
]

TRENDS = {
    'surgical autonomy': 'autonom|task automation|shared control',
    'learning for surgical robots': 'imitation learning|reinforcement learning|diffusion polic|vision-language-action',
    'foundation models / VLMs': 'foundation model|vision-language|large language model|\\bllm',
    'Gaussian splatting / NeRF reconstruction': 'gaussian splat|nerf|neural radiance',
    'continuum / magnetic / micro robots': 'continuum|concentric tube|catheter|magnetic|microrobot',
    'robotic ultrasound': 'ultrasound',
    'rehabilitation / exoskeletons': 'exoskeleton|rehabilitation',
    'surgical video understanding': 'surgical (video|workflow|phase|scene)|cholec',
}
