#!/usr/bin/env python3
"""Run Python, Lean and Z3 over identical plan bytes; fail on disagreement."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import importlib.metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = {
    "valid": (ROOT / "examples/valid_plan.json", True),
    "invalid_mapping": (ROOT / "examples/invalid_mapping.json", False),
    "invalid_resource_budget": (ROOT / "examples/invalid_resource_budget.json", False),
    "empty_source_inventory": (ROOT / "examples/invalid_empty_source_inventory.json", False),
    "empty_target_inventory": (ROOT / "examples/invalid_empty_target_inventory.json", False),
    "target_file_size_mismatch": (ROOT / "examples/invalid_target_file_size_mismatch.json", False),
    "input_footprint_underflow": (ROOT / "examples/invalid_input_footprint.json", False),
    "output_footprint_underflow": (ROOT / "examples/invalid_output_footprint.json", False),
    "whitespace_plan_id": (ROOT / "examples/invalid_whitespace_plan_id.json", False),
    "whitespace_tensor_name": (ROOT / "examples/invalid_whitespace_tensor_name.json", False),
    "unknown_nested_key": (ROOT / "examples/invalid_unknown_nested_key.json", False),
    "unknown_root_key": (ROOT / "examples/invalid_unknown_root_key.json", False),
    "source_file_size_mismatch": (ROOT / "examples/invalid_source_file_size_mismatch.json", False),
    "overlapping_target_tensors": (ROOT / "examples/invalid_overlapping_target_tensors.json", False),
    "duplicate_json_key": (ROOT / "examples/invalid_duplicate_key.json", False),
}


def run(command: list[str]) -> dict:
    try:
        proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        return {"command": command, "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
    except FileNotFoundError as exc:
        return {"command": command, "returncode": 127, "stdout": "", "stderr": str(exc)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="artifacts/cross_runtime.json")
    args = parser.parse_args()
    try:
        import z3
        z3_runtime_version = z3.get_version_string()
        z3_package_version = importlib.metadata.version("z3-solver")
    except (ImportError, importlib.metadata.PackageNotFoundError):
        z3_runtime_version = "UNAVAILABLE"
        z3_package_version = "UNAVAILABLE"
    try:
        pytest_version = importlib.metadata.version("pytest")
    except importlib.metadata.PackageNotFoundError:
        pytest_version = "UNAVAILABLE"
    try:
        jsonschema_version = importlib.metadata.version("jsonschema")
    except importlib.metadata.PackageNotFoundError:
        jsonschema_version = "UNAVAILABLE"
    lean_version = run(["lean", "--version"])
    report = {
        "tool": "autoport-cross-runtime-contract-check",
        "python": sys.version.split()[0],
        "pinned_toolchain": {"python": "3.12.8", "lean": "4.37.1", "z3_solver": "5.5.0.0", "pytest": "8.4.2", "jsonschema": "4.26.0"},
        "observed_toolchain": {"lean": lean_version, "z3_runtime": z3_runtime_version, "z3_solver_package": z3_package_version, "pytest": pytest_version, "jsonschema": jsonschema_version},
        "fixtures": {},
        "z3_verification": None,
    }
    failed = (sys.version.split()[0] != "3.12.8" or "4.37.1" not in lean_version.get("stdout", "")
              or z3_package_version != "5.5.0.0" or pytest_version != "8.4.2" or jsonschema_version != "4.26.0")
    with tempfile.TemporaryDirectory(prefix="autoport-cross-runtime-") as temp:
        for name, (fixture_path, expected_valid) in FIXTURES.items():
            data = fixture_path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            # Both runtimes receive the exact same bytes at this temporary path.
            shared_path = Path(temp) / f"{name}.json"
            shared_path.write_bytes(data)
            python_result = run([sys.executable, "-m", "autoport.cli", "validate", "--plan", str(shared_path)])
            lean_result = run(["lake", "exe", "plancheck", str(shared_path)])
            python_valid = python_result["returncode"] == 0
            lean_valid = lean_result["returncode"] == 0
            # Lean uses exit 2 for a deliberate JSON/decode rejection and 1
            # for a parsed-but-ill-formed plan. Both are valid negative outcomes;
            # missing tools/signals/other exit codes remain harness failures.
            python_clean = python_result["returncode"] == 0 if expected_valid else (
                python_result["returncode"] == 1 and bool(python_result["stderr"])
            )
            lean_clean = lean_result["returncode"] == 0 if expected_valid else (
                lean_result["returncode"] in (1, 2) and bool(lean_result["stderr"])
            )
            same = python_valid == lean_valid == expected_valid and python_clean and lean_clean
            report["fixtures"][name] = {
                "source": str(fixture_path.relative_to(ROOT)),
                "sha256": digest,
                "expected_valid": expected_valid,
                "python": python_result,
                "lean": lean_result,
                "same_expected_verdict": same,
            }
            failed |= not same
            print(f"{name}: sha256={digest} python={python_valid} lean={lean_valid} expected={expected_valid}")

        valid_path = Path(temp) / "valid_plan_for_z3.json"
        valid_path.write_bytes((ROOT / "examples/valid_plan.json").read_bytes())
        z3_report_path = Path(temp) / "z3-report.json"
        z3_result = run([sys.executable, "-m", "autoport.cli", "verify", "--plan", str(valid_path), "--smt-dir", str(Path(temp) / "smt"), "--out", str(z3_report_path)])
        z3_evidence = json.loads(z3_report_path.read_text()) if z3_report_path.exists() else {}
        expected_valid_hash = report["fixtures"]["valid"]["sha256"]
        z3_hash_matches = z3_evidence.get("plan_sha256") == expected_valid_hash
        report["z3_verification"] = {"execution": z3_result, "evidence": z3_evidence, "same_valid_fixture_hash": z3_hash_matches}
        z3_ok = (z3_result["returncode"] == 0
                 and "ARITHMETIC_OBLIGATIONS_PROVED" in z3_result["stdout"]
                 and z3_hash_matches
                 and z3_evidence.get("result") == "PLAN_WELL_FORMED_AND_ARITHMETIC_OBLIGATIONS_PROVED")
        failed |= not z3_ok

    report["result"] = "CROSS_RUNTIME_AND_Z3_AGREE" if not failed else "CROSS_RUNTIME_OR_Z3_FAILURE"
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(report["result"])
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
