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

When no diff-scoped mutation tool is available, installation failed, and the user chose the fallback script in Step 2, shard changed files/hunks across at most `max(1, nproc / 2)` **background subagents**, each in its own **isolated git worktree** (`branch` or `share` workspace) so the main working tree stays clean:

1. **Pinned operator set (deterministic, fixed across rounds):** generate mutants strictly on the diff's executable lines using **only** these four operator classes—never add ad-hoc operators or expand scope across rounds:
   - **Conditionals:** negate (`==` ↔ `!=`, `if cond` ↔ `if !cond`), flip `&&` ↔ `||`
   - **Boundaries:** `<` ↔ `<=`, `>` ↔ `>=`, `+ 1` ↔ `- 1`
   - **Arithmetic / values:** `+` ↔ `-`, `*` ↔ `/`, `true` ↔ `false`
   - **Returns / calls:** early-return constant/null, drop non-void side-effect statement
2. Each background subagent applies one mutant at a time in its isolated worktree, runs the **smallest relevant test command** with concurrency capped to avoid CPU contention and hangs (pass `-m:1`, and for .NET `dotnet test` pass `-m:1 --blame-hang-timeout 15s /nr:false`), records `killed` | `survived` | `timeout` | `compile-error`, and reverts the edit before the next mutant.
3. **Live progress reporting:** Before launching shards, the mutation analyst creates one shared progress file path in its scratch directory (e.g., `<scratch>/progress.json`) and passes it to every shard runner. After each mutant (or batch), each shard runner atomically updates that single progress file (e.g., writing per-shard state or merging under a lock and atomically `mv`-ing a temp file) with `completed/total`, `killed`, `survived`, `timeout`, and elapsed time.

## 3. Triage every survivor

Classify each `survived` mutant as one of:
- **`test-gap`**: a real behavioral change on the diff that existing tests fail to catch. State the exact mutation and the missing assertion.
- **`equivalent`**: semantics are identical (e.g., unreachable branch, dead value, identical boundary). State why.

## 4. Score and output format

Compute **mutation score** over non-equivalent mutants:

$$\text{Score} = \frac{\text{killed}}{\text{killed} + \text{survived}_{\text{test-gap}}}$$

Return:
1. Summary counts: `total`, `killed`, `survived (test-gap)`, `survived (equivalent)`, `timeout`, `mutation score %`.
2. Table of **every `test-gap` survivor**: `file:line`, original → mutated, and what test assertion would kill it.
3. Brief list of `equivalent` mutants (one line each).
