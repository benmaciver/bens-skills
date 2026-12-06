#!/usr/bin/env python3
"""Compute CRAP scores from normalized diff-touched function metrics.

Input: JSON array, {"functions": [...]}, or JSONL via file path or stdin.
Each record must provide:
  - function (str)
  - file (str)
  - line (int)
  - complexity (number >= 1)
  - covered (int >= 0) and total (int >= 0), OR coverage (float in [0, 1] or null)
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def load_records(raw: str) -> list[dict[str, Any]]:
    text = raw.strip()
    if not text:
        return []
    if text.startswith("["):
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("Expected JSON array of function records.")
        return data
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and any(k in obj for k in ("functions", "items")):
                items = obj.get("functions", obj.get("items"))
                if not isinstance(items, list):
                    raise ValueError("Expected list under 'functions' or 'items'.")
                return items
            if isinstance(obj, dict):
                return [obj]
        except json.JSONDecodeError:
            pass
    records: list[dict[str, Any]] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        item = json.loads(stripped)
        if not isinstance(item, dict):
            raise ValueError(f"Line {idx}: expected JSON object.")
        records.append(item)
    return records


def parse_coverage(record: dict[str, Any]) -> tuple[float | None, str]:
    has_cov_field = "coverage" in record
    if has_cov_field and record["coverage"] is None:
        return None, "unknown"

    if "covered" in record or "total" in record:
        covered = record.get("covered")
        total = record.get("total")
        if covered is None or total is None:
            return None, "unknown"
        covered_i = int(covered)
        total_i = int(total)
        if covered_i < 0 or total_i < 0 or covered_i > total_i:
            raise ValueError(
                f"Invalid covered/total ({covered_i}/{total_i}) for {record.get('function')}"
            )
        if total_i == 0:
            if has_cov_field and isinstance(record["coverage"], (int, float)):
                cov = float(record["coverage"])
                return _validate_cov(cov, record), f"{cov * 100:.1f}%"
            return None, "unknown"
        cov = covered_i / total_i
        return cov, f"{cov * 100:.1f}% ({covered_i}/{total_i})"

    if has_cov_field:
        cov = float(record["coverage"])
        return _validate_cov(cov, record), f"{cov * 100:.1f}%"

    return None, "unknown"


def _validate_cov(cov: float, record: dict[str, Any]) -> float:
    if not (0.0 <= cov <= 1.0) or math.isnan(cov):
        raise ValueError(f"Coverage {cov} out of [0, 1] for {record.get('function')}")
    return cov


def compute_crap_value(complexity: float, coverage: float) -> float:
    return (complexity ** 2) * ((1.0 - coverage) ** 3) + complexity


def status_for_crap(crap: float | None) -> str:
    if crap is None:
        return "unknown"
    if crap <= 15.0:
        return "Pass"
    if crap <= 30.0:
        return "Fix"
    return "Must Fix"


def score_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    for rec in records:
        fn = str(rec["function"])
        file_path = str(rec["file"])
        line = int(rec["line"])
        comp = float(rec["complexity"])
        if comp < 1.0 or math.isnan(comp):
            raise ValueError(f"Complexity {comp} must be >= 1 for {fn} ({file_path}:{line})")
        cov, cov_display = parse_coverage(rec)
        crap = compute_crap_value(comp, cov) if cov is not None else None
        status = status_for_crap(crap)
        scored.append(
            {
                "function": fn,
                "file": file_path,
                "line": line,
                "complexity": int(comp) if comp.is_integer() else comp,
                "coverage": cov,
                "coverage_display": cov_display,
                "crap": crap,
                "status": status,
            }
        )

    scored.sort(
        key=lambda r: (
            r["crap"] is None,
            -(r["crap"] if r["crap"] is not None else 0.0),
            -r["complexity"],
            r["file"],
            r["line"],
        )
    )
    return scored


def format_markdown(scored: list[dict[str, Any]]) -> str:
    lines = [
        "| Function | `file:line` | Complexity | Coverage | CRAP | Status |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
    ]
    for r in scored:
        crap_str = f"{r['crap']:.2f}" if r["crap"] is not None else "unknown"
        loc = f"`{r['file']}:{r['line']}`"
        lines.append(
            f"| `{r['function']}` | {loc} | {r['complexity']} | {r['coverage_display']} | {crap_str} | {r['status']} |"
        )

    counts = {"Must Fix": 0, "Fix": 0, "Pass": 0, "unknown": 0}
    for r in scored:
        counts[r["status"]] += 1

    numeric = [r for r in scored if r["crap"] is not None]
    worst_part = ""
    if numeric:
        worst = numeric[0]
        worst_part = f" (worst: `{worst['function']}` at {worst['crap']:.2f})"

    summary = (
        f"Summary: {len(scored)} functions — "
        f"{counts['Must Fix']} Must Fix, {counts['Fix']} Fix, "
        f"{counts['Pass']} Pass, {counts['unknown']} unknown{worst_part}."
    )
    return "\n".join(lines) + "\n\n" + summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute CRAP scores and markdown table.")
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Path to JSON/JSONL input file (default: stdin).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output scored records as JSON instead of markdown.",
    )
    args = parser.parse_args(argv)

    if args.input == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(args.input).read_text(encoding="utf-8")

    records = load_records(raw)
    scored = score_records(records)
    if args.json:
        print(json.dumps(scored, indent=2))
    else:
        print(format_markdown(scored))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
