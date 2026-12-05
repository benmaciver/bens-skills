# Mutation Testing Reference

Mutate **only** the lines and hunks added or modified in the diff. Code outside the diff is out of scope.

## 1. Prefer deterministic diff-scoped tools

Check if the repo or environment has a mutation runner that accepts diff or line-range targeting:

- **Rust:** `cargo mutants --in-diff <patch-file>`
- **JS/TS:** `npx stryker run --mutate "<file>:<startLine>-<endLine>,..."`
- **Python:** `mutmut` (configure `paths_to_mutate` to changed files; filter/discard mutants outside diff line ranges)
- **Go:** `gremlins` / `go-mutesting` (target changed packages; filter results to diff line ranges)
- **JVM:** `pitest` (`targetClasses` scoped to changed classes; filter to diff lines)

Run the tool against the relevant test suite and collect every mutant on the diff lines.

## 2. Worktree-sharded fallback (no mutation tool installed or no diff-scoped support)

When no mutation tool is installed or none supports diff/line-range targeting, shard the changed files/hunks across **background subagents**, each in its own **isolated git worktree** (`branch` or `share` workspace) so the main working tree stays clean:

1. Generate concrete, deterministic mutants strictly on the diff's executable lines:
   - **Conditionals:** negate (`==` ↔ `!=`, `if cond` ↔ `if !cond`), flip `&&` ↔ `||`
   - **Boundaries:** `<` ↔ `<=`, `>` ↔ `>=`, `+ 1` ↔ `- 1`
   - **Arithmetic / values:** `+` ↔ `-`, `*` ↔ `/`, `true` ↔ `false`
   - **Returns / calls:** early-return constant/null, drop non-void side-effect statement
2. Each background subagent applies one mutant at a time in its isolated worktree, runs the **smallest relevant test command**, records `killed` | `survived` | `timeout` | `compile-error`, and reverts the edit before the next mutant.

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
