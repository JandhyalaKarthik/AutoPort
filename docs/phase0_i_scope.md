# Phase 0/I implementation scope and exit gates (v1.4.2)

## Phase 0 — deterministic contract and provenance baseline

Deliver a canonical plan format, strict parser, immutable input hashes, deterministic plan checker, typed evidence report, and pinned CI environment. No candidate code executes and no model-provided template is rendered.

Exit gate: positive and negative fixtures; exact JSON bytes hashed; duplicate-key and unknown-key rejection; canonical text boundaries; Python and Lean agree on all acceptance/rejection fixtures; Z3 returns `unsat` when asked for a counterexample to each accepted arithmetic obligation.

## Phase I — dense migration-plan control plane

Implement only dense one-to-one tensor dispositions. Prove/check: non-empty inventories; tensor extents in common source/target artifact address spaces; dense shape byte lengths; unique source/target names; total source disposition; required-target coverage; no target assigned twice; explicit drop reasons; exact COPY equality; source/target artifact-size consistency; artifact-footprint lower bounds; and bounded aggregate resource sums. Text uses a cross-runtime ASCII boundary-whitespace rule, and JSON object keys are strict (duplicates and unknown keys rejected). The pinned Lean 4.37.1 parser rejects duplicate object keys; the Python reference parser independently rejects them at the raw JSON decoding boundary.

Resource accounting is a declared aggregate artifact-footprint envelope, not peak RAM/GPU memory: input covers the source artifact, output covers the target artifact, staging may be zero, and their sum must fit budget. JSON Schema is a structural prefilter; semantic plan acceptance requires the Python/Lean invariants and the concrete Z3 arithmetic obligations.

Exit gate: Python reference tests pass; Lean executable validates/rejects the same fixture bytes; Z3 arithmetic obligations pass; all generated SMT-LIB is retained with the evidence report; CI produces a machine-readable run summary with plan hashes and explicit overall status. No model acceptance verdict is emitted.

## Deferred

Quantized blocks and superblocks, fused/split tensors, shared/tied weights, aliases, shards, tokenizer/chat-template semantics, RoPE/normalization transforms, model implementations, differential logits, caches, Metal kernels, and model-level resource qualification are outside this first contract. They require separate schema versions and test obligations.

Before a runtime-stability claim, add distinct long-decode regressions for `ArraysCache` hybrid/SSM layers through `BatchGenerator` (including the residual path reported in MLX-LM #1845; treat #1871 as a related fork/development-baseline report) and `BatchKVCache` full-attention layers (issue #2196; open proposed fix #2200). Do not use `mx.get_active_memory()` alone as a Metal-object leak detector. Record object counts where instrumented, byte counters, process physical footprint, completion length, and pinned macOS/MLX/MLX-LM versions. These are upstream/contributor reports, not AutoPort reproductions.
