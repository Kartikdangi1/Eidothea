"""Taxonomy of the research areas behind a virtual (AI simulated) patient for medical education.

Used by ``analyze-sweep --taxonomy virtual_patient`` or ``scan-to-sweep`` on a ``virtual_patient`` scan.
Each entry is ``(id, group, label, regex)``; a paper can carry many tags. Regexes favour recall: they are a triage
aid for counting and choosing what to read, not a classifier. Groups follow the parts of the system:
patient engine, voice, embodiment, feedback, evaluation, adaptation and clinical content.
"""

from __future__ import annotations

import re

_LLM = r"(llm|language model|gpt)"

SUBFIELDS: list[tuple[str, str, str, str]] = [
    # --- A. patient engine
    ("sim_patient", "A patient engine", "LLM simulated / standardized / virtual patients",
     r"simulated patient|standardi[sz]ed patient|virtual patient|patient simulat|patient agent|patient persona"),
    ("doctor_agent", "A patient engine", "Diagnostic dialogue and doctor agents",
     r"diagnostic (dialogue|conversation|reasoning)|medical dialogue|doctor agent|clinical conversation|\bamie\b|history[- ]taking"),
    ("disclosure", "A patient engine", "Selective disclosure, concealment and withholding",
     r"selective disclosure|conceal|withh[eo]ld|hidden information|nondisclosure|non-disclosure|information asymmetr|reveal(s|ing)? (information|facts|symptoms)"),
    ("privacy_leak", "A patient engine", "Secret leakage and contextual integrity",
     r"contextual integrity|information leak|privacy leak|secret|leakage"),
    ("persona", "A patient engine", "Persona and role-play consistency",
     r"persona|role-?play|character consistency|in-character|stay(s|ing)? in character"),
    ("personality", "A patient engine", "Personality simulation and psychometrics",
     r"big five|personality|psychometric|introver|extraver|neuroticism"),
    ("sycophancy", "A patient engine", "Sycophancy and false premises",
     r"sycophan|false premise|false presupposition|agreeab|over-?complian"),
    ("consistency", "A patient engine", "Hallucination and self-contradiction in dialogue",
     r"hallucinat|self-contradict|contradict|factual consistency|inconsisten"),
    ("memory", "A patient engine", "Long-term memory and state",
     r"long-term memory|conversational memory|memory bank|episodic memory|dialogue state|state tracking"),
    ("gen_agents", "A patient engine", "Generative agents and human behaviour simulation",
     r"generative agents|believable|human behaviou?r simulation|simulating human|simulacra|digital twin"),
    # --- B. voice and turn-taking
    ("duplex", "B voice", "Full-duplex and speech-to-speech dialogue",
     r"full[- ]duplex|speech-to-speech|spoken dialogue (model|system)|spoken language model|voice assistant|end-to-end speech"),
    ("latency", "B voice", "Latency and streaming",
     r"latency|real-time|streaming|time-to-first"),
    ("turn_taking", "B voice", "Turn-taking, barge-in and backchannels",
     r"turn[- ]taking|end-of-turn|barge-in|backchannel|interruption|voice activity projection|overlap(ping)? speech"),
    ("disfluency", "B voice", "Disfluency and medical speech recognition",
     r"disfluen|filled pause|self-repair|(medical|clinical) (speech recognition|asr)|accent"),
    ("emo_tts", "B voice", "Emotional and expressive speech synthesis",
     r"emotional (speech|tts|text-to-speech)|expressive (speech|tts)|prosody|emotion-controllable|speaking style"),
    # --- C. embodiment and affect
    ("avatar", "C embodiment", "Talking and listening heads, embodied agents",
     r"talking head|listening head|listener head|embodied conversational|avatar|dyadic|facial (animation|expression generation)"),
    ("nonverbal", "C embodiment", "Nonverbal cues, facial expression and gaze",
     r"nonverbal|non-verbal|facial expression|\bgaze\b|head nod|emotion recognition"),
    # --- D. feedback and assessment
    ("empathy_feedback", "D feedback", "Empathy and communication-skill assessment",
     r"empath|communication skill|patient-cent|bedside manner|rapport|calgary|vr-codes"),
    ("med_education", "D feedback", "Medical education and OSCE",
     r"medical education|medical student|\bosce\b|clinical skill|clinical training|residen(t|cy) training|nursing student"),
    ("note_extraction", "D feedback", "Clinical note and history extraction",
     r"clinical note|ambient scribe|medical scribe|doctor-patient conversation|history of present illness|soap note"),
    # --- E. evaluation and robustness
    ("user_sim", "E evaluation", "User simulators",
     r"user simulat|simulated user"),
    ("llm_judge", "E evaluation", "LLM-as-a-judge and its reliability",
     r"llm-as-a?-judge|llm as a judge|llm judge|automatic evaluation|evaluator bias"),
    ("red_team", "E evaluation", "Red teaming, metamorphic tests and prompt injection",
     r"red[- ]team|metamorphic|prompt injection|jailbreak|adversarial (evaluation|attack|prompt)"),
    ("benchmark", "E evaluation", "Benchmarks and statistical evaluation",
     r"benchmark|confidence interval|ablation|reproducib"),
    ("counterfactual", "E evaluation", "Counterfactual and branching simulation",
     r"counterfactual|what-if|common random numbers|rewind|branching"),
    # --- F. learning and adaptation
    ("adaptive_test", "F adaptation", "Adaptive testing, IRT and knowledge tracing",
     r"item response theory|adaptive testing|knowledge tracing|cognitive diagnosis|\birt\b"),
    ("env_design", "F adaptation", "Environment design and curricula",
     r"environment design|minimax regret|adversarial curriculum|curriculum learning|scenario generation"),
    ("prompt_opt", "F adaptation", "Prompt and policy optimisation",
     r"prompt optimi[sz]|prompt evolution|\bgepa\b|dspy|automatic prompt"),
    ("rl", "F adaptation", "Reinforcement learning and self-play",
     r"reinforcement learning|self-play|\brlhf\b|reward model|\bgrpo\b|\bppo\b"),
    # --- G. clinical content
    ("case_gen", "G clinical content", "Clinical case and synthetic patient generation",
     r"clinical vignette|synthetic patient|synthea|patient case|synthetic (clinical|ehr|record)"),
    ("health_literacy", "G clinical content", "Health literacy, discharge and adherence",
     r"health literacy|discharge|patient comprehension|medication adherence|patient education"),
    ("llm_medical", "G clinical content", "LLMs in medicine (context)",
     _LLM + r".{0,60}(medical|clinical|health|patient)|(medical|clinical) " + _LLM),
]

_COMPILED = [(i, g, lab, re.compile(rx)) for i, g, lab, rx in SUBFIELDS]


def tag(title: str, abstract: str) -> list[str]:
    text = f"{title} {abstract}".lower()
    return [i for i, _g, _l, rx in _COMPILED if rx.search(text)]


def tag_title(title: str) -> set[str]:
    """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
    return {i for i, _g, _l, rx in _COMPILED if rx.search(title.lower())}
