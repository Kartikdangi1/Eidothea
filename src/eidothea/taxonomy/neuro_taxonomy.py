"""Subfield taxonomy of neuroscience for tagging papers by title + abstract.

Used by ``analyze_robotics_sweep.py --taxonomy neuro_taxonomy`` (the analysis script is field-agnostic;
the name is historical). Each entry is ``(id, group, label, regex)``; a paper can carry many tags. The
regexes are deliberately broad (recall over precision): they are a triage aid for counting and for
choosing what to read, not a classifier. Groups cover the whole field, from ion channels to clinical
imaging to brain-inspired AI, so that nothing is left out just because this repo does not touch it.
The clinical-imaging group is kept explicit on purpose: a large share of arXiv papers that mention
"brain" are MRI classification or segmentation papers, and separating them keeps the core
neuroscience counts honest.
"""

# ruff: noqa: E501  (regex and query tables read better on one line)

from __future__ import annotations

import re

SUBFIELDS: list[tuple[str, str, str, str]] = [
    # --- A. systems and cognitive neuroscience
    ("vision", "A systems", "Visual system and perception",
     r"visual cortex|\bv1\b|\bv4\b|retina|retinal|visual (perception|processing|system|pathway|stream)|object recognition|ventral stream|receptive field|orientation tuning|binocular"),
    ("audio_speech", "A systems", "Auditory system, speech and music",
     r"auditory|cochlea|hearing|speech (perception|production|processing)|music|phoneme|tonotop|sound localization|vocaliz"),
    ("motor", "A systems", "Motor control, cerebellum and basal ganglia",
     r"motor (cortex|control|learning|planning|system|adaptation)|cerebell|basal ganglia|striatum|striatal|reaching|movement (control|planning)|sensorimotor|muscle synerg|premotor"),
    ("somatosensory", "A systems", "Somatosensation, touch and pain",
     r"somatosensory|tactile|\btouch\b|nocicept|\bpain\b|proprioce|thalamocortical.{0,30}whisker|barrel cortex|itch"),
    ("multisensory", "A systems", "Multisensory, olfaction and taste",
     r"multisensory|cross-?modal|olfact|odor|odour|gustat|taste|vestibular|chemosens"),
    ("attention", "A systems", "Attention and perceptual decision",
     r"\battention\b.{0,40}(neural|cortex|brain|human|visual)|attentional|salience network|perceptual decision|evidence accumulation|drift[- ]diffusion|visual search|saccade|eye movement"),
    ("consciousness", "A systems", "Consciousness and awareness",
     r"conscious|awareness|global (neuronal )?workspace|integrated information|anesthesi|anaesthesi|coma|disorders of consciousness|qualia|metacognit|subjective experience"),
    ("memory", "A systems", "Memory, hippocampus and consolidation",
     r"working memory|episodic memory|hippocamp|engram|memory consolidation|memory (retrieval|encoding|formation)|long-term memory|replay|pattern separation|pattern completion|forgetting|dentate gyrus|\bca1\b|\bca3\b|entorhinal"),
    ("spatial", "A systems", "Spatial navigation, grid and place cells",
     r"grid cell|place cell|head[- ]direction|cognitive map|spatial (navigation|memory|representation|cognition)|path integration|boundary vector|navigation.{0,30}(brain|neural|rodent)"),
    ("decision_reward", "A systems", "Decision making, reward and value",
     r"decision[- ]making|reward|dopamin|value[- ]based|reinforcement learning.{0,40}(brain|neural|human|animal|behavio)|foraging|exploration[- ]exploitation|economic choice|orbitofrontal|prediction error|reversal learning"),
    ("plasticity", "A systems", "Synaptic plasticity and learning rules",
     r"synaptic plasticity|\bstdp\b|spike[- ]timing|hebbian|long-term potentiation|\bltp\b|\bltd\b|homeostatic|metaplasticity|structural plasticity|three-factor|learning rule|neuromodulat"),
    ("language", "A systems", "Language and semantics in the brain",
     r"language (network|processing|comprehension|production|cortex)|sentence processing|syntax|semantic (processing|representation|memory)|reading|lexical|broca|wernicke|naturalistic language|story listening"),
    ("social_emotion", "A systems", "Social cognition and emotion",
     r"social (cognition|behavio|brain|interaction|neuroscience)|theory of mind|mentaliz|empathy|emotion|amygdala|fear|affective|face (perception|processing|recognition)|facial expression|mirror neuron"),
    ("sleep", "A systems", "Sleep, dreaming and circadian rhythms",
     r"\bsleep|dream|circadian|slow[- ]wave|\brem\b|spindle|arousal|vigilance|insomnia"),
    ("development_aging", "A systems", "Development, aging and critical periods",
     r"develop(ment|mental) (of|in) (the )?(brain|cortex|neural)|neurodevelopment|\binfants?\b|\bchild(ren)?\b|adolescen|\bag(e)?ing\b|lifespan|critical period|older adults|maturation"),
    ("reasoning_creativity", "A systems", "Reasoning, creativity and executive function",
     r"reasoning|creativ|aha moment|insight problem|creative insight|problem[- ]solving|executive function|prefrontal|fluid intelligence|human intelligence|general intelligence|cognitive abilit|analogy|analogical|divergent thinking|abstraction|cognitive control|planning.{0,30}(brain|prefrontal|human)|mind[- ]wandering|default mode"),
    ("timing", "A systems", "Time perception and rhythm",
     r"time perception|interval timing|temporal (processing|perception|expectation)|\brhythm|entrainment|timing.{0,20}(neural|brain)"),
    # --- B. cells, circuits and dynamics
    ("biophysics", "B cells and circuits", "Single-neuron biophysics and dendrites",
     r"ion channel|hodgkin|huxley|dendrit|compartmental model|action potential|axon|membrane potential|biophysical|conductance-based|pyramidal (neuron|cell)|interneuron|patch[- ]clamp"),
    ("synapse_molecular", "B cells and circuits", "Synapses, receptors and molecular neuroscience",
     r"synapse|synaptic (transmission|vesicle|release|receptor)|neurotransmit|glutamat|gaba\b|nmda|ampa|receptor|vesicle|neuropeptide|serotonin|acetylcholine|noradrenal"),
    ("connectome", "B cells and circuits", "Connectomics and wiring",
     r"connectom|wiring (diagram|cost)|electron microscopy|em reconstruction|neuron reconstruction|tracing|synaptic (connectivity|graph)|microns|flywire|hemibrain|neuroanatomy|projectome"),
    ("cell_types", "B cells and circuits", "Cell types, atlases and transcriptomics",
     r"cell type|single-cell|transcriptom|scrna|gene expression|brain atlas|allen (brain|institute)|spatial transcriptom|genetic(s)?.{0,30}(brain|neuro)|genomic"),
    ("glia_vascular", "B cells and circuits", "Glia, neurovascular and metabolism",
     r"astrocyt|microglia|oligodendro|glia|neurovascular|hemodynamic|cerebral blood|blood[- ]brain|cerebrovascular|metabolic (cost|demand)|glymphatic|cerebrospinal"),
    ("network_dynamics", "B cells and circuits", "Network dynamics, oscillations and criticality",
     r"attractor|oscillation|synchron|criticality|critical (brain|point|dynamics)|avalanche|excitation[- ]inhibition|e/i balance|balanced network|chaos|chaotic|neural manifold|population dynamics|low-dimensional dynamics|bursting|(gamma|theta|alpha|beta|delta) (band|oscillation|rhythm|power|activity)|neural field|mean[- ]field"),
    ("coding_theory", "B cells and circuits", "Neural coding, efficient coding and inference",
     r"neural cod|efficient coding|population cod|sparse cod|information[- ]theor|rate cod|temporal cod|mutual information.{0,30}(neural|spike)|bayesian brain|predictive cod|probabilistic (inference|population)|redundancy reduction"),
    # --- C. methods, data and neurotechnology
    ("eeg_meg", "C methods", "EEG, MEG and electrophysiology signals",
     r"\beeg\b|\bmeg\b|electroencephal|magnetoencephal|\berp\b|event-related potential|ecog|local field potential|\blfp\b|intracranial"),
    ("fmri", "C methods", "fMRI, structural MRI and neuroimaging analysis",
     r"fmri|\bbold\b|neuroimaging|resting[- ]state|diffusion (mri|tensor)|\bdti\b|tractograph|voxel|cortical thickness|functional connectivity|structural connectivity|brain parcellation|connectivity gradient"),
    ("ephys_imaging", "C methods", "Large-scale recording and imaging (Neuropixels, calcium)",
     r"neuropixels|calcium imaging|two-photon|2-photon|spike sorting|multi-?electrode|silicon probe|miniscope|voltage imaging|light[- ]sheet|large-scale (recording|neural)|neural recordings?"),
    ("bci", "C methods", "Brain-computer interfaces and neural decoding",
     r"brain[- ]computer interface|\bbci\b|neural decoding|decoding (of )?(neural|brain|speech|movement)|neuroprosthe|intracortical|motor imagery|ssvep|p300|implant|brain[- ]machine|speech neuroprosthe"),
    ("stimulation", "C methods", "Brain stimulation and neuromodulation devices",
     r"\btms\b|transcranial|\btdcs\b|\btacs\b|deep brain stimulation|\bdbs\b|optogenet|chemogenet|ultrasound neuromod|vagus|closed-loop stimulation|electrical stimulation"),
    ("network_neuro", "C methods", "Functional connectivity and network neuroscience",
     r"graph theor|network neuroscience|functional connectome|brain network|rich[- ]club|small-world|modularity|\bhubs?\b|connectivity (matrix|analysis|pattern)|dynamic functional connectivity|effective connectivity|granger"),
    ("brain_fm", "C methods", "Foundation models and pretraining for neural data",
     r"foundation model.{0,60}(brain|eeg|fmri|neural|neuro)|(brain|eeg|fmri|neural|neuro).{0,60}foundation model|large brain model|pre-?train.{0,40}(eeg|fmri|neural recording)|self-supervised.{0,40}(eeg|fmri|neural)|neural data.{0,30}(transformer|scaling)"),
    ("neural_data_methods", "C methods", "Latent-variable and statistical methods for neural data",
     r"latent (variable|dynamics|factor).{0,40}(neural|spike|population)|(neural|spike|population).{0,40}latent|dimensionality reduction.{0,30}neural|point process|\bglm\b.{0,30}(neural|spike)|lfads|gaussian process factor|state[- ]space model.{0,30}neural|dynamical systems? (model|inference).{0,30}neural|statistical (method|test|inference).{0,40}(neuro|brain)"),
    ("tools_data", "C methods", "Datasets, toolboxes and pipelines",
     r"open[- ]source (toolbox|software|package|library|tool)|toolbox|python (package|library)|software (package|toolkit|tool for)|(neural|brain|eeg|fmri|neuroimaging|neuroscience|spike|connectome) (dataset|data set|benchmark|corpus)|(dataset|benchmark).{0,40}(brain|neural recording|eeg|fmri|neuron|spike)|data standard|reproducib|\bbids\b|\bnwb\b"),
    # --- D. disease and clinical
    ("neurodegeneration", "D clinical", "Neurodegeneration (Alzheimer's, Parkinson's, ALS)",
     r"alzheimer|parkinson|dementia|neurodegenerat|huntington|\bals\b|amyotrophic|lewy|tauopath|amyloid|mild cognitive impairment|\bmci\b"),
    ("psychiatry", "D clinical", "Psychiatry (schizophrenia, depression, autism, ADHD)",
     r"schizophreni|depress|autism|\basd\b|adhd|psychosis|psychiatr|bipolar|anxiety|ptsd|obsessive|addiction|substance use|mental (health|disorder|illness)"),
    ("epilepsy", "D clinical", "Epilepsy and seizure detection",
     r"epilep|seizure|ictal|interictal"),
    ("stroke_injury", "D clinical", "Stroke, injury and recovery",
     r"stroke|traumatic brain injury|\btbi\b|lesion|aphasia|neglect|recovery after|rehabilitat|spinal cord injury|concussion"),
    ("clinical_imaging_ai", "D clinical", "Clinical brain-imaging AI (tumor, segmentation, diagnosis)",
     r"brain tumou?r|glioma|glioblastoma|lesion segmentation|mri (segmentation|classification|synthesis|reconstruction)|segmentation of (the )?brain|computer-aided diagnosis|medical image|\bct\b.{0,20}(brain|head)|hemorrhage|detection of (alzheimer|tumor|brain)|skull|\bnnu-?net\b|u-?net"),
    # --- E. neuroai and computation
    ("brain_ai_alignment", "E neuroai", "Brain-model alignment and encoding models",
     r"brain[- ]alignment|brain score|representational similarity|\brsa\b|neural predictivity|encoding model|brain encoding|brain decoding|(language|vision|foundation|deep)\s+models?.{0,50}(brain|cortex|fmri|neural activity)|(brain|cortex|fmri|neural activity).{0,60}(language|vision) models?|align(s|ed|ment)? with (the )?(human )?brain|llm.{0,30}brain|task-optimized|goal-driven"),
    ("bio_learning", "E neuroai", "Biologically plausible learning (credit assignment)",
     r"biologically plausible|credit assignment|feedback alignment|target propagation|equilibrium propagation|forward-forward|predictive coding network|local learning|backpropagation.{0,40}(brain|biolog)|weight transport|dendritic (error|learning)|contrastive hebbian"),
    ("snn_neuromorphic", "E neuroai", "Spiking networks and neuromorphic computing",
     r"spiking|\bsnn\b|neuromorphic|memristor|loihi|spinnaker|event-driven|leaky integrate|surrogate gradient|in-memory computing|analog (neuromorphic|computing)"),
    ("rnn_cognition", "E neuroai", "Recurrent network models of cognition",
     r"task-trained|recurrent neural network.{0,60}(cogniti|brain|neural|task)|reservoir computing|echo state|continuous[- ]time recurrent|low-rank recurrent|rnn.{0,30}(neuroscience|neural data)|cognitive tasks?"),
    ("brain_inspired_arch", "E neuroai", "Brain-inspired architectures and neuro-inspired ML",
     r"brain-inspired|neuro-?inspired|bio-?inspired|neuroscience-inspired|cortical column|thousand brains|thalam|cerebellar-inspired|dendritic (neural )?network|sparse (activation|distributed|representation)|hyperdimensional|vector symbolic|mixture of experts.{0,30}brain"),
    ("continual_ai", "E neuroai", "Continual learning, replay and sleep in artificial networks",
     r"continual learning|lifelong learning|catastrophic forgetting|complementary learning systems|sleep[- ]like|replay.{0,30}(network|continual|artificial)|stability[- ]plasticity|loss of plasticity|dormant neuron"),
    ("neuro_rl", "E neuroai", "Reinforcement learning models of brain and behaviour",
     r"distributional (reinforcement|rl|dopamine)|successor representation|model-based.{0,40}(brain|human|prefrontal)|temporal[- ]difference.{0,30}(dopamine|brain)|meta-?reinforcement|actor-critic.{0,30}(basal|brain)|reward prediction error"),
    ("llm_cognition", "E neuroai", "Language models as cognitive models and machine psychology",
     r"language models?.{0,60}(cogniti|psycholog|human[- ]like|theory of mind|behavio)|machine psychology|psychometric|human-?like.{0,30}(reasoning|behavior)|cognitive (bias|science).{0,40}(llm|language model)|llms? (and|vs\.?|versus) humans|turing test"),
    ("fep_active_inference", "E neuroai", "Free energy principle and active inference",
     r"free[- ]energy|active inference|variational free|markov blanket|expected free energy|predictive processing|self-?evidencing"),
    ("embodied", "E neuroai", "Embodied, neuromechanical and neurorobotic models",
     r"neuromechanic|neurorobot|embodied|biomechanic|musculoskeletal|simulated (animal|fly|mouse|rodent|worm)|virtual (animal|rodent|fly)|closed-loop.{0,30}(animal|brain)|sensorimotor loop|central pattern generator|\bcpg\b"),
    ("energy", "E neuroai", "Energy, wiring and metabolic efficiency",
     r"energy[- ]efficien|metabolic (cost|rate|demand|constraint|efficien)|energy (budget|cost|constraint|consumption)|wiring (cost|length|economy)|sparsity.{0,30}(energy|brain)|resource[- ]rational"),
    ("theory_general", "E neuroai", "Theories of intelligence and general computational neuroscience",
     r"theory of (the )?(brain|intelligence|cortex|mind)|computational neuroscience|normative (model|theory)|unified (theory|framework).{0,30}(brain|cortex)|artificial general intelligence|neuroai|neuro-ai|principles of (neural|brain|cortical)"),
    # --- F. organisms and behaviour
    ("invertebrate", "F organisms", "Invertebrates (fly, worm, bee, octopus)",
     r"drosophila|fruit fl(y|ies)|\bfly (brain|connectome|visual|olfactory|larva|nervous|behavio|optic)|c\. ?elegans|caenorhabditis|\bworms?\b|honeybee|bumblebee|\bbees? (brain|navigation|vision|learning|foraging)|\binsect (brain|navigation|vision|olfact|neural|nervous)|octopus|mushroom bod|\blarva[el]?\b|\bnematode"),
    ("model_vertebrates", "F organisms", "Rodents, primates, birds and fish",
     r"\bmouse\b|\bmice\b|\brat\b|\brats\b|rodent|macaque|monkey|non-?human primate|zebrafish|songbird|zebra finch|marmoset|pigeon|ferret|\bbats?\b"),
    ("human_behavior", "F organisms", "Human behaviour and psychophysics",
     r"psychophysic|human (behavio|participants|subjects|observers)|behavioral (experiment|task|data|study)|reaction time|human performance|cognitive psychology|participants|questionnaire|experimental psychology"),
    ("evolution", "F organisms", "Evolution and comparative neuroscience",
     r"evolution(ary)? of (the )?(brain|nervous|neural|cogniti)|comparative (neuro|brain|cognit)|phylogen|cross-species|brain size|encephalization|neuroevolution|evolved (brain|neural)"),
    ("neuroethics", "F organisms", "Neuroethics, neural data privacy and society",
     r"neuroethic|neurorights|neural data (privacy|protection)|mental privacy|cognitive liberty|brain data|neurotechnolog.{0,40}(ethic|regulat|policy|society)|neuroscience.{0,30}(ethic|society)"),
]

# Every pattern is lowercase ASCII (tests/test_taxonomy_patterns.py), so the text is lowercased once and
# matched without re.I, which is ~3x faster over a full harvest.
_COMPILED = [(i, g, lab, re.compile(rx)) for i, g, lab, rx in SUBFIELDS]


def tag(title: str, abstract: str) -> list[str]:
    text = f"{title} {abstract}".lower()
    return [i for i, _g, _l, rx in _COMPILED if rx.search(text)]


def tag_title(title: str) -> set[str]:
    """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
    return {i for i, _g, _l, rx in _COMPILED if rx.search(title.lower())}
