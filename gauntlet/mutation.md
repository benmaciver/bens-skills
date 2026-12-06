# Mutation Testing Reference

Mutate **only** the lines and hunks added or modified in the diff. Code outside the diff is out of scope.

## 1. Prefer deterministic diff-scoped tools

Check if the repo or environment has a mutation runner that accepts diff or line-range targeting:

- **Rust:** `cargo mutants --in-diff <patch-file>`
- **.NET:** `dotnet stryker --since:<committish>` (or `-m "<glob>{<start>..<end>}"` for exact text spans; see `.NET` diff scoping below)
- **JS/TS:** `npx stryker run --mutate "<file>:<startLine>-<endLine>,..."`
- **Python:** `mutmut` (configure `paths_to_mutate` to changed files; filter/discard mutants outside diff line ranges)
- **Go:** `gremlins` / `go-mutesting` (target changed packages; filter results to diff line ranges)
- **JVM:** `pitest` (`targetClasses` scoped to changed classes; filter to diff lines)

Run the tool against the relevant test suite and collect every mutant on the diff lines.

### `.NET` (`dotnet stryker`) diff scoping

1. **Resolve `--since` refs:** When `dotnet stryker --since:<fixed-point>` fails with a missing branch/tag/commit error, resolve `<fixed-point>` to a branch or tag ref (e.g., `git describe --tags --exact-match <fixed-point>` or the merge-base branch ref) and re-run `--since:<resolved-ref>`.
2. **Span-scope `-m`:** When `--since` remains unavailable, filter with Stryker.NET's `{<start>..<end>}` text-span syntax (`-m "**/File.cs{<start>..<end>}"`) rather than whole-file globs (`file.cs:10-20` is unsupported).
3. **Mutant-count sanity check:** Before executing whole-file `-m` targets, check the diff-to-file size ratio and Stryker's initial mutant-creation count. When whole-file `-m` would generate >3× the diff's executable lines (or >100 out-of-diff mutants), stop and narrow to `--since:<resolved-ref>`, `{<start>..<end>}` spans, or the worktree-sharded fallback on diff lines only.

## 2. Worktree-sharded fallback (only if install fails and user approves)

When no diff-scoped mutation tool is available, installation failed, and the user chose the fallback script in Step 2, shard changed files/hunks across at most half of available CPU cores (minimum 1) **background subagents**, each in its own **isolated git worktree** (using the harness's isolated worktree option if available, or `git worktree add`, syncing any uncommitted or untracked changes first) so the main working tree stays clean:

1. **Pinned operator set (deterministic, fixed across rounds):** generate mutants strictly on the diff's executable lines using **only** these four operator classes, fixed across rounds:
   - **Conditionals:** negate (`==` ↔ `!=`, `if cond` ↔ `if !cond`), flip `&&` ↔ `||`
   - **Boundaries:** `<` ↔ `<=`, `>` ↔ `>=`, `+ 1` ↔ `- 1`
   - **Arithmetic / values:** `+` ↔ `-`, `*` ↔ `/`, `true` ↔ `false`
   - **Returns / calls:** early-return constant/null, drop non-void side-effect statement
2. Each background subagent applies one mutant at a time in its isolated worktree, runs the **smallest relevant test command** with concurrency capped to avoid CPU contention and hangs (cap worker/build concurrency for the stack; for .NET `dotnet test` pass `-m:1 --blame-hang-timeout 15s /nr:false`), records `killed` | `survived` | `timeout` | `compile-error`, and reverts the edit before the next mutant.
3. **Live progress reporting:** Before launching shards, the mutation analyst creates one shared progress file path in a temporary or scratch directory (e.g., `/tmp/gauntlet-progress-<id>.json` or `<scratch>/progress.json`) and passes it to every shard runner. After each mutant (or batch), each shard runner atomically updates that single progress file (e.g., writing per-shard state or merging under a lock and atomically replacing the file from a temp file) with `completed/total`, `killed`, `survived`, `timeout`, and elapsed time.

## 3. Triage every survivor

Classify each `survived` mutant as one of:
- **`test-gap`**: a real behavioral change on the diff that existing tests fail to catch. State the exact mutation and the missing assertion.
- **`equivalent`**: semantics are identical (e.g., unreachable branch, dead value, identical boundary). State why.

## 4. Score and output format

Compute **mutation score** over non-equivalent mutants:

$$\text{Score} = \frac{\text{killed}}{\text{killed} + \text{survived}_{\text{test-gap}}}$$

Pipe triaged mutant JSONL (`file`, `line`, `original`, `mutated`, `status`, plus `triage` for `survived` and optional `note`) into [`scripts/compute_mutation_score.py`](scripts/compute_mutation_score.py) (where `<skill-dir>` is the directory containing this file; if Python 3.7+ is missing, install it with user approval or compute the score deterministically using the repo's installed runtime) to filter out-of-diff mutants and print the deterministic report:

```bash
python3 <skill-dir>/scripts/compute_mutation_score.py \
  [--diff <diff-u0.patch>] [--untracked <files...>] < mutants.jsonl
```
