# AutoPort v1.4 reconciliation and Phase 0/I release notes

**Review date:** 22 December 2026  
**Status:** documentation reconciliation complete; Phase 0/I control-plane starter supplied; Lean/Z3 execution pending CI.

## Document reconciliation

The four v1.4 DOCX files retain the v1.3 evidence discipline while restoring source-backed findings that were over-dismissed. External measurements are labelled as external author reports; synthetic scripts are labelled as synthetic; mathematical claims are scoped to their stated algebra; and AutoPort results are not inferred from any upstream benchmark.

The runtime review distinguishes:

- MLX-LM PR #1632: merged ArraysCache graph-bounding change.
- MLX-LM PR #1642: closed but unmerged proposal; not an upstream fix.
- MLX-LM issue #1845: open report of residual ArraysCache graph growth through BatchGenerator after #1632.
- MLX-LM issue #2196: open report of a distinct BatchKVCache offset graph issue.
- MLX-LM PR #2023: open ArraysCache finalization proposal; it does not address the distinct BatchKVCache report.

These are upstream reports, not defects reproduced by AutoPort. They are required test cases before making long-generation stability claims.

The canonical route outcome labels are:

- `DIRECT_LOAD_VALIDATED`
- `UPSTREAM_COMMIT_VALIDATED`
- `ARCHITECTURE_PORT_VALIDATED`
- `REPRESENTATION_MIGRATION_VALIDATED`
- `COMBINED_MIGRATION_VALIDATED`

## Phase 0/I scope

Implemented in this starter:

- `autoport-plan/v1` JSON schema, Python reference checker, and plan SHA-256 reporting.
- Dense one-to-one `COPY`, `TRANSFORM`, and `DROP` mapping validation.
- Checked U64 extents, dense byte counts, overlap, mapping coverage, COPY equality, and resource-budget checks.
- Lean `PlanWellFormed` model and executable plan checker.
- Z3 bit-vector arithmetic checker for concrete tensor extent, dense byte-count, and resource-budget obligations.
- A cross-runtime harness that runs Python and Lean against the same positive and negative fixture bytes and emits a hash-bound JSON verdict report.
- Fixed-seed scripts for the supplied FP16 bias, synthetic Q4_K, and synthetic RoPE experiments.

Explicitly not implemented: GGUF/Safetensors parsing, quantized block handlers, tensor split/fusion/sharding, tied/aliased weights, model conversion, tokenizer parity, MLX kernels, runtime acceptance, or a proof that implementation code refines a plan.

## Local verification performed

- `pytest -q`: **13 passed, 1 skipped**. The skipped test requires Z3, which is not installed in the authoring environment.
- `python -m compileall -q src tests experiments scripts`: passed.
- JSON Schema draft 2020-12 meta-schema check: passed; all three fixture JSON documents pass structural schema validation.
- Python positive fixture: accepted with plan SHA-256 recorded.
- Python negative mapping and over-budget fixtures: both rejected with exit code 1.
- Numeric reproduction script: reproduces the supplied FP16 limits, zero sampled Q4_0 affine error, Q4_K FP16/BF16/requant values, and RoPE synthetic differences.
- DOCX files: rendered to PNGs and visually reviewed; all four documents have static contents entries and versioned footers.

## Pending execution / release gates

- Lean/Lake are not installed locally; `lake build` and `lake exe plancheck` have not been run.
- Z3 is not installed locally; the Z3-specific unit test and `autoport verify` have not been run.
- CI pins Python 3.12.8, Lean 4.37.1, Z3 Python wheel 5.5.0.0, pytest 8.4.2, and jsonschema 4.26.0. CI must demonstrate Python/Lean fixture agreement and produce the solver evidence artifacts before these checkers can be described as executed.
- No Apple Silicon/MLX model conversion or runtime test was performed. The scaffold's runtime target is still unpinned; Phase I tests the plan/control-plane layer only.
