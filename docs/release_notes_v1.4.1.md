# AutoPort Phase 0/I v1.4.1 patch release

**Date:** 22 December 2026

## Scope

This is a documentation/evidence-ledger patch. The executable schema, Python validator, Lean model, Z3 encoder, fixtures, and CI workflow are unchanged from v1.4. No new formal or runtime result is claimed.

## Evidence corrections

- MLX-LM PR #1632 is merged, but issue #1845 reports residual `ArraysCache` graph growth on the `BatchGenerator` decode path.
- Issue #1871 is related evidence from a fork/development baseline; it is not a clean reproduction on an unmodified current-upstream release.
- PR #1642 is closed and unmerged. Do not describe it as an upstream fix.
- Issue #2196 reports a distinct `BatchKVCache.offset` graph issue. PR #2200 is an open proposed fix; its full macOS/Apple-Silicon test suite is pending.
- PR #2023 is an open `ArraysCache` finalization proposal and does not address the separate `BatchKVCache` issue.
- BioEmu2-MLX's public model card documents `MLX_ENABLE_TF32=0` for strict FP32 parity. Its `research/02_mlx_kernels_m5.md` note reports a first-run 0.55x bf16-affine row result, attributed by the project to FP16 weights with BF16 activations. That is a workload-specific author report, not an AutoPort or LLM-conversion result; pin the repository commit before using it as a stable evidence record.

## Local verification

The original v1.4 package was extracted from its ZIP and tested: `pytest -q` reported **13 passed, 1 skipped**. The skipped test requires Z3, unavailable in the authoring environment. Python compilation and JSON Schema checks are also required before release repackaging. Lean/Lake and Z3 execution remain pending CI.

## Not implemented

This package remains a plan/control-plane scaffold. It does not parse GGUF/Safetensors, transform model weights, implement quantized layouts, run MLX kernels, or establish long-generation stability.
