# Working Title

**Discovery of High-Voltage Fluorinated Electrolytes via AI-Driven Molecular Space Exploration**

Alternative titles:

- AI-Accelerated Discovery of Fluorinated Liquid Electrolytes for High-Performance Lithium Metal Batteries
- Literature-Grounded, Molecular-Space-Guided Discovery of Fluorinated Electrolytes with Experimentally Validated Performance
- Closing the Loop in Fluorinated Electrolyte Discovery: An AI Workflow with Experimental Validation

*Note: For Advanced Materials, lead with performance and discovery, not methodology.*

## Core Idea of the Paper

Fluorinated liquid electrolytes offer a large design space for high-performance batteries, but their discovery is limited by fragmented literature knowledge, uneven molecular coverage, costly DFT/MD calculations, and slow experimental validation.

This work presents an AI-driven electrolyte discovery framework that integrates literature mining, molecular-space definition, space-guided candidate generation, physics-informed machine learning, and experimental validation. Using this workflow, we discover and experimentally validate [X] novel fluorinated electrolyte molecules with [specific performance metrics, e.g., >99.5% Coulombic efficiency at 4.5V]. Literature-mined role labels and design insights can further support target-specific proxy features for ML screening.

The central thesis is that electrolyte discovery can be accelerated by operating as an evidence-linked loop: candidates are generated within an interpretable molecular space, evaluated by computation and machine learning, tested experimentally, compared with expert electrolyte-design judgment, and mapped back to refine design logic.

**Key emphasis**

- Frame the manuscript as a materials discovery paper with AI acceleration, not a methodology paper.
- Lead with experimental performance of discovered molecules (Abstract, Fig 1).
- Emphasize the integration across literature, molecular space, computation, ML, experiment, and feedback.
- Use human-in/on-the-loop expert evaluation to assess whether AI-prioritized candidates align with domain judgment and to convert model-expert disagreement into next-round constraints.
- Methodological details belong in Supplementary Information, not the main text.

**How to express this section**

- Start with the best-performing discovered molecule(s) and their battery performance.
- Keep methodology description concise in main text; expand only in SI.
- Establish a clear narrative: problem → AI workflow → key discoveries → performance validation → mechanistic insight.

## Full Paper Outline

## 1. Introduction - The Discovery Gap in Fluorinated Liquid Electrolytes

### 1.1 Fluorinated electrolytes as a high-value but coupled design problem

Fluorinated solvents and additives can improve oxidative stability, tune solvation, promote fluorine-rich interphases, reduce flammability, and enable high-voltage or lithium-metal batteries. These benefits are coupled to trade-offs: stronger stability can weaken salt dissociation; higher fluorination can reduce flammability but increase viscosity or limit transport; interphase-forming additives can improve cycling while introducing parasitic reactions. Molecular stability alone does not guarantee electrolyte performance.

**Key emphasis**

- Present fluorinated electrolytes as important but inherently multi-objective.
- Make the stability-safety-transport-solvation-interphase trade-off explicit.
- Use this trade-off to motivate a closed-loop, multi-stage workflow.

### 1.2 Current workflow limitations

Conventional discovery relies on fragmented literature knowledge, small experimental datasets, local intuition, expensive DFT/MD calculations, and weak feedback between computation and experiment. ML and LLM methods improve individual steps, but many workflows remain disconnected from interpretable molecular spaces and wet-lab validation.

**Key emphasis**

- The main limitation is not the absence of individual tools.
- The gap is poor integration among literature, generation, computation, ML, and experiment.
- Set up the need for integration without broadly dismissing prior work.

### 1.3 Conceptual advance

This work introduces an AI-driven electrolyte discovery workflow that starts from literature-derived fluorinated electrolyte molecules, defines their chemical space with complementary representations, expands interpretable regions, screens seed and generated molecules with DFT/MD and ML, and validates the design logic experimentally. The contribution is an integrated framework linking literature evidence, molecular-space structure, computational descriptors, predictive screening, experimental outcomes, and feedback-driven optimization.

