"""The research areas behind an AI simulated patient for medical education.

Topic probes for ``eidothea scan-arxiv-topics --set virtual_patient`` (``--from 2023-01`` covers the
LLM era). Groups follow the parts of a voice-first virtual patient: patient engine (selective
disclosure, persona consistency, memory), voice and turn-taking, embodiment and affect, feedback and
assessment, evaluation and robustness, learning and adaptation, clinical content. ``LLM`` is a
ready-made clause. The ``virtual_patient`` taxonomy tags the merged papers.
"""

LLM = '(abs:LLM OR abs:"language model" OR abs:GPT)'

PROBES: dict[str, str] = {
    # --- A. patient engine
    "sim_patient": f'(abs:"simulated patient" OR abs:"standardized patient" OR abs:"virtual patient" OR abs:"patient simulator" OR abs:"patient simulation" OR abs:"patient agent") AND {LLM}',
    "med_education": f'(abs:"medical education" OR abs:"medical students" OR abs:OSCE OR abs:"history taking" OR abs:"history-taking" OR abs:"clinical skills") AND ({LLM} OR abs:"conversational agent" OR abs:chatbot)',
    "doctor_agents": f'(abs:"diagnostic dialogue" OR abs:"medical dialogue" OR abs:"doctor agent" OR abs:"clinical conversation" OR abs:AMIE) AND {LLM}',
    "disclosure": '(abs:"selective disclosure" OR abs:conceal OR abs:concealment OR abs:withhold OR abs:withholding OR abs:"hidden information" OR abs:nondisclosure) AND (abs:dialogue OR abs:conversation OR abs:"language model" OR abs:agent)',
    "privacy_leak": f'(abs:"contextual integrity" OR abs:"information leakage" OR abs:"privacy leakage" OR abs:secret) AND {LLM} AND (abs:agent OR abs:dialogue OR abs:conversation)',
    "persona_consistency": f'(abs:"persona consistency" OR abs:"character consistency" OR abs:"role-play" OR abs:roleplay OR abs:"role-playing") AND (abs:consistency OR abs:consistent OR abs:contradiction) AND {LLM}',
    "personality": f'(abs:"Big Five" OR abs:"personality traits" OR abs:"personality simulation" OR abs:psychometric) AND {LLM} AND (abs:persona OR abs:simulation OR abs:agent)',
    "sycophancy": f'(abs:sycophancy OR abs:sycophantic OR abs:"false premise" OR abs:"false presupposition") AND {LLM}',
    "dialogue_hallucination": '(abs:hallucination OR abs:"factual consistency" OR abs:"self-contradiction" OR abs:contradiction) AND (abs:dialogue OR abs:"multi-turn" OR abs:conversation) AND (abs:grounded OR abs:memory OR abs:persona OR abs:knowledge)',
    "long_memory": f'(abs:"long-term memory" OR abs:"conversational memory" OR abs:"memory bank" OR abs:"long-term conversation") AND (abs:agent OR abs:dialogue OR abs:chatbot) AND {LLM}',
    "generative_agents": f'(abs:"generative agents" OR abs:"believable agents" OR abs:"human behavior simulation" OR abs:"simulating human" OR abs:"human simulacra") AND {LLM}',
    # --- B. voice and turn-taking
    "full_duplex": '(abs:"full-duplex" OR abs:"full duplex" OR abs:"speech-to-speech" OR abs:"spoken dialogue model" OR abs:"spoken language model") AND (abs:latency OR abs:"real-time" OR abs:streaming OR abs:dialogue)',
    "turn_taking": '(abs:"turn-taking" OR abs:"turn taking" OR abs:"end-of-turn" OR abs:"barge-in" OR abs:backchannel OR abs:backchannels OR abs:"voice activity projection")',
    "disfluency_asr": '(abs:disfluency OR abs:disfluent OR abs:disfluencies OR abs:"filled pause" OR abs:"medical speech recognition" OR abs:"clinical speech recognition" OR abs:"medical ASR") AND (abs:speech OR abs:ASR)',
    "emotional_tts": '(abs:"emotional speech synthesis" OR abs:"emotional TTS" OR abs:"expressive speech synthesis" OR abs:"expressive TTS" OR abs:"prosody control" OR abs:"emotion-controllable" OR abs:"emotional text-to-speech")',
    # --- C. embodiment and affect
    "talking_avatar": '(abs:"talking head" OR abs:"listening head" OR abs:"listener head" OR abs:"embodied conversational agent" OR abs:"dyadic conversation" OR abs:"facial expression generation") AND (abs:conversation OR abs:speech OR abs:listener OR abs:audio)',
    "nonverbal_affect": '(abs:"facial expression" OR abs:"nonverbal behavior" OR abs:"nonverbal behaviour" OR abs:"emotion recognition" OR abs:gaze) AND (abs:empathy OR abs:"clinical communication" OR abs:"medical education" OR abs:"doctor-patient" OR abs:"patient-provider")',
    # --- D. feedback and assessment
    "comm_feedback": f'(abs:empathy OR abs:"communication skills" OR abs:"patient-centered" OR abs:"patient-centred" OR abs:"bedside manner") AND (abs:assessment OR abs:feedback OR abs:scoring OR abs:evaluation) AND ({LLM} OR abs:automatic OR abs:automated)',
    "history_extraction": '(abs:"clinical note generation" OR abs:"ambient scribe" OR abs:"medical scribe" OR abs:"doctor-patient conversation" OR abs:"doctor-patient conversations" OR abs:"history of present illness") AND (abs:summarization OR abs:extraction OR abs:generation OR abs:note)',
    # --- E. evaluation and robustness
    "user_simulator": '(abs:"user simulator" OR abs:"user simulation" OR abs:"simulated user" OR abs:"simulated users") AND (abs:dialogue OR abs:conversation OR abs:evaluation)',
    "llm_judge": '(abs:"LLM-as-a-judge" OR abs:"LLM as a judge" OR abs:"LLM-as-judge" OR abs:"LLM judge" OR abs:"LLM judges") AND (abs:reliability OR abs:bias OR abs:agreement OR abs:calibration)',
    "red_team_eval": '(abs:"metamorphic testing" OR abs:"red teaming" OR abs:"red-teaming" OR abs:"adversarial evaluation" OR abs:"prompt injection") AND (abs:dialogue OR abs:agent OR abs:conversation OR abs:chatbot)',
    "counterfactual_sim": '(abs:counterfactual OR abs:"common random numbers" OR abs:"what-if" OR abs:rewind OR abs:branching) AND (abs:simulation OR abs:simulator) AND (abs:dialogue OR abs:conversation OR abs:training OR abs:education)',
    # --- F. learning and adaptation
    "adaptive_testing": f'(abs:"item response theory" OR abs:"computerized adaptive testing" OR abs:"adaptive testing" OR abs:"knowledge tracing" OR abs:"cognitive diagnosis") AND ({LLM} OR abs:student OR abs:learner)',
    "env_design": '(abs:"unsupervised environment design" OR abs:"minimax regret" OR abs:"adversarial curriculum" OR abs:"environment generation" OR abs:"scenario generation") AND (abs:agent OR abs:"reinforcement learning" OR abs:curriculum)',
    "prompt_evolution": '(abs:"prompt optimization" OR abs:"prompt evolution" OR abs:GEPA OR abs:"reflective prompt" OR abs:DSPy OR abs:"automatic prompt")',
    "rl_patient": f'(abs:"self-play" OR abs:"reinforcement learning") AND (abs:patient OR abs:"medical dialogue" OR abs:"doctor agent" OR abs:clinician) AND {LLM}',
    # --- G. clinical content
    "case_generation": '(abs:"clinical vignette" OR abs:"clinical vignettes" OR abs:"synthetic patient" OR abs:"synthetic patients" OR abs:Synthea OR abs:"patient case" OR abs:"synthetic clinical") AND (abs:generation OR abs:generate OR abs:LLM OR abs:"language model")',
    "health_literacy": f'(abs:"health literacy" OR abs:"discharge instructions" OR abs:"patient comprehension" OR abs:"medication adherence" OR abs:"patient education") AND ({LLM} OR abs:simulation OR abs:simulated)',
}

GROUPS: dict[str, tuple[str, ...]] = {
    'patient engine': (
        'sim_patient',
        'med_education',
        'doctor_agents',
        'disclosure',
        'privacy_leak',
        'persona_consistency',
        'personality',
        'sycophancy',
        'dialogue_hallucination',
        'long_memory',
        'generative_agents',
    ),
    'voice and turn-taking': (
        'full_duplex',
        'turn_taking',
        'disfluency_asr',
        'emotional_tts',
    ),
    'embodiment and affect': (
        'talking_avatar',
        'nonverbal_affect',
    ),
    'feedback and assessment': (
        'comm_feedback',
        'history_extraction',
    ),
    'evaluation and robustness': (
        'user_simulator',
        'llm_judge',
        'red_team_eval',
        'counterfactual_sim',
    ),
    'learning and adaptation': (
        'adaptive_testing',
        'env_design',
        'prompt_evolution',
        'rl_patient',
    ),
    'clinical content': (
        'case_generation',
        'health_literacy',
    ),
}
