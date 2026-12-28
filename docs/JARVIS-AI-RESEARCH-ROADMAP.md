# AI research foundations for GhostCorp-native Jarvis

**Purpose:** study established AI research, extract reusable engineering principles, and build an independently trained GhostCorp system. This is a research-to-engineering map, not a license to copy another organization's model weights, private datasets, code or product identity.

## Research rule

For every technique, record the original paper or primary technical source, the problem it addresses, the mechanism, evidence and limitations, license/implementation constraints, compute cost, and a reproducible experiment. Reimplement or independently implement the method where appropriate, then compare it against a simple baseline. Do not assume a famous architecture is automatically the right choice for GhostCorp.

## Research areas and what GhostCorp should learn

### 1. Neural sequence models and attention
- Study recurrent neural networks, LSTMs/GRUs, convolutional sequence models, encoder-decoder attention and Transformers.
- The Transformer paper introduced stacked self-attention and feed-forward layers as a parallelizable sequence-modeling architecture.
- GhostCorp action: retain the current tiny decoder Transformer as a baseline, then benchmark alternatives on identical datasets, parameter budgets and compute budgets. Investigate attention variants, positional representations, normalization, residual paths and context-length tradeoffs.
- Primary source: Vaswani et al., *Attention Is All You Need* (2017), https://arxiv.org/abs/1706.03762

### 2. Pretraining objectives and representations
- Study autoregressive next-token prediction, masked-language modeling, denoising objectives, span corruption and encoder-decoder pretraining.
- BERT demonstrated bidirectional masked pretraining and task adaptation; GPT-style autoregressive training learns to predict subsequent tokens. These objectives solve related but different problems.
- GhostCorp action: compare a causal language-model objective with selected alternative objectives on small controlled corpora before committing to a large training design.
- Primary source: Devlin et al., *BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding* (2018), https://arxiv.org/abs/1810.04805

### 3. Data quality, scaling and compute allocation
- Study dataset composition, deduplication, contamination, token quality, data mixtures, validation splits, compute-optimal scaling and training stability.
- Scaling-law research shows that model size, dataset size and compute jointly affect language-model loss. Bigger is not automatically better when compute and data are constrained.
- GhostCorp action: log tokens processed, parameter count, training FLOPs or a documented proxy, throughput, peak memory, wall-clock time, validation loss and held-out task scores for every run. Use small scaling sweeps to allocate scarce compute.
- Primary source: Kaplan et al., *Scaling Laws for Neural Language Models* (2020), https://arxiv.org/abs/2001.08361

### 4. Instruction following and preference alignment
- Study supervised instruction tuning, human preference datasets, reward modeling, RLHF, direct preference optimization and constitutional/rule-based evaluation.
- These are separate training stages with distinct failure modes; preference optimization cannot compensate for poor pretraining data or weak base capabilities.
- GhostCorp action: after a competent base model exists, build a consented, documented instruction dataset and a carefully reviewed preference dataset. Compare supervised fine-tuning with preference-optimization methods using held-out instruction-following, factuality and safety evaluations. Never generate fake human-preference labels and describe them as human feedback.
- Research starting points: Ouyang et al., *Training language models to follow instructions with human feedback* (2022), https://arxiv.org/abs/2203.02155 ; Rafailov et al., *Direct Preference Optimization* (2023), https://arxiv.org/abs/2305.18290

### 5. Retrieval, memory and knowledge grounding
- Study retrieval-augmented generation, dense/sparse retrieval, reranking, temporal memory, source attribution and knowledge freshness.
- A model's parametric weights and an external knowledge store are different. Retrieval can supply current evidence without claiming that every retrieved fact has been learned into the weights.
- GhostCorp action: build permission-scoped, provenance-preserving memory and retrieval. Evaluate answer correctness with and without retrieval, source attribution, stale-data handling, deletion, tenant isolation and resistance to poisoned documents.
- Primary source: Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (2020), https://arxiv.org/abs/2005.11401

### 6. Reasoning, tool use and agent systems
- Study chain-of-thought prompting as an evaluation topic, tool-use training, program-aided reasoning, planning/search, self-consistency, verifier models and multi-agent coordination.
- Tool use must be grounded in explicit schemas and permissions. A fluent plan is not proof that a plan is correct or safe.
- GhostCorp action: keep planning and tool execution separate. The model proposes typed actions; policy checks, deterministic validators and approval gates decide whether actions can run. Evaluate task success, tool-call correctness, cost, recovery and prompt-injection resistance.
- Primary sources: Schick et al., *Toolformer: Language Models Can Teach Themselves to Use Tools* (2023), https://arxiv.org/abs/2302.04761 ; Yao et al., *ReAct: Synergizing Reasoning and Acting in Language Models* (2022), https://arxiv.org/abs/2210.03629