**Key emphasis**

- State the contribution as both a workflow advance AND a materials discovery advance.
- Use "evidence-linked workflow" as a recurring concept.
- Bridge the problem statement to the technical pipeline.

### 1.4 Positioning with respect to prior work

*New subsection for Advanced Materials — explicitly differentiate from prior art.*

This work differs from prior electrolyte screening studies in three key aspects:

1. **Integration depth**: Unlike pure computational screening (e.g., Hachmann et al., 2014) or pure LLM generation (e.g., ChemCrow, 2023), this workflow integrates literature mining, molecular-space definition, physics-based DFT/MD screening, machine learning prioritization, AND experimental validation in a single loop.

2. **Interpretability**: Unlike black-box generative models, candidate generation is guided by interpretable molecular-space clusters and electrolyte design rules mined from literature.

3. **Experimental validation**: Unlike most AI-driven molecular design papers that stop at virtual screening, this work validates AI-prioritized candidates through wet-lab synthesis and electrochemical testing, and feeds results back to refine design logic.

*Related work for comparison:*
- *Computational screening: J. Chem. Inf. Model. 2014, 54, 8.*
- *LLM for chemistry: Nat. Mach. Intell. 2023, 5, 973.*
- *Active learning for materials: Chem. Sci. 2019, 10, 6491.*
- *Electrolyte informatics: ACS Energy Lett. 2020, 5, 857.*

**Key emphasis**

- Place this subsection before the Full Paper Outline to set context.
- Be specific about what prior work did NOT do.
- Use this to justify why the current work deserves a high-impact venue.

## 2. Literature-Derived Molecules and Structured Electrolyte Design Intelligence

### 2.1 Literature mining as the evidence base

Full-text articles, tables, and figures are parsed into structured records. LLM-assisted extraction identifies fluorinated electrolyte molecules, reported roles, contextual properties, and design claims. Chemical name resolution, SMILES standardization, PubChem/OPSIN/CIR checks, and RDKit validation convert these records into a traceable seed pool for molecular-space analysis.

**Key emphasis**

- Present literature mining as the evidence base of the workflow.
- Emphasize traceability from extracted molecules and claims to source literature.
- Avoid describing literature mining as a black-box extraction step.

### 2.2 Two outputs from literature mining

Literature mining produces two outputs: a curated molecular seed pool and a structured design-intelligence layer. The seed pool defines the known fluorinated electrolyte space. The design-intelligence layer organizes extracted information into an electrolyte design map and a machine-learning method map.

**Key emphasis**

- Separate molecule extraction from knowledge organization.
- The seed pool feeds molecular-space definition.
- The design-intelligence layer guides descriptors, targets, and interpretation.

### 2.3 Electrolyte design map

The electrolyte design map links performance targets, descriptors, and mechanisms. It includes targets such as ionic conductivity, oxidation stability, electrochemical stability window, Coulombic efficiency, thermal stability, viscosity, interphase stability, and cycling stability. It also captures descriptors such as HOMO/LUMO, binding energy, solvation energy, coordination number, radial distribution functions, diffusion coefficients, and electrostatic-potential features. These relationships guide descriptor selection, screening objectives, and interpretation of computational and experimental results.

**Key emphasis**

- Treat the map as a structured connection among targets, descriptors, and mechanisms.
- Its value is organizing the design problem before computation and ML.
- Avoid presenting it as a simple keyword inventory.

### 2.4 Machine-learning method map

The machine-learning method map summarizes task types, representations, algorithms, and metrics in electrolyte-related studies. It covers regression, classification, optimization, and generation tasks; molecular descriptors, fingerprints, graph features, SMILES embeddings, 3D descriptors, and simulation-derived features; and model families such as tree ensembles, Gaussian processes, neural networks, GNNs, and generative models. This map motivates a multi-representation screening strategy that combines structural, sequence, graph, computational, and literature-derived features.

**Key emphasis**

- Use this section to justify the project's multi-representation design.
- The goal is not to rank all ML methods, but to show what the workflow integrates.
- Put detailed counts and algorithm-frequency plots in figures or supplementary materials.

