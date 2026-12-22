# AutoPort Phase 0/I v1.4.2 formal-contract patch

**Date:** 22 December 2026  
**Release type:** Semantic contract correction and regression expansion

## Correctness changes

- Require non-empty source and target tensor inventories in Python and Lean; require a non-empty mapping inventory.
- Reject duplicate JSON keys in Python at all object depths; Lean 4.37.1's parser also rejects duplicate keys. Reject unknown keys in Python and through Lean's explicit exact-key preflight.
- Apply one ASCII boundary-whitespace policy to non-empty text fields across schema, Python and Lean.
- Require all target tensors to share one target-file byte-offset address space.
- Define resource fields as an aggregate artifact-footprint envelope, not peak memory. Require input bytes to cover the source artifact and output bytes to cover the target artifact; permit zero staging; require the widened sum to fit budget.
- Extend Z3 obligations to cover source/target footprint lower bounds and the aggregate budget; remove the unused width variable.
- Distinguish semantic rejection, failed arithmetic checks, unavailable Z3 and unexpected verification errors in CLI reports.
- Expand the cross-runtime fixture set to include empty inventories, duplicate/unknown keys, whitespace boundaries, target file-size mismatch, source size mismatch, overlaps and resource under-declaration. The harness hashes and sends the same fixture bytes to Python and Lean and invokes Z3 for the positive plan.
- Add installable `[dev]` dependencies and a normative standalone plan-contract document.
- Rebuild the release ZIP from a clean allowlisted file set, excluding caches and bytecode.

## Local verification performed

- `PYTHONPATH=src python -m pytest -q`: **27 passed, 1 skipped**. The skipped test requires Z3.
- Python `compileall`: passed in the authoring environment (Python 3.13.5).
- JSON Schema Draft 2020-12 schema check and structural fixture checks: passed.
- Positive Python CLI validation: `PLAN_WELL_FORMED`.
- All 14 negative JSON fixtures: rejected by Python CLI.
- Python `verify`: correctly returns `VERIFICATION_UNAVAILABLE` (exit 3) because Z3 is not installed; it preserves `python_reference_check=PLAN_WELL_FORMED` rather than mislabeling the plan rejected.

## Pending release gates

The authoring environment does not contain Python 3.12.8, Lean/Lake 4.37.1, or Z3 5.5.0.0. Therefore the pinned Python environment, Lean compilation/execution, actual Z3 solver outcomes, and the 15-fixture Python/Lean/Z3 cross-runtime harness remain **pending CI**. Do not claim formal verification until those jobs pass and their reports/SMT-LIB artifacts are retained.

## Scope remains unchanged

This is still a plan/control-plane scaffold. It does not parse GGUF/Safetensors, transform model weights, load models, implement quantized layouts, run MLX kernels, establish tokenizer parity, or qualify MLX-LM cache/Metal long-generation behavior.
