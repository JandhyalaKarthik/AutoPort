from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation
from dataclasses import dataclass
from pathlib import Path
from typing import Any

U64_MAX = (1 << 64) - 1
ROUTES = {"A1", "A2", "B", "C", "BC"}
DISPOSITIONS = {"COPY", "TRANSFORM", "DROP"}
ASCII_WHITESPACE = " \t\n\r\f\v"


def _canonical_text(value: str) -> bool:
    """Non-empty text with no ASCII whitespace at either boundary.

    Interior whitespace is allowed. This deliberately defines a small,
    cross-runtime canonicalization rule instead of relying on locale/Unicode
    trimming behavior that differs among parsers and languages.
    """
    return bool(value) and value[0] not in ASCII_WHITESPACE and value[-1] not in ASCII_WHITESPACE


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PlanError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_non_json_constant(value: str) -> None:
    raise PlanError(f"non-standard JSON numeric constant is forbidden: {value}")


def _normalize_integral_numbers(value: Any) -> Any:
    """Normalize exact integral JSON decimals to Python ints, like Lean's Nat decoder.

    Decimal exponents requiring more than 20 decimal places are left unnormalized
    and rejected by the integer field validator. All accepted values are U64.
    """
    if isinstance(value, Decimal):
        if not value.is_finite():
            return value
        if value == 0:
            return 0
        exponent = value.as_tuple().exponent
        if exponent >= 0 or (exponent < 0 and -exponent <= 20):
            if value == value.to_integral_value() and abs(value) <= U64_MAX:
                return int(value)
        return value
    if isinstance(value, list):
        return [_normalize_integral_numbers(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalize_integral_numbers(item) for key, item in value.items()}
    return value


class PlanError(ValueError):
    """The serialized plan is malformed or violates the Phase I contract."""


@dataclass(frozen=True)
class Tensor:
    name: str
    storage_kind: str
    shape: tuple[int, ...]
    element_bytes: int
    offset_bytes: int
    byte_length: int
    file_size_bytes: int


@dataclass(frozen=True)
class Mapping:
    source_name: str
    target_name: str
    disposition: str
    reason: str


@dataclass(frozen=True)
class Plan:
    raw: dict[str, Any]
    source_tensors: tuple[Tensor, ...]
    target_tensors: tuple[Tensor, ...]
    mappings: tuple[Mapping, ...]
    required_target_names: tuple[str, ...]
    resources: dict[str, int]


def _only_keys(obj: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = sorted(set(obj) - allowed)
    if unknown:
        raise PlanError(f"{where}: unknown fields {unknown}")


def _need(obj: dict[str, Any], key: str, expected: type, where: str) -> Any:
    if key not in obj:
        raise PlanError(f"{where}.{key}: missing required field")
    value = obj[key]
    # bool is an int subclass in Python; reject it explicitly for numeric fields.
    if expected is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise PlanError(f"{where}.{key}: expected integer, got {type(value).__name__}")
    elif not isinstance(value, expected):
        raise PlanError(f"{where}.{key}: expected {expected.__name__}, got {type(value).__name__}")
    return value


def _u64(value: Any, where: str, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PlanError(f"{where}: expected integer (booleans are not integers here)")
    if value < (1 if positive else 0) or value > U64_MAX:
        raise PlanError(f"{where}: outside {'positive ' if positive else ''}U64 range")
    return value


def _parse_tensor(raw: Any, where: str) -> Tensor:
    if not isinstance(raw, dict):
        raise PlanError(f"{where}: expected object")
    _only_keys(raw, {"name", "storage_kind", "shape", "element_bytes", "offset_bytes", "byte_length", "file_size_bytes"}, where)
    name = _need(raw, "name", str, where)
    if not _canonical_text(name):
        raise PlanError(f"{where}.name: expected non-empty canonical text without boundary ASCII whitespace")
    storage_kind = _need(raw, "storage_kind", str, where)
    if storage_kind != "dense":
        raise PlanError(f"{where}.storage_kind: only 'dense' is implemented; quantized/sparse layouts fail closed")
    shape_raw = _need(raw, "shape", list, where)
    if not 1 <= len(shape_raw) <= 8:
        raise PlanError(f"{where}.shape: expected 1..8 dimensions")
    shape = tuple(_u64(v, f"{where}.shape[{i}]", positive=True) for i, v in enumerate(shape_raw))
    element_bytes = _u64(_need(raw, "element_bytes", int, where), f"{where}.element_bytes", positive=True)
    offset = _u64(_need(raw, "offset_bytes", int, where), f"{where}.offset_bytes")
    byte_length = _u64(_need(raw, "byte_length", int, where), f"{where}.byte_length")
    file_size = _u64(_need(raw, "file_size_bytes", int, where), f"{where}.file_size_bytes")
    # Python's unbounded integer arithmetic is the reference semantics; Z3 independently checks this.
    expected = element_bytes
    for dim in shape:
        expected *= dim
        if expected > U64_MAX:
            raise PlanError(f"{where}: shape byte count overflows U64")
    if expected != byte_length:
        raise PlanError(f"{where}: shape byte count {expected} != byte_length {byte_length}")
    if offset + byte_length > U64_MAX:
        raise PlanError(f"{where}: offset + byte_length overflows U64")
    if offset + byte_length > file_size:
        raise PlanError(f"{where}: tensor extent exceeds file size")
    return Tensor(name, storage_kind, shape, element_bytes, offset, byte_length, file_size)


def load_plan(path: str | Path) -> tuple[Plan, bytes]:
    plan_path = Path(path)
    try:
        raw_bytes = plan_path.read_bytes()
        # Decode explicitly as UTF-8. json.loads(bytes) also auto-detects UTF-16/32,
        # which would silently widen the wire-format contract beyond UTF-8.
        raw_text = raw_bytes.decode("utf-8", errors="strict")
        raw = _normalize_integral_numbers(json.loads(
            raw_text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_float=Decimal,
            parse_constant=_reject_non_json_constant,
        ))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, PlanError) as exc:
        raise PlanError(f"cannot read valid UTF-8 JSON plan: {exc}") from exc
    if not isinstance(raw, dict):
        raise PlanError("plan root must be an object")
    if raw.get("schema_version") != "autoport-plan/v1":
        raise PlanError("schema_version must equal 'autoport-plan/v1'")
    if not isinstance(raw.get("plan_id"), str) or not _canonical_text(raw["plan_id"]):
        raise PlanError("plan_id must be non-empty canonical text without boundary ASCII whitespace")
    route = _need(raw, "route", str, "plan")
    if route not in ROUTES:
        raise PlanError(f"route must be one of {sorted(ROUTES)}")

    _only_keys(raw, {"schema_version", "plan_id", "route", "source", "target", "source_tensors", "target_tensors", "mappings", "required_target_names", "resources"}, "plan")
    source = _need(raw, "source", dict, "plan")
    target = _need(raw, "target", dict, "plan")
    _only_keys(source, {"format", "revision", "file_sha256", "file_size_bytes"}, "source")
    _only_keys(target, {"runtime", "version", "platform"}, "target")
    for key in ("format", "revision", "file_sha256"):
        if not isinstance(source.get(key), str) or not _canonical_text(source[key]):
            raise PlanError(f"source.{key}: required non-empty canonical text")
    if len(source["file_sha256"]) != 64 or any(c not in "0123456789abcdef" for c in source["file_sha256"]):
        raise PlanError("source.file_sha256: expected 64 lowercase hexadecimal characters")
    _u64(source.get("file_size_bytes"), "source.file_size_bytes")
    for key in ("runtime", "version", "platform"):
        if not isinstance(target.get(key), str) or not _canonical_text(target[key]):
            raise PlanError(f"target.{key}: required non-empty canonical text")

    src_raw = _need(raw, "source_tensors", list, "plan")
    tgt_raw = _need(raw, "target_tensors", list, "plan")
    map_raw = _need(raw, "mappings", list, "plan")
    if not src_raw or not tgt_raw:
        raise PlanError("source_tensors and target_tensors must be non-empty")
    src = tuple(_parse_tensor(x, f"source_tensors[{i}]") for i, x in enumerate(src_raw))
    tgt = tuple(_parse_tensor(x, f"target_tensors[{i}]") for i, x in enumerate(tgt_raw))
    source_file_size = _u64(source["file_size_bytes"], "source.file_size_bytes")
    if any(t.file_size_bytes != source_file_size for t in src):
        raise PlanError("source tensor file_size_bytes must match source.file_size_bytes")
    target_file_sizes = {t.file_size_bytes for t in tgt}
    if len(target_file_sizes) != 1:
        raise PlanError("all target tensors must share one target file_size_bytes address space")
    mappings: list[Mapping] = []
    for i, item in enumerate(map_raw):
        where = f"mappings[{i}]"
        if not isinstance(item, dict):
            raise PlanError(f"{where}: expected object")
        _only_keys(item, {"source_name", "target_name", "disposition", "reason"}, where)
        source_name = _need(item, "source_name", str, where)
        target_name = _need(item, "target_name", str, where)
        disposition = _need(item, "disposition", str, where)
        reason = _need(item, "reason", str, where)
        if disposition not in DISPOSITIONS:
            raise PlanError(f"{where}.disposition: unsupported value {disposition!r}")
        if not _canonical_text(source_name):
            raise PlanError(f"{where}.source_name: expected canonical non-empty text")
        if target_name and not _canonical_text(target_name):
            raise PlanError(f"{where}.target_name: non-empty value must be canonical text")
        if reason and not _canonical_text(reason):
            raise PlanError(f"{where}.reason: non-empty value must be canonical text")
        mappings.append(Mapping(source_name, target_name, disposition, reason))

    required = _need(raw, "required_target_names", list, "plan")
    if any(not isinstance(x, str) or not _canonical_text(x) for x in required):
        raise PlanError("required_target_names: every item must be canonical non-empty text")

    resources_raw = _need(raw, "resources", dict, "plan")
    _only_keys(resources_raw, {"input_bytes", "staging_bytes", "output_bytes", "budget_bytes"}, "resources")
    resources = {k: _u64(_need(resources_raw, k, int, "resources"), f"resources.{k}") for k in (
        "input_bytes", "staging_bytes", "output_bytes", "budget_bytes"
    )}

    plan = Plan(raw, src, tgt, tuple(mappings), tuple(required), resources)
    validate_plan(plan)
    return plan, raw_bytes


def validate_plan(plan: Plan) -> None:
    src_names = [t.name for t in plan.source_tensors]
    tgt_names = [t.name for t in plan.target_tensors]
    mapping_sources = [m.source_name for m in plan.mappings]
    mapping_targets = [m.target_name for m in plan.mappings if m.disposition != "DROP"]

    if len(src_names) != len(set(src_names)):
        raise PlanError("duplicate source tensor name")
    if len(tgt_names) != len(set(tgt_names)):
        raise PlanError("duplicate target tensor name")
    if len(mapping_sources) != len(set(mapping_sources)):
        raise PlanError("each source tensor must have exactly one disposition")
    if set(mapping_sources) != set(src_names):
        missing = sorted(set(src_names) - set(mapping_sources))
        extra = sorted(set(mapping_sources) - set(src_names))
        raise PlanError(f"source disposition coverage mismatch; missing={missing}, unknown={extra}")
    if len(mapping_targets) != len(set(mapping_targets)):
        raise PlanError("target tensor is mapped more than once (split/fusion not in v1 schema)")
    if set(mapping_targets) != set(tgt_names):
        missing = sorted(set(tgt_names) - set(mapping_targets))
        extra = sorted(set(mapping_targets) - set(tgt_names))
        raise PlanError(f"target mapping coverage mismatch; unassigned={missing}, unknown={extra}")
    if len(plan.required_target_names) != len(set(plan.required_target_names)):
        raise PlanError("duplicate required target name")
    if not set(plan.required_target_names).issubset(set(tgt_names)):
        raise PlanError("required target not present in target tensor inventory")

    for side, tensors in (("source", plan.source_tensors), ("target", plan.target_tensors)):
        by_offset = sorted(tensors, key=lambda t: t.offset_bytes)
        for left, right in zip(by_offset, by_offset[1:]):
            if left.offset_bytes + left.byte_length > right.offset_bytes:
                raise PlanError(f"{side} tensor extents overlap: {left.name} and {right.name}")

    sources = {t.name: t for t in plan.source_tensors}
    targets = {t.name: t for t in plan.target_tensors}
    for m in plan.mappings:
        source = sources[m.source_name]
        if m.disposition == "DROP":
            if m.target_name != "" or not m.reason:
                raise PlanError(f"DROP of {m.source_name} requires empty target_name and non-empty reason")
        else:
            if not m.target_name or m.target_name not in targets:
                raise PlanError(f"{m.disposition} of {m.source_name} must name an existing target")
            target = targets[m.target_name]
            if m.disposition == "COPY" and (
                source.shape != target.shape or source.element_bytes != target.element_bytes or source.byte_length != target.byte_length
            ):
                raise PlanError(f"COPY of {m.source_name} requires identical dense shape, element size and byte length")

    # Resource quantities are declared aggregate byte-footprint components,
    # not a claim about peak RAM or GPU memory. Input/output lower bounds are
    # tied to the artifact address spaces represented by this plan.
    r = plan.resources
    source_size = plan.raw["source"]["file_size_bytes"]
    target_size = plan.target_tensors[0].file_size_bytes
    if r["input_bytes"] < source_size:
        raise PlanError(f"resources.input_bytes must cover source.file_size_bytes: {r['input_bytes']} < {source_size}")
    if r["output_bytes"] < target_size:
        raise PlanError(f"resources.output_bytes must cover target file_size_bytes: {r['output_bytes']} < {target_size}")
    total = r["input_bytes"] + r["staging_bytes"] + r["output_bytes"]
    if total > U64_MAX * 3:
        raise PlanError("resource sum exceeds the 3xU64 arithmetic envelope")
    if total > r["budget_bytes"]:
        raise PlanError(f"resource budget exceeded: {total} > {r['budget_bytes']}")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