## 3. Molecular-Space Definition of Literature-Derived Fluorinated Electrolytes

### 3.1 Rationale

Chemically valid SMILES are insufficient for electrolyte discovery. Candidates must be interpretable relative to known solvent and additive families, fluorination motifs, polar functional groups, and electrochemical roles. The workflow therefore defines the molecular space of literature-derived fluorinated electrolytes before generation.

**Key emphasis**

- Explain why molecular-space definition precedes generation.
- Valid SMILES are not equivalent to useful electrolyte candidates.
- Space definition provides chemical context for controlled expansion.

### 3.2 Multi-representation space comparison

The curated seed set is embedded with complementary molecular representations to compare alternative chemical spaces for fluorinated electrolyte molecules:

- ECFP/Morgan fingerprints for local-substructure neighborhoods and conservative structural similarity
- SMILES-based language representations for sequence-level chemical semantics and fine-grained electrolyte motifs
- graph neural network representations for topology and functional-group connectivity

Dimensionality reduction and clustering compare how these representations organize the same literature-derived molecules and identify the space that is most interpretable for downstream generation.

**Key emphasis**

- Present this section as a comparison of chemical spaces.
- ECFP controls local structural similarity.
- SMILES Transformer captures sequence-level chemistry.
- GROVER supports graph-level interpretation.

### 3.3 Representation selection

The analysis selects the SMILES Transformer space as the primary molecular space for downstream generation:

- SMILES Transformer as the main fine-grained chemistry space used for cluster-guided generation
- GROVER as the graph-based corroboration space
- ECFP/Morgan as the conservative structural baseline

Together, they balance fine chemical separation, graph-level interpretation, and local substructure control, while downstream generation is organized primarily around the selected SMILES Transformer space.

**Key emphasis**

- Justify why SMILES Transformer is selected as the main downstream space.
- Avoid claiming one representation is universally best.
- Emphasize complementarity: main map, graph corroboration, conservative baseline.

### 3.4 Chemical interpretation of the space

The clusters map onto recognizable electrolyte families and motifs, including fluorinated ethers, esters, carbonates, sulfone or imide motifs, phosphorus-containing additives, aromatic fluorinated additives, and highly fluorinated frontier regions. These clusters define the regions used for controlled molecular expansion.

**Key emphasis**

- Move from numerical clustering to chemical meaning.
- Show how molecular-space analysis becomes actionable.
- The key message is that clusters become generation regions, not only visualization outputs.

## 4. Molecular-Space-Guided Candidate Generation

### 4.1 From molecular-space structure to generation strategy

Candidate generation expands the literature-derived molecular space through explicit cluster-aware strategies in the selected SMILES Transformer space. Cluster structure and electrolyte chemistry are translated into conservative expansion, bridge expansion, and frontier exploration.

- Conservative expansion performs local edits within high-confidence literature-like regions.
- Bridge expansion recombines motifs between neighboring chemical families.
- Frontier exploration probes sparse or underexplored regions under stricter constraints.

**Key emphasis**

- Present generation as controlled and hypothesis-driven.
- The three strategies should reflect different risk levels.
- Contrast space-guided expansion with unconstrained molecule generation.

### 4.2 Rulebook-guided molecular generation

Generation is constrained by an electrolyte-specific SMILES rulebook. Candidates are neutral, single-component, closed-shell, RDKit-sanitizable structures. Salts, metals, radicals, isotope labels, placeholders, shorthand fragments, and multi-fragment outputs are excluded. The rulebook maintains compatibility with downstream DFT, MD, and property screening.

**Key emphasis**

- The rulebook is a chemistry guardrail.
- It connects LLM generation to downstream computability.
- Focus on chemical validity and workflow compatibility.

### 4.3 Candidate validation and remapping

Generated molecules pass through SMILES parsing, sanitization, duplicate removal, rule filtering, PubChem validation where appropriate, remapping into the selected molecular space, and scoring for novelty, coverage, and strategy consistency. Validated expanded molecules are then routed into staged DFT and MD screening according to computational priority and budget.

