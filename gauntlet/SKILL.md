---
name: gauntlet
description: Run CRAP and mutation testing strictly against a diff after /implement-spec.
disable-model-invocation: true
---

Put a diff through **CRAP testing** and **mutation testing**, scoped strictly to changed functions and hunks. Everything outside the diff is out of scope.

Run both axes in parallel subagents (with fresh context windows) and use **deterministic-first** tooling: compute complexity, coverage, CRAP scores, and mutations with real tools and scripts.

**Background execution:** When running subagents or mutation shards in the background, wait for automatic completion notifications. For status or ETA checks, read the shared progress file defined in [`mutation.md`](mutation.md) directly.

## Steps

### 1. Pin the diff

Resolve the fixed point supplied by the user (branch, tag, commit SHA). Confirm `git rev-parse <fixed-point>` succeeds.

Compute:
- Tracked diff: `git -c diff.noprefix=false -c diff.mnemonicPrefix=false diff --merge-base <fixed-point>`
- Untracked files: `git ls-files --others --exclude-standard`
- Changed file + line-range map: `git -c diff.noprefix=false -c diff.mnemonicPrefix=false diff --merge-base -U0 <fixed-point>`

If `--merge-base` is unsupported or fails on a shallow clone, compute `git merge-base HEAD <fixed-point>` or fall back to `git diff <fixed-point>`. If submodules appear in the diff, recurse into changed submodules.

**Done when:** the tracked diff or untracked files list is non-empty, and you have the exact list of changed files, `+<start>,<count>` line ranges (if any), and untracked files. If both are empty or invalid, stop and report.

### 2. Detect, install, and gate deterministic tooling

Inspect the repo root and changed subdirectories (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `pom.xml`, `build.gradle`, `*.sln`/`*.csproj`, etc.) and check which test, coverage, complexity, and mutation tools are installed for each affected package.

If no test command exists to exercise the diff, stop and report the gap.

For each missing axis tool (**CRAP**: coverage or complexity; **Mutation**: diff-scoped mutation runner):
1. **Install first.** Attempt to install a standard tool for the stack (e.g., `dotnet tool install -g dotnet-stryker`, `cargo install cargo-mutants`, `pip install radon mutmut`, `npx` / dev tool install).
2. **If installation fails, ask the user** (per failed axis) whether to:
   - Write and run a fallback script using [`crap.md`](crap.md) or [`mutation.md`](mutation.md), **or**
   - Terminate that axis's flow. Terminating one axis does **not** impact the other (e.g., terminating Mutation still runs CRAP, and vice versa). If both axes are terminated, stop.

**Done when:** you have the exact test command(s) for all affected packages, and each axis either has an installed tool, user approval to run a fallback script, or user-confirmed termination.

### 3. Run active axes in parallel

Launch subagents concurrently with fresh context windows for each active axis (skip any axis terminated in Step 2). Pass each only the diff commands, the changed file/line-range map, the detected/installed tool commands, and its disclosed reference pointer:

- **CRAP subagent** — follow [`crap.md`](crap.md). Run coverage + complexity tools (or the user-approved fallback script), compute `CRAP` for every function added or modified in the diff, and return the scored table.
- **Mutation subagent** — follow [`mutation.md`](mutation.md) (run in the background if mutation execution is long-running or shards across worktrees). Mutate only the diff's changed lines (using the installed tool or the user-approved fallback script), run the targeted tests, triage survivors, and return the mutation report.

**Done when:** every active subagent has returned its report covering every changed file and hunk in the diff.

### 4. Aggregate and verdict

Present active axis reports side by side under `## CRAP` and `## Mutation`, keeping each axis's own ranking (mark any terminated axis as `terminated by user`).

End with a **Verdict** block:
- **CRAP:** pass / fix / must fix / terminated by user (counts of `Must Fix` and `Fix` per [`crap.md`](crap.md); plus worst offending function).
- **Mutation:** pass / fail / terminated by user (killed / total non-equivalent mutants, mutation score %, and list of `test-gap` survivors with `file:line`).
- **Scope check:** confirm zero untouched functions or lines were scored or mutated.

**Done when:** active sections and the Verdict block are reported with exact observed numbers and `file:line` citations. If every active axis is green (CRAP has zero functions above the remediation gate in [`crap.md`](crap.md) and Mutation has zero `test-gap` survivors), Gauntlet is **green**—stop here.

### 5. Spawn implementer subagents to resolve failures

When CRAP reports functions above the remediation gate or Mutation reports `test-gap` survivors, shard independent issues (by changed file/module, or by axis when disjoint) across fresh **implementer subagents** running in the **background**, each in its own **isolated git worktree** (using the harness's isolated worktree option if available, or `git worktree add`) on its own branch based on the current branch tip. Sync any uncommitted or untracked changes into the worktree (commit first, or apply the diff and copy untracked files) before starting.

Pass each subagent sparse context pointers only: the fixed point, its assigned CRAP remediation entries and/or `test-gap` survivors (`file:line`, original → mutated), and the test command.

Each **implementer subagent**:
- confirms its worktree is based on the current branch tip before starting, and resets onto it if not;
- loads or reads the `tdd` and `small-diff` skills and follows them for every new test and edit;
- kills assigned `test-gap` survivors by adding behavioral tests at public seams, and resolves assigned CRAP remediation entries by adding branch tests or simplifying the diff-touched function—strictly within diff scope;
- merges the current branch tip into its own branch and confirms the test command is green before reporting done.

**Done when:** every assigned CRAP remediation entry and `test-gap` survivor has a completed implementer branch.

### 6. Merge and clean up worktrees

As each **implementer subagent** completes, merge its branch into the current branch with a **merger subagent** and delete the merged local branch (`git branch -d <branch>`). Once all branches are merged, clean up all implementer subagent worktrees.

**Done when:** all implementer branches are merged into the current branch and zero implementer worktrees remain.

### 7. Re-verify affected scope

Re-run CRAP and Mutation (Step 3) strictly on the remediated functions and `test-gap` mutants, confirm the test command is green, and output the updated **Verdict**.

**Done when:** every active axis is green (CRAP reports zero functions above the remediation gate; Mutation reports zero `test-gap` survivors) and the test suite passes.
