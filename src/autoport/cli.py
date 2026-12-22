from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .plan import PlanError, load_plan, sha256
from .smt import Z3Unavailable


def _write_report(path: str | None, report: dict) -> None:
    if path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="autoport")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "verify"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--plan", required=True)
        cmd.add_argument("--out", default=None, help="optional JSON evidence report")
        if name == "verify":
            cmd.add_argument("--smt-dir", default="artifacts/smt")
    args = parser.parse_args(argv)

    report: dict = {"tool": "autoport-phase0-i", "command": args.command, "plan_path": args.plan}
    try:
        plan, raw_bytes = load_plan(args.plan)
        report["plan_id"] = plan.raw["plan_id"]
        report["plan_sha256"] = sha256(raw_bytes)
        report["python_reference_check"] = "PLAN_WELL_FORMED"
        report["result"] = "PLAN_WELL_FORMED" if args.command == "validate" else "ARITHMETIC_CHECK_PENDING"
        print(f"PLAN_WELL_FORMED plan_id={plan.raw['plan_id']} sha256={report['plan_sha256']}")
        if args.command == "verify":
            from .smt import prove_plan_arithmetic, write_smt_artifacts
            summary, obligations = prove_plan_arithmetic(plan)
            paths = write_smt_artifacts(obligations, args.smt_dir)
            report["z3_summary"] = summary
            report["z3_obligations"] = [{"name": o.name, "result": o.result, "detail": o.detail} for o in obligations]
            report["smt2_files"] = paths
            print(summary)
            for o in obligations:
                print(f"  {o.name}: {o.result}")
            if any(o.result != "unsat" for o in obligations):
                report["result"] = "ARITHMETIC_CHECK_FAILED"
                report["python_reference_check"] = "PLAN_WELL_FORMED_BUT_ARITHMETIC_UNPROVED"
                _write_report(args.out, report)
                print("ARITHMETIC_CHECK_FAILED", file=sys.stderr)
                return 2
            report["result"] = "PLAN_WELL_FORMED_AND_ARITHMETIC_OBLIGATIONS_PROVED"
        _write_report(args.out, report)
        return 0
    except PlanError as exc:
        report["result"] = "REJECTED"
        report["python_reference_check"] = "REJECTED"
        report["error"] = str(exc)
        _write_report(args.out, report)
        print(f"REJECTED: {exc}", file=sys.stderr)
        return 1
    except Z3Unavailable as exc:
        report["result"] = "VERIFICATION_UNAVAILABLE"
        report["python_reference_check"] = "PLAN_WELL_FORMED"
        report["z3_status"] = "UNAVAILABLE"
        report["error"] = str(exc)
        _write_report(args.out, report)
        print(f"VERIFICATION_UNAVAILABLE: {exc}", file=sys.stderr)
        return 3
    except RuntimeError as exc:
        report["result"] = "VERIFICATION_ERROR"
        report["python_reference_check"] = "PLAN_WELL_FORMED"
        report["error"] = str(exc)
        _write_report(args.out, report)
        print(f"VERIFICATION_ERROR: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