**Key emphasis**

- Generated molecules are not accepted directly.
- Validation, remapping, and staged computation are central quality-control steps.
- Generated molecules enter the same evidence pipeline as literature-derived molecules.

### 4.4 Scientific role of generation

The generation module functions as a controlled expansion engine. It tests whether molecular-space interpretation can guide chemically reasonable exploration toward experimentally relevant fluorinated electrolyte candidates.

**Key emphasis**

- The claim is controlled expansion, not autonomous discovery.
- The scientific question is whether interpreted chemical space can guide useful molecular proposals.

## 5. DFT/MD Descriptors and Machine-Learning Screening

### 5.1 Computational evaluation of molecular candidates

Molecular-space novelty does not imply electrolyte performance. Seed and generated molecules require evaluation of electronic stability, polarity, solvation behavior, transport, and liquid-state structure. DFT and MD provide physically grounded descriptors that link molecular structure to electrolyte mechanisms.

**Key emphasis**

- Computation is the physics layer between generation and ML ranking.
- DFT and MD address complementary aspects of electrolyte behavior.
- Novelty alone is insufficient.

### 5.2 DFT screening layer

The DFT workflow converts candidates into electronic-structure descriptors through conformer generation, conformer search, geometry optimization, frequency analysis, single-point energy calculation, and electrostatic-potential analysis. Orbital, polarity, and surface descriptors provide proxies for electronic stability, reactivity, solvation interactions, and interphase-relevant behavior.

**Key emphasis**

- DFT provides molecular electronic and electrostatic descriptors.
- Link DFT outputs to stability, reactivity, solvation, and interphase formation.
- Avoid treating DFT descriptors as direct experimental performance.

### 5.3 MD screening layer

The MD workflow evaluates the intrinsic liquid-state behavior of neat fluorinated organic molecules through topology generation, liquid-box construction, GROMACS simulation, and extraction of density, thermodynamic quantities, molecular self-diffusion, volume, and RDF-derived structural descriptors when available. These features describe the molecule's own liquid-state packing and mobility, complementing isolated-molecule DFT. Their interpretation is limited to neat-molecule behavior; Li-ion coordination and full formulation properties require explicit formulation modeling and/or experiment.

**Key emphasis**

- MD adds intrinsic liquid-state and transport-related information.
- Current MD descriptors describe neat fluorinated organic molecules.
- Connect MD descriptors to density, mobility, diffusion trends, and liquid-state packing.

### 5.4 Multi-objective machine-learning screening

The screening model integrates the selected molecular-space representation, DFT descriptors, neat-molecule MD descriptors, and literature-derived descriptors. SMILES Transformer embeddings encode the primary molecular-space position; DFT features encode electronic and electrostatic properties; MD features encode intrinsic liquid-state mobility, density, and transport-related behavior; literature tags encode role, family, motif, and target context.

The role-aware ML layer supports target-specific proxy scoring for different electrolyte functions. Additive candidates can be prioritized using literature-derived evidence related to fast charging, long-cycle retention, Coulombic efficiency, and interphase stabilization. Solvent or co-solvent candidates can be prioritized using evidence related to solvation structure, liquid-state mobility, SEI compatibility, and cycling performance. High-voltage solvent or additive candidates can be prioritized using oxidative-stability, electronic-structure, and interphase-related evidence. Multi-objective ML ranks candidates by balancing role-specific performance proxies, stability, transport, novelty, uncertainty, and computational or experimental priority.

**Key emphasis**

- ML is a prioritization layer, not a replacement for physics or experiment.
- The key contribution is feature integration across structure, computation, literature, role-specific target context, and uncertainty.
- Use Pareto ranking, role-specific proxy scores, or uncertainty-aware prioritization as the main screening narrative.

## 6. Experimental Validation and Feedback Mapping

*For Advanced Materials: This section MUST lead with performance data. Move methodology details to Supplementary Information.*

