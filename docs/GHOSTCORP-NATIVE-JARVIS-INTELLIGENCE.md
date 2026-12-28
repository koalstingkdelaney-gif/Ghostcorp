# GhostCorp-native Jarvis intelligence

**Status:** engineering contract and implementation target. This document supersedes any conflicting model-provider language in the older Jarvis master specification, including optional third-party providers as Jarvis's underlying intelligence.

## 1. Non-negotiable ownership rule

Jarvis is a GhostCorp-created AI system. Its core intelligence model must be designed, trained, evaluated, versioned and released by GhostCorp. The model's trainable weights must originate from GhostCorp-controlled initialization and GhostCorp training runs. A third-party pretrained model, hosted chatbot, commercial API or open-weight checkpoint must not be substituted as Jarvis's brain, even when self-hosted, renamed, wrapped or routed through a GhostCorp API.

This rule applies to the default runtime, development runtime, production runtime and fallback behavior. If the GhostCorp model is unavailable, Jarvis must report that it is unavailable or enter a clearly labeled non-generative degraded mode. It must never silently fall back to another provider.

GhostCorp may use ordinary software infrastructure and libraries (for example Python, PyTorch, database engines, HTTP frameworks, compilers and operating systems). Using a framework to implement and train GhostCorp's own model does not make the model somebody else's AI. Model architecture, training configuration, data lineage, initialization, checkpoints, weights, evaluations and release decisions remain under GhostCorp control.

## 2. Intelligence is more than an API

The following are separate first-party subsystems with explicit contracts:

1. **Model research and architecture:** model design, parameterization, tokenizer interface, context handling and versioned configurations.
2. **Tokenizer:** GhostCorp-owned vocabulary-building, encoding, decoding, normalization and round-trip tests.
3. **Training data pipeline:** lawful acquisition, permission/license tracking, deduplication, quality filtering, safety filtering, provenance and dataset versioning.
4. **Training runtime:** deterministic configuration, initialized weights, optimizer/scheduler, checkpoints, resume support, resource limits and reproducible run manifests.
5. **Inference runtime:** load only approved GhostCorp checkpoints, enforce resource limits, expose structured generation and report exact model/checkpoint identity.
6. **Reasoning and planning:** task decomposition, plan representation, uncertainty tracking, tool selection, validation and independent result checks. These capabilities must be measured, not asserted.
7. **Memory and retrieval:** persistent records with provenance, permissions, retention and audit. Retrieval or conversation storage is not model training and must not be described as weight learning.
8. **Evaluation and safety:** held-out benchmarks, regression tests, calibration, hallucination/error measurement, safety tests, red-team tests and release gates.
9. **First-party interfaces:** GhostCorp APIs and clients for web, Android, VR and authorized agents. APIs expose GhostCorp intelligence; they are not the intelligence itself.

## 3. Model development strategy

Start with a small, transparent, train-from-scratch language model that proves the complete lifecycle. It is a research milestone, not a claim that a tiny model can immediately match frontier systems.

The first vertical slice should:
- define a compact, documented tokenizer and vocabulary format;
- define a small causal language-model architecture in a supported tensor framework;
- initialize all trainable weights from a recorded GhostCorp seed/configuration;
- train only on a small, rights-cleared, versioned dataset;
- save and reload a GhostCorp checkpoint with a manifest and cryptographic hash;
- run deterministic smoke inference and a held-out evaluation;
- demonstrate that changing training data or steps changes the resulting checkpoint and evaluation in a measurable, reproducible way;
- reject unknown, unapproved or externally sourced checkpoints from the Jarvis-native runtime.

Scale model size only after measuring available compute, memory, training throughput, dataset quality and evaluation gains. No plan may assume unlimited free compute, unlimited API credits or that an Android phone can train a frontier-scale model. Use free/hosted resources only within their published limits and terms; obtain explicit authorization before paid compute or external contributor workloads.

## 4. Data rights and provenance

Every dataset and evaluation corpus must record:
- source and acquisition method;
- owner or publisher and access date;
- license, permission or other documented basis for use;
- allowed purposes, redistribution limits and attribution obligations;
- language, domain, approximate size and known quality limitations;
- filtering, deduplication and transformation versions;
- personal-data and sensitive-data screening;
- dataset hash and immutable version identifier.

Do not train on stolen, leaked, private, classified or unlawfully obtained material. Do not ingest credentials, secrets or private customer records into general model-training corpora. Respect opt-outs, deletion duties and applicable retention obligations. Keep evaluation data separate from training data to reduce leakage.

