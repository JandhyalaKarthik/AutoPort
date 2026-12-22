# AutoPort Phase I Plan Contract v1 (normative; v1.4.2 implementation)

**Status:** Normative contract for the Phase 0/I dense one-to-one plan checker.  
**Scope:** Metadata validation only. This contract does not convert, load, or execute a model.

## 1. Acceptance layers

A plan is accepted only when all of the following hold:

1. The input is valid UTF-8 JSON with no duplicate object keys.
2. Every JSON object has exactly the keys defined by the schema; unknown and missing keys are rejected.
3. JSON Schema Draft 2020-12 structural validation passes.
4. The Python reference validator accepts all semantic invariants below.
5. The Lean checker accepts the same serialized bytes and its `PlanWellFormed` predicate holds.
6. Z3 reports `unsat` for the negation of every concrete arithmetic safety obligation generated from that plan.

The cross-runtime harness must use the exact same bytes for Python and Lean and record SHA-256 for each fixture. A successful JSON Schema check alone is not plan acceptance. A Python-only pass is not formal verification.

## 2. JSON and string canonicalization

- Encoding is UTF-8. Invalid UTF-8 and malformed JSON are rejected. Python decodes the raw bytes with strict UTF-8 before parsing; UTF-16/UTF-32 JSON byte streams are not accepted.
- Duplicate object keys are rejected at every nesting depth. Python uses `object_pairs_hook`; Lean 4.37.1's parser rejects duplicate object keys (Lean 4.36 release change #15628).
- Unknown fields are rejected at every object depth. Root, source, target, resources, tensor and mapping objects each have exact key sets.
- Required non-empty text values must not begin or end with ASCII space (U+0020), tab (U+0009), LF (U+000A), CR (U+000D), form feed (U+000C), or vertical tab (U+000B). Interior whitespace is allowed.
- The boundary rule applies to `plan_id`; `source.format` and `source.revision`; `target.runtime`, `target.version`, and `target.platform`; tensor `name`; mapping `source_name`; non-empty mapping `target_name` and `reason`; and every `required_target_names` item.
- `source.file_sha256` is exactly 64 lowercase hexadecimal characters.
- Integer fields reject booleans and must be in the unsigned 64-bit range. Positive dimensions and `element_bytes` must be in `[1, U64_MAX]`.

## 3. Tensor representation and address spaces

Phase I supports dense tensors only.

For each tensor `t`:

- `1 <= len(t.shape) <= 8`.
- Every dimension and `element_bytes` is positive.
- `byte_length = element_bytes * product(shape)` and the product must fit U64.
- Its occupied byte interval is the half-open interval `[offset_bytes, offset_bytes + byte_length)`.
- The interval end must be `<= file_size_bytes` and `<= U64_MAX`.
- Intervals for tensors in the same artifact may not overlap.

Both `source_tensors` and `target_tensors` must be non-empty. Every source tensor's `file_size_bytes` equals `source.file_size_bytes`. Every target tensor shares one common `file_size_bytes`; target offsets therefore refer to one target-artifact address space. The v1 schema does not model multiple target shards.

## 4. Mapping relation

Let `S` be the set of source tensor names and `T` the set of target tensor names.

- Every source name occurs in exactly one mapping.
- Every target name occurs in exactly one mapping whose disposition is not `DROP`.
- Duplicate source dispositions and duplicate target assignments are rejected.
- `COPY` requires exact equality of `shape`, `element_bytes`, and `byte_length` between the mapped source and target. This is a metadata condition; it does not prove that the bytes were copied.
- `TRANSFORM` assigns a source to one target but makes no claim that the transform is correct or numerically equivalent.
- `DROP` requires `target_name == ""` and a non-empty canonical `reason`.
- `required_target_names` is a unique subset of `T`. It may be empty when no target is designated mandatory.
- Splitting, fusion, many-to-one, one-to-many, aliasing, tied weights, and sharding are outside v1 and must fail closed rather than be inferred.

## 5. Resource accounting

The four resource fields are U64 byte quantities. They define an **aggregate artifact-footprint envelope**, not peak resident memory, GPU memory, allocator scratch, or runtime telemetry.