### 6.1 Discovery highlights: AI-identified high-performance electrolytes

*New opening subsection — lead with the best results.*

This work experimentally validates [X] AI-prioritized fluorinated electrolyte molecules. The top-performing candidate, [Molecule Name/SMILES], achieves:
- Coulombic efficiency: [X]% at [condition]
- Capacity retention: [X]% after [N] cycles at [C-rate]
- Oxidative stability: >[X] V vs Li+/Li
- [Key differentiator vs literature baseline]

Compared to literature controls ([baseline 1], [baseline 2]), the AI-discovered electrolytes show [quantitative improvement, e.g., 15% higher capacity retention at 4.5V].

*Note: Replace [X] with actual experimental data. If data is incomplete, mark as "to be filled" and prioritize experiments for the top 3 AI-ranked candidates.*

**Key emphasis**

- Put the best-performing molecule(s) FIRST, before any methodology.
- Use quantitative comparisons with error bars.
- This is the "hook" for Advanced Materials reviewers.

### 6.2 Electrochemical and physicochemical measurements

Electrolyte performance is evaluated through:
1. **Ionic conductivity** (10^-4 to 10^-3 S/cm at 25°C)
2. **Electrochemical stability window** (LSV, scan rate [X] mV/s)
3. **Viscosity and density** (rheometry, density meter)
4. **Lithium-metal compatibility** (Li||Cu cells, Coulombic efficiency)
5. **Cycling stability** (Li||NCM811 or Li||LFP at [C-rate])
6. **Interphase characterization** (XPS, ToF-SIMS, cryo-TEM of SEI/CEI)

AI-prioritized candidates are compared with [N] literature controls (e.g., LP30, fluorinated ether X, additive Y). All measurements follow [reference method] with [N] replicates.

**Key emphasis**

- Be specific about experimental conditions and replicate counts.
- Explicitly list control electrolytes.
- Keep protocols concise in main text; detailed Methods in Supplementary.

### 6.3 Mapping experiment back to molecular space

Experimental results are projected back onto the molecular-space map. This analysis identifies successful clusters, stronger generation strategies, agreement between predicted high-value regions and measured performance, and failed candidates that reveal missing constraints. Mapping converts validation into feedback for the discovery workflow.

**Key emphasis**

- This is one of the strongest narrative points.
- Experimental results should not appear only as final performance data.
- Mapping them back to molecular space validates or revises the AI-defined design logic.

## 7. LLM4OPT and Human-Supervised Literature-Model-Experiment Feedback Layer

### 7.1 LLM4OPT within the closed-loop workflow

LLM4OPT is implemented as a post-experimental reasoning and optimization layer. It operates after candidate generation, DFT/MD screening, ML prediction, and wet-lab measurement, connecting experimental outcomes with model predictions and literature evidence.

**Key emphasis**

- Place LLM4OPT after experiment.
- Its role is evidence alignment and next-round optimization.
- Present it as a method component, not as a correction of prior assumptions.

### 7.2 Function of LLM4OPT

LLM4OPT evaluates the evidence chain behind candidate selection. It assesses whether literature-derived design rules anticipate measured performance, whether DFT and MD descriptors capture relevant physics, whether ML rankings are supported by experiments, and whether successful or failed candidates can be explained by literature mechanisms.

**Key emphasis**

- LLM4OPT asks why the workflow succeeded or failed for each tested candidate.
- The goal is mechanistic interpretation and workflow correction.
- Stress traceability to literature evidence.

### 7.3 Literature-model-experiment alignment

For each tested molecule, a structured case record contains molecular identity, SMILES, molecular-space cluster, generation strategy, nearest literature analogues, DFT descriptors, MD descriptors, ML predictions, uncertainty estimates, experimental measurements, and performance labels. A retrieval system identifies relevant literature evidence, including similar motifs, solvent or additive roles, reported mechanisms, and comparable electrochemical outcomes.

The LLM compares the experimental record with retrieved evidence and returns structured outputs: literature consistency, model consistency, experiment-model gaps, mechanistic explanations, missing descriptors or constraints, and next-round recommendations.

