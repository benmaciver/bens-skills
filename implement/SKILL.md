---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

If the user passes a spec or ticket reference, read the matching file from `.cursor/specs/` or `.cursor/tickets/` (and any linked spec) and state its title before starting. If the reference is ambiguous or missing, ask.

Call the Skill tool with "tdd" where possible, at pre-agreed seams. Also call skill tool "small-diff" when writing code.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once done, commit your work to the current branch.

Then spawn a fresh subagent to run the `code-review` skill on the current branch. Fix all issues raised by the code review in a single fresh **implementer subagent**, and commit any fixes on top.

## Completion criterion

`/implement` is complete—and ready for any follow-up task—only when all three conditions hold:
- `code-review` reports zero hard violations on the current branch.
- All remediation fixes are committed to the current branch.
- The full test suite passes on the final committed state.
