#!/usr/bin/env python3
"""Extract diff-scoped normalized JSONL for compute_crap.py.

Supported adapters:
  - dotnet: Cobertura XML (--coverage) + lizard CSV (--complexity)
  - python: coverage.py JSON (--coverage) + radon cc -j JSON (--complexity)
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def norm_path(path: str) -> str:
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def parse_diff_u0(diff_text: str) -> dict[str, list[tuple[int, int]]]:
    """Parse `git diff -U0` into {norm_path: [(start, end), ...]}."""
    hunks: dict[str, list[tuple[int, int]]] = {}
    current_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            target = line[4:].strip()
            if target == "/dev/null":
                current_file = None
            else:
                if len(target) > 2 and target[1] == "/" and target[0] in "abicwo":
                    target = target[2:]
                current_file = norm_path(target)
                hunks.setdefault(current_file, [])
        elif line.startswith("@@ ") and current_file is not None:
            m = HUNK_RE.match(line)
            if m:
                start = int(m.group(1))
                count = int(m.group(2)) if m.group(2) is not None else 1
                end = start if count == 0 else start + count - 1
                hunks[current_file].append((start, end))
    return hunks


def is_diff_touched(
    file_path: str,
    start_line: int,
    end_line: int,
    hunks: dict[str, list[tuple[int, int]]] | None,
    untracked: set[str],
) -> bool:
    if hunks is None and not untracked:
        return True
    np = norm_path(file_path)
    if np in untracked or np.lower() in {u.lower() for u in untracked}:
        return True
    if hunks is None:
        return False
    ranges = hunks.get(np)
    if ranges is None:
        np_low = np.lower()
        for k, v in hunks.items():
            if k.lower() == np_low:
                ranges = v
                break
    if not ranges:
        return False
    for h_start, h_end in ranges:
        if start_line <= h_end and h_start <= end_line:
            return True
    return False


def _match_file_lines(
    target_file: str, line_map: dict[str, dict[int, int]]
) -> dict[int, int] | None:
    np = norm_path(target_file)
    if np in line_map:
        return line_map[np]
    for candidate, lines in line_map.items():
        if candidate.endswith("/" + np) or np.endswith("/" + candidate):
            return lines
    np_low = np.lower()
    for candidate, lines in line_map.items():
        cand_low = candidate.lower()
        if cand_low == np_low or cand_low.endswith("/" + np_low) or np_low.endswith("/" + cand_low):
            return lines
    return None


def load_cobertura_lines(xml_path: Path) -> dict[str, dict[int, int]]:
    """Return {norm_filename: {line_no: max_hits}} from Cobertura XML."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    files: dict[str, dict[int, int]] = {}
    for cls in root.findall(".//class"):
        filename = cls.get("filename")
        if not filename:
            continue
        np = norm_path(filename)
        line_hits = files.setdefault(np, {})
        for line_el in cls.findall(".//line"):
            num_s = line_el.get("number")
            hits_s = line_el.get("hits")
            if num_s is None or hits_s is None:
                continue
            num = int(num_s)
            hits = int(hits_s)
            if num not in line_hits or hits > line_hits[num]:
                line_hits[num] = hits
    return files


def extract_dotnet(
    lizard_csv_path: Path,
    cobertura_path: Path | None,
    hunks: dict[str, list[tuple[int, int]]] | None,
    untracked: set[str],
) -> list[dict[str, Any]]:
    line_map = load_cobertura_lines(cobertura_path) if cobertura_path else {}
    raw = lizard_csv_path.read_text(encoding="utf-8")
    reader = csv.reader(io.StringIO(raw))
    rows = list(reader)
    if not rows:
        return []

    # Detect optional header row from `lizard --csv`
    start_idx = 0
    if rows[0] and rows[0][0].strip().upper() == "NLOC":
        start_idx = 1

    records: list[dict[str, Any]] = []
    for row in rows[start_idx:]:
        if len(row) < 11:
            continue
        ccn = int(row[1])
        file_path = norm_path(row[6])
        fn_name = row[7].strip()
        start_line = int(row[9])
        end_line = int(row[10])

        if not is_diff_touched(file_path, start_line, end_line, hunks, untracked):
            continue

        rec: dict[str, Any] = {
            "function": fn_name,
            "file": file_path,
            "line": start_line,
            "complexity": ccn,
        }
        if cobertura_path is None:
            rec["coverage"] = None
        else:
            file_lines = _match_file_lines(file_path, line_map)
            if file_lines is None:
                rec["coverage"] = None
            else:
                span_lines = [
                    hits
                    for ln, hits in file_lines.items()
                    if start_line <= ln <= end_line
                ]
                if not span_lines:
                    rec["coverage"] = None
                else:
                    rec["covered"] = sum(1 for h in span_lines if h > 0)
                    rec["total"] = len(span_lines)
        records.append(rec)
    return records