**Key emphasis**

- Explain LLM4OPT as structured RAG-based reasoning, not free-form explanation.
- The case record bridges molecule, computation, ML, experiment, and literature.
- Outputs should be schema-based and auditable.

### 7.4 Closed-loop optimization

LLM4OPT converts experimental outcomes into actionable updates for the next discovery round. It can promote or penalize motifs, adjust cluster priorities, refine screening objectives, add rulebook constraints, prioritize additional DFT/MD calculations, and select candidates for subsequent wet-lab validation.

**Key emphasis**

- The output is not only an explanation; it changes the next round of decisions.
- Emphasize actionable updates: rulebook, cluster priority, feature choice, candidate priority.

### 7.5 Human-in/on-the-loop expert evaluation

Human-in/on-the-loop evaluation is introduced as a decision-quality and trust-assessment layer. In the human-in-the-loop mode, domain experts directly review a subset of AI-proposed molecules and provide structured scores that can feed back into rulebook updates, role-aware scoring, candidate re-ranking, or active-learning labels. In the human-on-the-loop mode, experts do not intervene in the initial model ranking; instead, they independently audit whether AI-prioritized molecules are chemically plausible, experimentally actionable, and consistent with electrolyte-design intuition.

The expert evaluation pool should include ML top-ranked molecules, uncertainty-rich candidates, representatives from different molecular-space clusters and generation strategies, lower-ranked or random controls, and known literature electrolytes for calibration. Experts can score each candidate for electrolyte plausibility, oxidative-stability potential, interphase-forming behavior, solvation or co-solvent role, liquid-state practicality, compatibility with high-voltage cathodes or lithium metal, synthetic or commercial accessibility, safety concerns, novelty, and overall experimental priority.

Agreement between machine and expert judgment can be quantified using rank correlation, top-k overlap, role-label consistency, cluster-level preference, and disagreement analysis. The most informative cases are not only those where both sides agree. ML-high/expert-low candidates reveal missing constraints such as synthesizability, reactive motifs, safety, or formulation-level compatibility. Expert-high/ML-low candidates reveal mechanisms or descriptors that the current proxy model may not capture. This comparison turns expert judgment into auditable decision evidence rather than informal manual inspection.

**Key emphasis**

- Distinguish human-in-the-loop from human-on-the-loop rather than using "human feedback" generically.
- Treat expert scoring as structured evidence for model validation and workflow improvement.
- Use disagreement analysis to update rulebook constraints, proxy weights, candidate priorities, and LLM4OPT case records.
- Keep scoring rubrics, blinded/informed review protocols, and full expert-score tables in Supplementary Information.

### 7.6 Validation of LLM4OPT and expert-guided feedback

LLM4OPT and the expert-guided feedback layer are evaluated by decision quality. Relevant tests include comparison with random selection, heuristic ranking, pure ML ranking, and expert-only prioritization; retrospective validation using held-out literature or computed results; prospective validation through the next DFT/MD or experimental batch; agreement between expert and machine rankings; experimental hit rate and Pareto-front improvement; and traceability of LLM- or expert-derived explanations to retrieved literature evidence.

**Key emphasis**

- Evaluate LLM4OPT and expert feedback by decision improvement, not explanation fluency alone.
- Useful metrics include hit rate, Pareto improvement, expert-machine agreement, evidence traceability, and failure-to-rule conversion.

## 8. Discussion and Outlook

### 8.1 Evidence-linked electrolyte discovery

The workflow organizes electrolyte discovery as an evidence-linked loop. Literature defines the starting space. Molecular representations make that space interpretable. Generation expands it under chemical constraints. DFT and MD add physical descriptors. ML prioritizes candidates. Experiment tests predictions. Human-in/on-the-loop evaluation compares model decisions with expert judgment. LLM4OPT maps outcomes back to literature evidence and model assumptions.

**Key emphasis**

- Summarize the full loop in one coherent paragraph.
- Restate the paper's conceptual contribution.