### 7. Evaluation, robustness and safety
- Study benchmark design, held-out test sets, data contamination, calibration, adversarial evaluation, factuality, bias, privacy leakage and capability-specific safety tests.
- GhostCorp action: create a versioned evaluation suite before major training changes. Report task-level results and confidence intervals where appropriate; never collapse all capability and safety evidence into one vanity score. Block releases on critical regressions.

## Research-to-implementation process

For each candidate technique:

1. Write a one-page research card: paper, authors, date, mechanism, assumptions, evidence, known limitations and license.
2. Identify what is reusable as a general method and what is implementation-specific or protected by a license.
3. Define a falsifiable hypothesis and baseline.
4. Implement the smallest experiment in an isolated branch or research module.
5. Use a versioned, rights-cleared dataset with train/validation/test separation.
6. Fix the compute budget before running; record hardware, runtime, tokens, memory and energy/cost where measurable.
7. Run repeatable experiments with fixed seeds and multiple seeds when feasible.
8. Publish metrics, artifacts, failure cases and limitations internally.
9. Promote a method into the Jarvis architecture only when it produces measurable gains and passes safety, privacy and maintainability review.

## Proposed GhostCorp research workstreams

- **GC-ARCH:** architecture and attention experiments.
- **GC-TOKEN:** tokenizer/vocabulary design and language coverage.
- **GC-DATA:** data rights, curation, deduplication and dataset quality.
- **GC-PRETRAIN:** pretraining objectives, optimization and scaling experiments.
- **GC-ALIGN:** instruction tuning and preference alignment.
- **GC-MEMORY:** retrieval, long-term memory, provenance and temporal knowledge.
- **GC-REASON:** planning, tool-use and verifier research.
- **GC-EVAL:** benchmarks, regression tests, robustness and safety.
- **GC-SYSTEMS:** efficient training, checkpointing, inference and hardware profiling.

These workstreams are research areas, not nine separate models or nine claims of completed capability. They should feed one governed GhostCorp-native model and its supporting systems.

## First experiments after the M1 baseline

1. Verify the current tiny model's training, checkpoint reload and test behavior.
2. Add a real held-out validation path and report initial versus final loss.
3. Compare byte tokenization with a GhostCorp-trained subword tokenizer on compression, vocabulary size, multilingual coverage and downstream loss.
4. Compare a small causal Transformer with at least one simpler baseline under equal parameter/compute budgets.
5. Add dataset manifests, duplicate detection and train/eval contamination checks.
6. Add an instruction-tuning experiment only after the base training pipeline and evaluation suite are reliable.
7. Add retrieval and tool-use as independently evaluated systems, not shortcuts presented as neural learning.

## Ownership, licensing and integrity

- Do not use third-party pretrained weights as the Jarvis model.
- Do not copy proprietary source code or datasets. Follow paper licenses, software licenses, dataset terms and attribution requirements.
- Reproducing a published algorithm from its description is different from copying a licensed implementation or model checkpoint; review each case.
- Use public, licensed, consented or GhostCorp-created data with documented provenance.
- Keep external model comparisons isolated and optional. They are not runtime dependencies and receive no private GhostCorp data.
- A model is GhostCorp-native only when its architecture/configuration, initialization, training runs, dataset lineage, checkpoints and release process are auditable.

## Primary reading list

- Vaswani et al. (2017), Transformer: https://arxiv.org/abs/1706.03762
- Devlin et al. (2018), BERT: https://arxiv.org/abs/1810.04805
- Kaplan et al. (2020), scaling laws: https://arxiv.org/abs/2001.08361
- Brown et al. (2020), few-shot language models: https://arxiv.org/abs/2005.14165
- Lewis et al. (2020), retrieval-augmented generation: https://arxiv.org/abs/2005.11401
- Ouyang et al. (2022), instruction tuning with human feedback: https://arxiv.org/abs/2203.02155
- Yao et al. (2022), ReAct: https://arxiv.org/abs/2210.03629
- Schick et al. (2023), Toolformer: https://arxiv.org/abs/2302.04761
- Rafailov et al. (2023), direct preference optimization: https://arxiv.org/abs/2305.18290
