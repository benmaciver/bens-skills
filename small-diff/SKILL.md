---
name: small-diff
description: Ship the smallest possible diff that satisfies the requirement while preserving code quality and design boundaries.
disable-model-invocation: true
---

Make the **tightest** change that satisfies the requirement while preserving code quality.

## Diff discipline

- **Minimal footprint.** Touch only the files and lines required for the change; leave unrelated code, formatting, and adjacent issues untouched.
- **Match existing patterns.** Follow the repository's conventions, naming, and style in the touched scope.
- **Zero speculative abstractions.** Add abstractions only at real boundaries or with multiple implementations.
- **Separate refactors.** Keep behavior changes and structural refactors in separate steps; refactor only on green tests.

## Quality in touched scope

- **Express intent.** Use domain names, question-style booleans (`isValid`, `shouldRetry`), and small single-purpose functions; split when abstraction levels mix.
- **Keep files small.** Split source files along cohesive boundaries before they pass ~300–400 lines; never keep piling logic into an oversized file.
- **Respect layer boundaries.** Keep entry points thin (parse, validate, map), business rules in domain or application layers, and transport or persistence shapes at edges.
- **Explicit dependencies.** Pass dependencies via constructors or parameters and keep runtime state explicit.
- **Fail fast at boundaries.** Validate invalid input early with actionable errors, domain-specific error types when failure classes differ, and structured context in logs (omitting secrets and PII).
- **Rare comments.** Let names and structure carry what the code does; comment only to explain **why** (non-obvious rules, constraints, consequences).
- **Clean finish.** Delete dead code, commented-out code, and unused imports in the touched scope.

## Completion criteria

- Every modified line is strictly required for the task and expresses intent clearly.
- Tests cover the behavior change and pass.
- Linter and formatter pass on the modified scope.