- `input_bytes >= source.file_size_bytes`.
- `output_bytes >= common target tensor file_size_bytes`.
- `staging_bytes` may be zero when the plan declares no staging artifact.
- `input_bytes + staging_bytes + output_bytes <= budget_bytes`.

The sum of three U64 quantities is checked in 66 bits. Since `3 * (2^64 - 1) < 2^66`, 66 bits are sufficient to represent the mathematical sum without wraparound. `budget_bytes` itself remains U64.

## 6. Checker responsibilities and proof strength

| Layer | Responsibility | What it does not establish |
|---|---|---|
| JSON Schema | Local types, required keys, simple bounds, enums, string patterns, non-empty arrays | Cross-array coverage, common target file size, resource arithmetic |
| Python | Strict raw JSON parsing, semantic reference validator, mapping and address-space invariants | Converter refinement or runtime correctness |
| Lean | Strict object-key preflight, typed decoding, `PlanWellFormed`, executable `decide` check, `checkPlan_sound` theorem | That external parser/converter/runtime implementations obey the plan |
| Z3 | Concrete widened bit-vector obligations for accepted plan constants | Universal theorem over all possible plans or correctness of the encoded model itself |
| Cross-runtime harness | Same fixture bytes and hashes; matching Python/Lean verdicts; Z3 verification invocation | Model execution, numerical parity, or platform qualification |

Z3 widths:

- Extent: 65 bits for `offset_bytes + byte_length`.
- Dense shape product: `64 * (rank + 1)` bits, enough for at most nine U64 factors (eight dimensions and element width).
- Aggregate resource sum: 66 bits for three U64 quantities.

For each accepted concrete plan, the harness asks Z3 to show that the negation of each encoded safety predicate is unsatisfiable. These are ground, per-plan checks. Lean's `checkPlan_sound` theorem states that when the executable Boolean checker returns true, the encoded Lean proposition `PlanWellFormed` holds. Neither result proves that a real converter, tokenizer, model runtime, kernel, or Metal resource lifecycle conforms to the plan.

## 7. CLI result states

- `PLAN_WELL_FORMED`: Python semantic validation passed (`validate`).
- `PLAN_WELL_FORMED_AND_ARITHMETIC_OBLIGATIONS_PROVED`: Python validation passed and every Z3 obligation returned `unsat` (`verify`).
- `REJECTED`: the plan is malformed or violates the Python semantic contract.
- `ARITHMETIC_CHECK_FAILED`: Z3 returned `sat` or `unknown` for at least one negated safety obligation.
- `VERIFICATION_UNAVAILABLE`: Python accepted the plan, but Z3 is not installed.
- `VERIFICATION_ERROR`: an unexpected solver/runtime error prevented verification.

The CLI must not report a Z3-unavailable plan as semantically rejected, nor report it as formally verified.

## 8. Pinned release gate and current evidence

CI pins Python 3.12.8, pytest 8.4.2, jsonschema 4.26.0, z3-solver 5.5.0.0, and Lean 4.37.1. The release gate runs the Python suite, Z3 verification, Lean build, positive and negative fixture checks, and the cross-runtime harness. It retains machine-readable reports and SMT-LIB artifacts.

The v1.4.2 authoring environment used Python 3.13.5 and did not have Z3, Lean or Lake installed. Its local Python suite reported 27 passed and 1 Z3-dependent test skipped; schema and Python compile checks passed. These local results do not satisfy the pinned CI gate. Until pinned CI logs exist, status remains **formal and cross-runtime execution pending**.

## 9. Explicit non-claims and deferred scope

The plan checker does not verify that a file's actual size or SHA-256 matches the declared metadata, that COPY bytes were copied, that TRANSFORM is mathematically or numerically correct, that tokenizers or inference states are equivalent, or that a model loads or runs. Quantized block layouts, sparse layouts, tensor splitting/fusion, model-level semantics, numerical oracles, tokenizer parity, cache stability, Metal execution, and runtime resource qualification require later schema versions and independent tests.