def extract_python(
    radon_json_path: Path,
    cov_json_path: Path | None,
    hunks: dict[str, list[tuple[int, int]]] | None,
    untracked: set[str],
) -> list[dict[str, Any]]:
    radon_data = json.loads(radon_json_path.read_text(encoding="utf-8"))
    cov_files: dict[str, dict[str, Any]] = {}
    if cov_json_path is not None:
        cov_raw = json.loads(cov_json_path.read_text(encoding="utf-8"))
        for fname, info in cov_raw.get("files", {}).items():
            cov_files[norm_path(fname)] = info

    records: list[dict[str, Any]] = []
    for file_path, entries in radon_data.items():
        if not isinstance(entries, list):
            continue
        np = norm_path(file_path)
        cov_info = cov_files.get(np)
        if cov_info is None:
            for cand, info in cov_files.items():
                if cand.endswith("/" + np) or np.endswith("/" + cand):
                    cov_info = info
                    break

        executed = set(cov_info.get("executed_lines", [])) if cov_info else set()
        missing = set(cov_info.get("missing_lines", [])) if cov_info else set()

        for entry in entries:
            if entry.get("type") == "class":
                continue
            start_line = int(entry["lineno"])
            end_line = int(entry.get("endline", start_line))
            if not is_diff_touched(np, start_line, end_line, hunks, untracked):
                continue

            classname = entry.get("classname")
            name = entry["name"]
            fn_name = f"{classname}.{name}" if classname else name
            rec: dict[str, Any] = {
                "function": fn_name,
                "file": np,
                "line": start_line,
                "complexity": int(entry["complexity"]),
            }
            if cov_info is None:
                rec["coverage"] = None
            else:
                exec_in_fn = sum(1 for ln in executed if start_line <= ln <= end_line)
                miss_in_fn = sum(1 for ln in missing if start_line <= ln <= end_line)
                total = exec_in_fn + miss_in_fn
                if total == 0:
                    rec["coverage"] = None
                else:
                    rec["covered"] = exec_in_fn
                    rec["total"] = total
            records.append(rec)
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract diff-scoped CRAP inputs from stack-specific tool outputs."
    )
    parser.add_argument(
        "--stack",
        required=True,
        choices=("dotnet", "python"),
        help="Target stack adapter.",
    )
    parser.add_argument(
        "--complexity",
        required=True,
        type=Path,
        help="Path to complexity output (lizard --csv for dotnet, radon cc -j for python).",
    )
    parser.add_argument(
        "--coverage",
        type=Path,
        default=None,
        help="Path to coverage output (Cobertura XML for dotnet, coverage.json for python).",
    )
    parser.add_argument(
        "--diff",
        type=Path,
        default=None,
        help="Optional path to `git diff --merge-base -U0 <fixed-point>` output for diff scoping.",
    )
    parser.add_argument(
        "--untracked",
        nargs="*",
        default=[],
        help="Optional untracked file paths to include in full.",
    )
    args = parser.parse_args(argv)

    hunks = parse_diff_u0(args.diff.read_text(encoding="utf-8")) if args.diff else None
    untracked = {norm_path(p) for p in args.untracked}

    if args.stack == "dotnet":
        records = extract_dotnet(args.complexity, args.coverage, hunks, untracked)
    else:
        records = extract_python(args.complexity, args.coverage, hunks, untracked)

    for rec in records:
        print(json.dumps(rec))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
