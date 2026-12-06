#!/usr/bin/env python3
"""Unit tests for gauntlet deterministic scoring and adapter scripts."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import compute_crap
import compute_mutation_score
import extract_crap_inputs


class TestComputeCrap(unittest.TestCase):
    def test_exact_math_thresholds_and_sorting(self) -> None:
        jsonl = "\n".join(
            [
                json.dumps({"function": "LowPass", "file": "a.py", "line": 10, "complexity": 15, "covered": 10, "total": 10}),
                json.dumps({"function": "MustFixFn", "file": "b.py", "line": 20, "complexity": 6, "covered": 0, "total": 5}),
                json.dumps({"function": "FixFn", "file": "c.py", "line": 30, "complexity": 8, "covered": 4, "total": 8}),
                json.dumps({"function": "UnknownFn", "file": "d.py", "line": 40, "complexity": 5, "coverage": None}),
                json.dumps({"function": "ZeroTotalFn", "file": "e.py", "line": 50, "complexity": 7, "covered": 0, "total": 0}),
            ]
        )
        records = compute_crap.load_records(jsonl)
        scored = compute_crap.score_records(records)

        self.assertEqual(
            [r["function"] for r in scored],
            ["MustFixFn", "FixFn", "LowPass", "ZeroTotalFn", "UnknownFn"],
        )
        self.assertAlmostEqual(scored[0]["crap"], 42.0)
        self.assertEqual(scored[0]["status"], "Must Fix")
        self.assertAlmostEqual(scored[1]["crap"], 16.0)
        self.assertEqual(scored[1]["status"], "Fix")
        self.assertAlmostEqual(scored[2]["crap"], 15.0)
        self.assertEqual(scored[2]["status"], "Pass")
        self.assertIsNone(scored[3]["crap"])
        self.assertEqual(scored[3]["status"], "unknown")
        self.assertIsNone(scored[4]["crap"])
        self.assertEqual(scored[4]["status"], "unknown")

        md = compute_crap.format_markdown(scored)
        expected_lines = [
            "| Function | `file:line` | Complexity | Coverage | CRAP | Status |",
            "| :--- | :--- | ---: | ---: | ---: | :--- |",
            "| `MustFixFn` | `b.py:20` | 6 | 0.0% (0/5) | 42.00 | Must Fix |",
            "| `FixFn` | `c.py:30` | 8 | 50.0% (4/8) | 16.00 | Fix |",
            "| `LowPass` | `a.py:10` | 15 | 100.0% (10/10) | 15.00 | Pass |",
            "| `ZeroTotalFn` | `e.py:50` | 7 | unknown | unknown | unknown |",
            "| `UnknownFn` | `d.py:40` | 5 | unknown | unknown | unknown |",
            "",
            "Summary: 5 functions — 1 Must Fix, 1 Fix, 1 Pass, 2 unknown (worst: `MustFixFn` at 42.00).",
        ]
        self.assertEqual(md, "\n".join(expected_lines))

    def test_cli_stdin_json_array(self) -> None:
        payload = json.dumps(
            [{"function": "f", "file": "x.cs", "line": 3, "complexity": 4, "coverage": 0.5}]
        )
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "compute_crap.py")],
            input=payload,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("| `f` | `x.cs:3` | 4 | 50.0% | 6.00 | Pass |", proc.stdout)
        self.assertIn("1 Pass", proc.stdout)


class TestExtractCrapInputs(unittest.TestCase):
    def test_dotnet_adapter_with_diff_scoping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            diff_file = tmp_dir / "diff.patch"
            diff_file.write_text(
                "+++ b/src/Sim/Combat.cs\n"
                "@@ -10,0 +12,2 @@\n",
                encoding="utf-8",
            )
            lizard_csv = tmp_dir / "lizard.csv"
            lizard_csv.write_text(
                "NLOC,CCN,token,PARAM,length,location,file,function,long_name,start_line,end_line\n"
                "10,8,50,2,12,Touch@10-20@src/Sim/Combat.cs,src/Sim/Combat.cs,Touch,Touch(int a),10,20\n"
                "5,3,20,1,6,Untouched@30-35@src/Sim/Combat.cs,src/Sim/Combat.cs,Untouched,Untouched(),30,35\n"
                "4,2,15,0,5,NewFn@1-5@src/Sim/NewFile.cs,src/Sim/NewFile.cs,NewFn,NewFn(),1,5\n",
                encoding="utf-8",
            )
            cobertura = tmp_dir / "coverage.cobertura.xml"
            cobertura.write_text(
                "<coverage><packages><package><classes>"
                '<class name="Combat" filename="src/Sim/Combat.cs"><lines>'
                '<line number="11" hits="1"/><line number="12" hits="0"/>'
                '<line number="13" hits="2"/><line number="14" hits="0"/>'
                "</lines></class>"
                "</classes></package></packages></coverage>",
                encoding="utf-8",
            )

            hunks = extract_crap_inputs.parse_diff_u0(diff_file.read_text(encoding="utf-8"))
            records = extract_crap_inputs.extract_dotnet(
                lizard_csv, cobertura, hunks, {"src/Sim/NewFile.cs"}
            )
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["function"], "Touch")
            self.assertEqual(records[0]["covered"], 2)
            self.assertEqual(records[0]["total"], 4)
            self.assertEqual(records[1]["function"], "NewFn")
            self.assertIsNone(records[1]["coverage"])

    def test_python_adapter_with_diff_scoping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            diff_file = tmp_dir / "diff.patch"
            diff_file.write_text("+++ b/pkg/mod.py\n@@ -5 +5,1 @@\n", encoding="utf-8")
            radon_json = tmp_dir / "radon.json"
            radon_json.write_text(
                json.dumps(
                    {
                        "pkg/mod.py": [
                            {"type": "class", "name": "C", "lineno": 1, "endline": 20, "complexity": 6},
                            {"type": "method", "classname": "C", "name": "hit", "lineno": 2, "endline": 8, "complexity": 4},
                            {"type": "function", "name": "skip", "lineno": 12, "endline": 18, "complexity": 3},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            cov_json = tmp_dir / "cov.json"
            cov_json.write_text(
                json.dumps(
                    {
                        "files": {
                            "pkg/mod.py": {
                                "executed_lines": [3, 4, 5],
                                "missing_lines": [6],
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )

            hunks = extract_crap_inputs.parse_diff_u0(diff_file.read_text(encoding="utf-8"))
            records = extract_crap_inputs.extract_python(radon_json, cov_json, hunks, set())
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["function"], "C.hit")
            self.assertEqual(records[0]["covered"], 3)
            self.assertEqual(records[0]["total"], 4)


class TestComputeMutationScore(unittest.TestCase):
    def test_mutation_scoring_and_diff_filter(self) -> None:
        hunks = extract_crap_inputs.parse_diff_u0("+++ b/src/a.py\n@@ -10,0 +10,5 @@\n")
        records = [
            {"file": "src/a.py", "line": 10, "original": "a == b", "mutated": "a != b", "status": "killed"},
            {"file": "src/a.py", "line": 11, "original": "x > 0", "mutated": "x >= 0", "status": "survived", "triage": "test-gap", "note": "Assert boundary at 0"},
            {"file": "src/a.py", "line": 12, "original": "i + 0", "mutated": "i - 0", "status": "survived", "triage": "equivalent", "note": "No-op arithmetic"},
            {"file": "src/a.py", "line": 99, "original": "z", "mutated": "w", "status": "survived", "triage": "test-gap", "note": "Out of diff"},
        ]
        res = compute_mutation_score.score_mutants(records, hunks, set())
        self.assertEqual(res["total"], 3)
        self.assertEqual(res["excluded_out_of_diff"], 1)
        self.assertEqual(res["killed"], 1)
        self.assertEqual(res["survived_test_gap"], 1)
        self.assertEqual(res["survived_equivalent"], 1)
        self.assertAlmostEqual(res["score_pct"], 50.0)
        report = compute_mutation_score.format_report(res)
        self.assertIn("mutation score=50.0%", report)
        self.assertIn("`src/a.py:11`", report)
        self.assertNotIn("src/a.py:99", report)

    def test_mnemonic_prefix_and_case_insensitive_match(self) -> None:
        hunks = extract_crap_inputs.parse_diff_u0("+++ w/Src/Foo.cs\n@@ -1,0 +10,3 @@\n")
        self.assertIn("Src/Foo.cs", hunks)
        self.assertTrue(
            extract_crap_inputs.is_diff_touched("src/foo.cs", 10, 12, hunks, set())
        )
        matched = extract_crap_inputs._match_file_lines(
            "src/foo.cs", {"C:/Repo/Src/Foo.cs": {10: 1}}
        )
        self.assertEqual(matched, {10: 1})


if __name__ == "__main__":
    unittest.main()
