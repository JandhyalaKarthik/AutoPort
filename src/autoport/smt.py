from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .plan import Plan, U64_MAX


class Z3Unavailable(RuntimeError):
    """The required Z3 runtime is not installed."""


@dataclass
class Obligation:
    name: str
    result: str
    smt2: str
    detail: str


def _prove_unsat_violation(z3, name: str, safe_expr, detail: str) -> Obligation:
    solver = z3.Solver()
    solver.add(z3.Not(safe_expr))
    result = solver.check()
    return Obligation(name, str(result), solver.to_smt2(), detail)


def prove_plan_arithmetic(plan: Plan) -> tuple[str, list[Obligation]]:
    try:
        import z3
    except ImportError as exc:
        raise Z3Unavailable("Z3 is required: install the pinned dev extra (z3-solver==5.5.0.0)") from exc

    obligations: list[Obligation] = []
    for side, tensors in (("source", plan.source_tensors), ("target", plan.target_tensors)):
        for idx, tensor in enumerate(tensors):
            # Extent uses 65 bits so the sum of two U64 values cannot wrap.
            width = 65
            off = z3.BitVecVal(tensor.offset_bytes, width)
            length = z3.BitVecVal(tensor.byte_length, width)
            file_size = z3.BitVecVal(tensor.file_size_bytes, width)
            extent_safe = z3.ULE(off + length, file_size)
            obligations.append(_prove_unsat_violation(
                z3, f"{side}_extent_{idx}", extent_safe,
                f"{side} tensor {tensor.name}: widened 65-bit offset + byte_length <= file_size_bytes",
            ))

            # The width is sufficient for the product of <=9 U64 factors
            # (8 dimensions and element_bytes): each factor has <64 bits.
            width = 64 * (len(tensor.shape) + 1)
            product = z3.BitVecVal(tensor.element_bytes, width)
            for dim in tensor.shape:
                product = product * z3.BitVecVal(dim, width)
            bytes_u64 = z3.BitVecVal(tensor.byte_length, width)
            shape_fits_u64 = z3.ULE(product, z3.BitVecVal(U64_MAX, width))
            shape_matches = product == bytes_u64
            obligations.append(_prove_unsat_violation(
                z3, f"{side}_shape_bytes_{idx}", z3.And(shape_fits_u64, shape_matches),
                f"{side} tensor {tensor.name}: widened shape product * element_bytes equals byte_length and fits U64",
            ))

    # 66 bits hold the sum of three U64 resource quantities without wrap.
    r = plan.resources
    total = (
        z3.ZeroExt(2, z3.BitVecVal(r["input_bytes"], 64))
        + z3.ZeroExt(2, z3.BitVecVal(r["staging_bytes"], 64))
        + z3.ZeroExt(2, z3.BitVecVal(r["output_bytes"], 64))
    )
    budget = z3.ZeroExt(2, z3.BitVecVal(r["budget_bytes"], 64))
    obligations.append(_prove_unsat_violation(
        z3, "resource_input_covers_source", z3.UGE(z3.BitVecVal(r["input_bytes"], 64), z3.BitVecVal(plan.raw["source"]["file_size_bytes"], 64)),
        "input_bytes >= source.file_size_bytes (artifact-footprint lower bound)",
    ))
    target_file_size = plan.target_tensors[0].file_size_bytes
    obligations.append(_prove_unsat_violation(
        z3, "resource_output_covers_target", z3.UGE(z3.BitVecVal(r["output_bytes"], 64), z3.BitVecVal(target_file_size, 64)),
        "output_bytes >= common target tensor file_size_bytes (artifact-footprint lower bound)",
    ))
    obligations.append(_prove_unsat_violation(
        z3, "resource_budget", z3.ULE(total, budget),
        "66-bit resource sum (input + staging + output) <= zero-extended U64 budget",
    ))

    version = z3.get_version_string()
    failures = [o.name for o in obligations if o.result != "unsat"]
    summary = "ARITHMETIC_OBLIGATIONS_PROVED" if not failures else "ARITHMETIC_COUNTEREXAMPLE_OR_SOLVER_UNKNOWN"
    return f"{summary}; z3={version}; obligations={len(obligations)}; failures={','.join(failures)}", obligations


def write_smt_artifacts(obligations: Iterable[Obligation], out_dir: str) -> list[str]:
    from pathlib import Path
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    for item in obligations:
        path = target / f"{item.name}.smt2"
        path.write_text(item.smt2 + "\n", encoding="utf-8")
        paths.append(str(path))
    return paths
