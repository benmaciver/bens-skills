#!/usr/bin/env python3
"""Filter diff-scoped mutants and compute deterministic mutation score."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from compute_crap import load_records
from extract_crap_inputs import is_diff_touched, norm_path, parse_diff_u0

VALID_STATUSES = {"killed", "survived", "timeout", "compile-error"}
VALID_TRIAGE = {"test-gap", "equivalent", None, ""}


def score_mutants(
    records: list[dict[str, Any]],
    hunks: dict[str, list[tuple[int, int]]] | None,
    untracked: set[str],
) -> dict[str, Any]:
    scoped: list[dict[str, Any]] = []
    excluded = 0
    for rec in records:
        file_path = norm_path(str(rec["file"]))
        line = int(rec["line"])
        if not is_diff_touched(file_path, line, line, hunks, untracked):
            excluded += 1
            continue
        status = str(rec["status"]).strip().lower()
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid mutant status '{status}' at {file_path}:{line}")
        triage_raw = rec.get("triage")
        triage = str(triage_raw).strip().lower() if triage_raw else None
        if triage not in VALID_TRIAGE:
            raise ValueError(f"Invalid triage '{triage}' at {file_path}:{line}")
        if status == "survived" and triage not in ("test-gap", "equivalent"):
            raise ValueError(
                f"Survived mutant at {file_path}:{line} must be triaged as 'test-gap' or 'equivalent'."
            )
        scoped.append(
            {
                "file": file_path,
                "line": line,
                "original": str(rec.get("original", "")),
                "mutated": str(rec.get("mutated", "")),
                "status": status,
                "triage": triage,
                "note": str(rec.get("note", "")),
            }
        )

    killed = sum(1 for m in scoped if m["status"] == "killed")
    timeout = sum(1 for m in scoped if m["status"] == "timeout")
    compile_error = sum(1 for m in scoped if m["status"] == "compile-error")
    test_gaps = [m for m in scoped if m["status"] == "survived" and m["triage"] == "test-gap"]
    equivalents = [m for m in scoped if m["status"] == "survived" and m["triage"] == "equivalent"]

    denom = killed + len(test_gaps)
    score_pct = (killed / denom * 100.0) if denom > 0 else None

    return {
        "total": len(scoped),
        "excluded_out_of_diff": excluded,
        "killed": killed,
        "survived_test_gap": len(test_gaps),
        "survived_equivalent": len(equivalents),
        "timeout": timeout,
        "compile_error": compile_error,
        "score_pct": score_pct,
        "test_gaps": sorted(test_gaps, key=lambda m: (m["file"], m["line"])),
        "equivalents": sorted(equivalents, key=lambda m: (m["file"], m["line"])),
    }


def format_report(res: dict[str, Any]) -> str:
    score_str = f"{res['score_pct']:.1f}%" if res["score_pct"] is not None else "N/A"
    lines = [
        (
            f"Summary: total={res['total']}, killed={res['killed']}, "
            f"survived (test-gap)={res['survived_test_gap']}, "
            f"survived (equivalent)={res['survived_equivalent']}, "
            f"timeout={res['timeout']}, compile-error={res['compile_error']}, "
            f"mutation score={score_str}"
            + (
                f" (filtered {res['excluded_out_of_diff']} out-of-diff)"
                if res["excluded_out_of_diff"]
                else ""
            )
        ),
        "",
        "### `test-gap` survivors",
        "",
        "| `file:line` | Original → Mutated | Missing assertion |",
        "| :--- | :--- | :--- |",
    ]
    for m in res["test_gaps"]:
        mut = f"`{m['original']}` → `{m['mutated']}`"
        lines.append(f"| `{m['file']}:{m['line']}` | {mut} | {m['note']} |")

    lines.extend(["", "### `equivalent` mutants", ""])
    if res["equivalents"]:
        for m in res["equivalents"]:
            lines.append(
                f"- `{m['file']}:{m['line']}` (`{m['original']}` → `{m['mutated']}`): {m['note']}"
            )
    else:
        lines.append("- None.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score diff-scoped mutation results.")
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Path to JSON/JSONL mutant records (default: stdin).",
    )
    parser.add_argument(
        "--diff",
        type=Path,
        default=None,
        help="Optional path to `git diff --merge-base -U0 <fixed-point>` output.",
    )
    parser.add_argument(
        "--untracked",
        nargs="*",
        default=[],
        help="Optional untracked file paths to include.",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON summary.")
    args = parser.parse_args(argv)

    raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    records = load_records(raw)
    hunks = parse_diff_u0(args.diff.read_text(encoding="utf-8")) if args.diff else None
    untracked = {norm_path(p) for p in args.untracked}

    res = score_mutants(records, hunks, untracked)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(format_report(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