## 5. Independence and external tools

Third-party AI models are not Jarvis. The Jarvis-native inference path must not call OpenAI, Anthropic, Google, xAI, OpenRouter, hosted inference APIs or another model provider.

Non-AI integrations may still connect to authorized external services for ordinary business operations, data retrieval, communications or developer workflows. They must be separated from the intelligence runtime, permissioned, audited and unable to replace the model. If external AI is ever considered for a benchmark, it must be a separately labeled, opt-in research comparison outside the Jarvis runtime; it is not a dependency and must not receive private GhostCorp data.

The model registry must distinguish:
- `ghostcorp_native`: eligible for Jarvis inference only after native provenance and release checks;
- `external_reference`: research/benchmark metadata only, never eligible for Jarvis inference;
- `unverified`: blocked from execution.

## 6. Reasoning, memory and learning boundaries

Jarvis's planner may propose multi-step plans, but execution must remain within explicit tool permissions, resource quotas and approval gates. Tool results are untrusted inputs and must be validated. High-impact actions require owner approval.

Memory stores facts, decisions, task state and retrieved knowledge with source, timestamp, confidence, scope and retention. Memory updates do not automatically update model weights. Weight changes require a separately approved training run, dataset manifest, evaluation, checkpoint review and release process. No autonomous self-modification of production weights.

## 7. Security and operational controls

- Default deny for model loading, training jobs, dataset access and tool execution.
- No secrets in prompts, training corpora, checkpoints, logs or public artifacts.
- Isolate training and inference processes; bound CPU, RAM, GPU, disk, runtime and network access.
- Do not allow the model to execute arbitrary code or access the host directly.
- Keep tool execution outside the model process and require schema validation and policy checks.
- Record model version, checkpoint hash, tokenizer version, dataset manifest, training run ID and evaluation report for each release.
- Provide rollback to a previously approved GhostCorp checkpoint.
- Keep owner pause, cancellation, audit and resource limits effective even if inference fails.

## 8. Milestones and acceptance criteria

### M0: ownership and repository contract
- Conflicting provider-as-brain language is superseded.
- Existing AI catalog and local gateway are documented accurately as catalog/gateway foundations, not proof of a GhostCorp-trained model.
- No existing external connector is silently relabeled as Jarvis intelligence.

### M1: train-from-scratch proof
- Tokenizer, model architecture, training loop, checkpoint format and inference path are implemented.
- A tiny model is trained from newly initialized weights on a rights-cleared toy corpus.
- A fresh process reloads the checkpoint and produces valid output.
- Tests verify deterministic tokenization, tensor shapes, checkpoint integrity, training loss behavior, inference limits and rejection of external checkpoints.
- Report actual parameter count, dataset size, compute used, elapsed time, hardware and limitations.

### M2: useful domain model
- A documented, rights-cleared domain dataset and held-out evaluation set exist.
- Training and evaluation are reproducible.
- Improvement is demonstrated against the M1 baseline without test-set leakage.
- Safety and refusal behavior are evaluated.

### M3: reasoning and memory
- Planner, task state, memory retrieval, provenance and tool validation are integrated with the existing GhostCorp backend.
- Tests cover prompt injection, untrusted tool output, permission boundaries, stale memory and audit trails.
- Memory updates are distinct from model-weight updates.

### M4: governed scale-up
- Training infrastructure is sized from measured workloads.
- Model releases are versioned, signed or hash-verified, evaluated and reversible.
- Multi-agent workers share the approved native inference service under quotas; agent count is not misrepresented as independent model instances.
- No external model fallback exists.

A milestone is complete only when code, tests, evaluation artifacts, documentation and runtime evidence exist. A specification or prototype alone is not a deployed intelligence system.

## 9. Current repository baseline

The existing `app/ai_intelligence.py` is an owner-controlled AI model/provider catalogue. It does not implement a neural network or train model weights. The existing `app/model_gateway.py` is a loopback local inference adapter for an Ollama-compatible service. A local endpoint does not prove that its model was created by GhostCorp. The existing agent runtime, lifecycle, workspace, memory and governance components can be reused as supporting infrastructure after their contracts are verified.

The immediate engineering priority is the M1 train-from-scratch proof, followed by integration through a separate native inference interface. Do not replace the existing backend or claim that Jarvis already has custom intelligence.
