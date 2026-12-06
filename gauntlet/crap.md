# CRAP Testing Reference

Measure **Change Risk Anti-Patterns (CRAP)** for every function or method added or modified in the diff. Untouched functions are out of scope.

## Formula and thresholds

$$\text{CRAP}(m) = \text{comp}(m)^2 \times (1 - \text{cov}(m))^3 + \text{comp}(m)$$

- $\text{comp}(m)$: cyclomatic complexity of function $m$ ($\ge 1$).
- $\text{cov}(m)$: line or branch test coverage ratio of $m$ in $[0.0, 1.0]$.

Verdict per function:
- **Pass:** $\text{CRAP} \le 15$
- **Fix:** $15 < \text{CRAP} \le 30$ (triggers remediation)
- **Must Fix:** $\text{CRAP} > 30$ (triggers remediation)

## Procedure

1. **Identify diff-touched functions.** Intersect the diff's `+<start>,<count>` line ranges (plus untracked files) with function/method definitions in the changed files.
2. **Measure coverage deterministically.** Run the repo's installed coverage runner, scoped to the tests covering the changed modules (`dotnet test --collect:"XPlat Code Coverage"`, `pytest --cov=... --cov-report=json`, `vitest run --coverage`, `jest --coverage`, `go test -coverprofile=...`, `cargo llvm-cov --json`).
   - **Fallback script (only if install fails and user approves):** use the runtime's built-in coverage/tracing (`NODE_V8_COVERAGE=<dir>` for Node, `python3 -m trace --count` or `sys.settrace` for Python). If the runtime has no built-in coverage or instrumentation fails, record `cov = unknown` and evaluate risk from complexity + unexecuted/untested diff branches directly.
3. **Measure complexity deterministically.** Run the installed complexity tool on the changed files only (`radon cc -j`, `gocyclo`, `eslint` complexity rule, `lizard`).
   - **Fallback script (only if install fails and user approves):** run a small deterministic script (e.g. `python3` `ast` for Python, or a lexer/branch-counter script for JS/TS/Go/Rust/JVM/C-like syntax) on the diff-touched functions to count `1 + decision points` (`if`, `elif`/`else if`, `for`, `while`, `case`, `catch`, `&&`, `||`, `?:`).
4. **Compute CRAP deterministically.** Pipe normalized diff-touched function records into [`scripts/compute_crap.py`](scripts/compute_crap.py) (where `<skill-dir>` is the directory containing this file):
   - **`.NET` (`lizard --csv` + Cobertura XML) or Python (`radon cc -j` + `coverage.json`):** extract diff-scoped records directly with [`scripts/extract_crap_inputs.py`](scripts/extract_crap_inputs.py):
     ```bash
     python3 <skill-dir>/scripts/extract_crap_inputs.py --stack <dotnet|python> \
       --complexity <lizard.csv|radon.json> [--coverage <cobertura.xml|coverage.json>] \
       --diff <diff-u0.patch> [--untracked <files...>] \
       | python3 <skill-dir>/scripts/compute_crap.py
     ```
   - **Other stacks / fallback:** emit JSONL (one object per diff-touched function) with `function`, `file`, `line`, `complexity`, and either `covered` + `total` or `coverage` (`0.0`–`1.0`, or `null` for `unknown`), and pipe it into `python3 <skill-dir>/scripts/compute_crap.py`.
   - **No Python 3.7+:** install Python (with user approval) or compute the CRAP formula deterministically using the repo's installed runtime.

## Output format

[`scripts/compute_crap.py`](scripts/compute_crap.py) prints the markdown table sorted by CRAP descending and the one-line summary.

- Include **every** diff-touched function (or note explicitly if a changed file has no functions, e.g., config/data).
