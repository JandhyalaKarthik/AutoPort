# AutoPort Phase 0/I Scaffold (v1.4.2)

This repository is the first executable control-plane slice of AutoPort. It is intentionally **not** a model converter and does not yet load MLX, GGUF, Safetensors, tokenizers, or model weights.

## What is implemented

- A canonical JSON migration-plan contract (`schemas/migration-plan-v1.schema.json`).
- A deterministic Python reference validator for dense, one-source-to-one-target mapping plans.
- A Z3 checker that proves concrete widened-bit-vector obligations for every tensor extent, dense shape byte count, artifact-footprint lower bounds, and the declared aggregate resource budget.
- A Lean 4 executable that strictly checks JSON object key sets before decoding, checks the same structural/mapping/resource invariants, and connects its executable `decide` check to the stated `PlanWellFormed` proposition.
- Positive and negative fixtures, unit tests, pinned toolchain files, and CI commands.
- A cross-runtime harness that runs Python and Lean on identical fixture bytes, compares acceptance/rejection verdicts, and records the SHA-256 of every fixture in a machine-readable artifact.
- Isolated reproduction scripts for the FP16 power-of-two bias bounds and the supplied synthetic Q4_K / RoPE experiments.

## Deliberate Phase I scope limits

The plan checker handles **dense tensors only** and **one-to-one COPY / TRANSFORM / DROP dispositions**. It does not yet model quantized block layouts, splitting, concatenation, fusion, sharding, aliasing, tied weights, sparse tensors, or cross-layer storage. Those must be added as explicit schema variants with their own arithmetic and Lean/Z3 obligations. A quantized tensor is rejected by this initial schema rather than silently treated as dense.

The checker validates a plan; it does not prove that a Python/C++/Metal implementation refines that plan, that a kernel is numerically correct, that a tokenizer is equivalent, or that a model runs correctly. There is no model load / conversion path in this scaffold. The pinned Lean 4.37.1 parser rejects duplicate object keys (a behavior added in Lean 4.36); Python independently rejects duplicates with an object-pairs hook and explicitly requires UTF-8 bytes.

## Normative v1 plan semantics

- Source and target tensor inventories are both non-empty. Every source tensor has the declared source artifact size; every target tensor shares one target-artifact byte-offset address space. Tensor extents are half-open byte ranges `[offset_bytes, offset_bytes + byte_length)` and must fit their respective artifact.
- `COPY` preserves dense shape, element width and byte length. `TRANSFORM` names one target but does not assert numerical equivalence. `DROP` has an empty target name and a non-empty reason. Each source has exactly one disposition; every target has exactly one non-DROP assignment. Required-target names are a unique subset of the target inventory and may be empty when no target is designated mandatory.
- Non-empty text fields may contain interior whitespace but must not begin or end with ASCII space, tab, LF, CR, form-feed or vertical-tab. Duplicate JSON object keys and unknown object keys are rejected before semantic acceptance.
- Resource fields are an **aggregate artifact-footprint declaration**, not a peak-RAM, GPU-memory or runtime-performance measurement. `input_bytes >= source.file_size_bytes`; `output_bytes >= the common target tensor file_size_bytes`; `staging_bytes` may be zero for a streaming/no-staging plan; and `input_bytes + staging_bytes + output_bytes <= budget_bytes`. All quantities are U64 and the sum is evaluated in a widened 66-bit domain.
- JSON Schema checks local structure and simple field constraints. Cross-array coverage, common file-size address spaces, lower-bound relations and arithmetic are semantic invariants checked by Python and Lean; Z3 independently checks the concrete arithmetic obligations. A JSON Schema pass alone is not plan acceptance.

## Toolchain pins

- Python: 3.12
- Lean: `leanprover/lean4:v4.37.1`
- Z3 Python wheel: `z3-solver==5.5.0.0`
- pytest: `pytest==8.4.2`

These are reproducibility pins, not claims that they are the newest versions. CI is the canonical environment. The authoring container used for this deliverable did not have Lean, Lake, or Z3 installed and had no package-index network access; therefore **Lean and Z3 execution are pending CI**. Python reference tests are run locally and reported in the release note.

## Run locally

```bash
python -m pip install -e ".[dev]"

# Python schema / invariant checks
python -m autoport.cli validate --plan examples/valid_plan.json

# Z3 arithmetic checks + SMT-LIB evidence
python -m autoport.cli verify --plan examples/valid_plan.json --out artifacts/valid_plan_evidence.json

# Negative fixture must fail
python -m autoport.cli validate --plan examples/invalid_resource_budget.json

# Lean structural/mapping check
lake build
lake exe plancheck examples/valid_plan.json
lake exe plancheck examples/invalid_mapping.json   # expected non-zero exit
python scripts/cross_runtime_check.py --out artifacts/cross_runtime.json

# Tests
pytest -q
```

`verify` writes the exact plan SHA-256, overall result, Z3 version, and individual solver outcomes. `artifacts/*.smt2` are generated on execution; the solver checks are fail-closed if Z3 is missing. `scripts/cross_runtime_check.py` exercises positive and negative contract fixtures, strict-parser adversarial inputs, and the Z3 verification path for accepted inputs.

## Acceptance policy

Do not label any model `*_VALIDATED` from this scaffold. These are route outcome names reserved for the complete acceptance pipeline. This repository's successful result is only `PLAN_WELL_FORMED` / `ARITHMETIC_OBLIGATIONS_PROVED` for the supplied plan bytes.

## v1.4.2 formal-contract patch

This release tightens the v1 Phase 0/I contract: non-empty inventories; common target-file address space; duplicate-key and unknown-key rejection; canonical boundary whitespace; resource lower bounds tied to source/target artifact sizes; explicit aggregate-footprint semantics; improved CLI result states; and expanded cross-runtime regression coverage. It does not expand beyond dense one-to-one plans and does not add model conversion or runtime validation.

## Next implementation slices

1. Add a bounds-checked metadata-only parser for one pinned input format; fuzz it before adding native loaders.
2. Add quantized block contracts with exact GGML block layouts and dedicated decoders.
3. Add a real tensor inventory and semantic mapping for one pinned model pair.
4. Add independent source/target weight and layerwise numerical oracles.
5. Add macOS/Metal runtime qualification, including object-count telemetry for both `ArraysCache` and `BatchKVCache` paths.