---
name: gauntlet
description: Run CRAP and mutation testing strictly against a diff after /implement-spec.
disable-model-invocation: true
---

Put a diff through **CRAP testing** and **mutation testing**, scoped strictly to changed functions and hunks. Everything outside the diff is out of scope.

Run both axes in parallel subagents (with fresh context windows) and use **deterministic-first** tooling: compute complexity, coverage, CRAP scores, and mutations with real tools and scripts rather than mental simulation.

## Steps

### 1. Pin the diff

Resolve the fixed point supplied by the user (branch, tag, commit SHA). Confirm `git rev-parse <fixed-point>` succeeds.

Compute:
- Tracked diff: `git diff --merge-base <fixed-point>`
- Untracked files: `git ls-files --others --exclude-standard`
- Changed file + line-range map: `git diff --merge-base -U0 <fixed-point>`

**Done when:** the diff is non-empty and you have the exact list of changed files and `+<start>,<count>` line ranges. If empty or invalid, stop and report.

### 2. Detect stack and deterministic tooling

Inspect the repo root (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `pom.xml`, `build.gradle`, etc.) and check which test, coverage, complexity, and mutation tools are installed.

If no test command exists to exercise the diff, stop and report the gap. Missing coverage, complexity, or mutation tools do **not** block Gauntlet: [`crap.md`](crap.md) and [`mutation.md`](mutation.md) define built-in deterministic fallbacks.

**Done when:** you have the exact test command, plus any installed coverage, complexity, and mutation tools (or `none` recorded for each missing one).

### 3. Run CRAP and Mutation in parallel

Launch two subagents concurrently with fresh context windows. Pass each only the diff commands, the changed file/line-range map, the detected tool commands, and its disclosed reference pointer:

- **CRAP subagent** — follow [`crap.md`](crap.md). Run coverage + complexity tools, compute `CRAP` for every function added or modified in the diff, and return the scored table.
- **Mutation subagent** — follow [`mutation.md`](mutation.md) (run in the background if mutation execution is long-running or shards across worktrees). Mutate only the diff's changed lines, run the targeted tests, triage survivors, and return the mutation report.

**Done when:** both subagents have returned their reports covering every changed file and hunk in the diff.

### 4. Aggregate and verdict

Present both reports side by side under `## CRAP` and `## Mutation` without merging or reranking them.

End with a **Verdict** block:
- **CRAP:** pass / warn / fail (count of functions > 30, count 15–30, worst offending function).
- **Mutation:** pass / fail (killed / total non-equivalent mutants, mutation score %, and list of `test-gap` survivors with `file:line`).
- **Scope check:** confirm zero untouched functions or lines were scored or mutated.

**Done when:** both sections and the Verdict block are reported with exact observed numbers and `file:line` citations. If CRAP has zero functions `> 30` and Mutation has zero `test-gap` survivors, Gauntlet is **green**—stop here.

### 5. Spawn implementer subagents to resolve failures

When CRAP reports functions `> 30` or Mutation reports `test-gap` survivors, shard independent issues (by changed file/module, or by axis when disjoint) across fresh **implementer subagents** running in the **background**, each in its own **worktree** on its own branch based on the current branch tip.

Pass each subagent sparse context pointers only: the fixed point, its assigned failing CRAP entries and/or `test-gap` survivors (`file:line`, original → mutated), and the test command.

Each **implementer subagent**:
- confirms its worktree is based on the current branch tip before starting, and resets onto it if not;
- calls the Skill tool with `tdd` and `small-diff` (or reads `~/.gemini/config/skills/tdd/SKILL.md` and `~/.gemini/config/skills/small-diff/SKILL.md`) and follows them for every new test and edit;
- kills assigned `test-gap` survivors by adding behavioral tests at public seams, and resolves assigned `CRAP > 30` functions by adding branch tests or simplifying the diff-touched function—strictly within diff scope;
- merges the current branch tip into its own branch and confirms the test command is green before reporting done.

**Done when:** every assigned CRAP failure and `test-gap` survivor has a completed implementer branch.

### 6. Merge and clean up worktrees

As each **implementer subagent** completes, merge its branch into the current branch with a **merger subagent**. Once all branches are merged, clean up all implementer subagent worktrees.

**Done when:** all implementer branches are merged into the current branch and zero implementer worktrees remain.

### 7. Re-verify affected scope

Re-run CRAP and Mutation (Step 3) strictly on the remediated functions and `test-gap` mutants, confirm the test command is green, and output the updated **Verdict**.

**Done when:** CRAP reports zero functions `> 30`, Mutation reports zero `test-gap` survivors, and the test suite passes.