### 8.2 Broader significance

The framework addresses a key limitation of virtual screening: predictions often end with ranked candidates. Here, the endpoint is a feedback loop that tests, interprets, and updates the design logic.

**Key emphasis**

- Position the work as more than virtual screening.
- The endpoint is not a candidate list; it is an experimentally informed discovery loop.

### 8.3 Scope and limitations

The current framework focuses on neutral single-component fluorinated liquid-electrolyte molecules and does not yet cover salts, ionic liquids, polymer electrolytes, charged complexes, or full concentration-dependent formulations. RDKit and PubChem validity do not establish synthesizability or electrochemical compatibility. Isolated-molecule DFT can miss collective effects, classical MD depends on force-field quality, and literature-mined information requires traceable evidence and expert review.

**Key emphasis**

- State scope clearly and rigorously.
- Avoid overclaiming.
- Let the limitations motivate future extensions.

### 8.4 Future directions

Future extensions include salt-solvent mixtures, concentration-dependent formulations, interphase reaction modeling, uncertainty-aware DFT/MD scheduling, automated experimental planning, human-supervised LLM4OPT decision making, and broader electrolyte classes beyond fluorinated liquids.

**Key emphasis**

- Extend the current loop rather than introduce unrelated directions.
- Keep the outlook focused on chemistry, computation, experiment, and closed-loop optimization.

## Six-Figure Plan

*For Advanced Materials: Fig 1 MUST be performance data (the hook), not workflow logic.*

### Figure 1. Discovery and electrochemical performance of AI-identified fluorinated electrolytes

**This is the most important figure — it should function as a TOC-style hero figure that combines the AI discovery route with quantitative performance advantage.**

Panel A: Compact schematic showing AI-driven molecule discovery from literature-derived molecular space to experimental validation.

Panel B: Battery cycling performance (capacity retention vs cycle number) for top AI-discovered electrolyte(s) vs ≥2 literature controls (e.g., LP30, fluorinated ether baseline). Show error bars (N≥3 replicates).

Panel C: Coulombic efficiency (Li||Cu cells) for AI-discovered vs baseline electrolytes.

Panel D: Electrochemical stability window (LSV curves) comparison.

Panel E (optional): Rate capability or low-temperature performance if available.

*Alternative layout: Show the best-performing molecule's performance across multiple metrics in a multi-panel hero figure.*

**Figure emphasis**

- Lead with quantitative performance advantage while retaining a compact AI-discovery schematic.
- Include error bars and replicate counts (N≥3).
- Compare to at least 2-3 literature baselines.
- This single figure should justify Advanced Materials consideration.

### Figure 2. AI-driven electrolyte discovery workflow

Schematic showing the integrated workflow: literature mining → molecular-space definition → space-guided generation → DFT/MD screening → ML prioritization → experimental validation → feedback.

*Note: For Advanced Materials, make this a visually artistic schematic (not a dry flowchart). Consider moving to Supplementary Information if space is tight in the main text.*

**Figure emphasis**

- Make this a visually striking conceptual schematic.
- Show integration of all components.
- Can be moved to SI if needed to prioritize performance/mechanism figures.

### Figure 3. Molecular-space definition and representation selection

This figure shows how the literature-derived seed pool forms interpretable chemical regions. It includes dataset curation, comparison of ECFP/Morgan, SMILES Transformer, and GROVER spaces, UMAP/HDBSCAN projections, method-quality comparison, and cluster interpretation by electrolyte family and motif. The key result is selection of the SMILES Transformer space as the main downstream generation space. Additional projections, parameter sweeps, and cluster-quality tables belong in the Supplementary Information.

**Figure emphasis**

- Demonstrate interpretability of the molecular space.
- Show why SMILES Transformer is selected for downstream generation.
- Avoid overcrowding with every representation variant.

### Figure 4. Molecular-space-guided candidate generation

