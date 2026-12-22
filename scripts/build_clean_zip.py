#!/usr/bin/env python3
"""Build a deterministic, cache-free source ZIP from an explicit allowlist."""
from __future__ import annotations

import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = [
    "AutoPort", "src", "tests", "scripts", "schemas", "examples", "docs",
    ".github", "artifacts", "AutoPort.lean", "Main.lean", "lakefile.toml",
    "lean-toolchain", "pyproject.toml", "requirements-dev.txt", "README.md", ".gitignore",
]
EXCLUDED_PARTS = {"__pycache__", ".pytest_cache", ".git", ".mypy_cache", ".ruff_cache"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}
FIXED_TIME = (2026, 12, 22, 0, 0, 0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="../AutoPort_Phase0_I_v1.4.2.zip")
    parser.add_argument("--root-name", default="AutoPort_Phase0_I_v1.4.2")
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    for item in INCLUDE:
        path = ROOT / item
        if not path.exists():
            continue
        if path.is_file():
            candidates = [path]
        else:
            candidates = [p for p in path.rglob("*") if p.is_file()]
        for candidate in candidates:
            rel = candidate.relative_to(ROOT)
            if any(part in EXCLUDED_PARTS for part in rel.parts):
                continue
            if candidate.suffix in EXCLUDED_SUFFIXES or candidate.name == ".DS_Store":
                continue
            files.append(candidate)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(set(files), key=lambda p: p.relative_to(ROOT).as_posix()):
            rel = path.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(f"{args.root_name}/{rel}", FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        bad = [n for n in names if any(part in EXCLUDED_PARTS for part in Path(n).parts) or n.endswith((".pyc", ".pyo")) or Path(n).name == ".DS_Store"]
        if bad:
            raise SystemExit(f"cache/bytecode leakage: {bad}")
        if not names or len(names) != len(set(names)):
            raise SystemExit("empty ZIP or duplicate archive paths")
        print(f"created={output} files={len(names)} bytes={output.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