This figure shows how cluster structure in the selected molecular space becomes controlled generation strategies. It includes conservative, bridge, and frontier expansion regions, rulebook-guided prompting, representative edits, candidate validation, and remapping into molecular space before DFT/MD screening. Prompt templates, raw LLM outputs, and failed candidate categories belong in the Supplementary Information.

**Figure emphasis**

- Show controlled generation rather than open-ended LLM generation.
- Highlight strategy-region mapping and validation cascade.
- Keep prompt details in supplementary materials.

### Figure 5. DFT/MD descriptors and machine-learning screening

This figure connects seed and generated molecules to physics-based descriptors and ML prioritization. It includes DFT descriptors, neat-molecule MD descriptors, an integrated feature matrix combining structure, DFT, MD, and literature-derived descriptors, and multi-objective ML screening with role-specific proxy scores, uncertainty-aware prioritization, or Pareto-front visualization. Detailed computational settings, workflow audits, missingness summaries, and hyperparameters belong in Methods or Supplementary Information.

**Figure emphasis**

- Make the physical screening layer visible.
- Show feature integration rather than every computational detail.
- Use Pareto or uncertainty visualization if available.

### Figure 6. Experiment-space mapping and mechanistic insights

Shows AI-prioritized candidates selected for wet-lab testing, electrochemical measurements, projection of experimental results onto molecular-space maps, comparison between experiment and DFT/MD/ML predictions, and an expert-machine agreement inset for human-in/on-the-loop evaluation. *For Advanced Materials, focus on experiment-space mapping, mechanistic insights, and concise expert-machine alignment; move detailed LLM4OPT and expert-scoring protocols to Supplementary Information.*

**Figure emphasis**

- Show experiment-to-space mapping clearly.
- Emphasize mechanistic insights from combining experiment with computation.
- Show whether AI-selected candidates match expert electrolyte-design judgment.
- Keep detailed LLM4OPT and expert-evaluation protocols in SI if space is constrained.

## Supplementary Figure and Table Plan

### Supplementary figures

- DOI discovery and literature-source statistics
- molecule-cleaning funnel
- additional molecular-space projections and cluster-quality analyses
- full cluster interpretation tables
- generation prompt and rulebook details
- candidate filtering and failure categories
- DFT and MD workflow audits
- ML model benchmark comparisons
- additional experimental controls
- LLM4OPT case cards and retrieved literature evidence examples
- human-in/on-the-loop expert scoring workflow, agreement analysis, and representative disagreement cases

### Supplementary tables

- curated molecular seed table
- extracted target-property and descriptor taxonomy
- ML method mining summary
- representation-quality metrics
- generation strategy definitions
- DFT descriptor list
- MD descriptor list
- experimental formulation and measurement conditions
- LLM4OPT structured output schema
- expert scoring rubric, blinded/informed review protocol, expert-machine ranking comparison, and disagreement annotations

## Explicit Contributions

1. A literature-grounded workflow for constructing a fluorinated liquid-electrolyte molecular seed space.
2. A structured extraction of electrolyte design intelligence and machine-learning method patterns from the literature.
3. A multi-representation molecular-space comparison that selects an interpretable SMILES Transformer space for downstream fluorinated-electrolyte generation.
4. A molecular-space-guided generation strategy that expands known electrolyte chemistry under explicit chemical constraints.
5. An integrated DFT/neat-molecule MD and machine-learning screening framework for prioritizing seed and generated molecules.
6. An experimental-feedback strategy that maps wet-lab results back to molecular-space regions, model predictions, and literature-derived design hypotheses.
7. A human-in/on-the-loop expert-evaluation strategy that compares AI prioritization with domain judgment and converts model-expert agreement or disagreement into auditable decision evidence.
8. A literature-model-experiment feedback layer in which LLM4OPT converts experimental outcomes, expert annotations, and retrieved literature evidence into next-round optimization decisions.

## Closing Message

The paper presents a closed-loop discovery framework for converting literature-derived chemical knowledge into an interpretable molecular space, expanding that space into new candidates, evaluating them by physics and machine learning, validating them experimentally, and improving the workflow through evidence-based feedback.
