---
name: clear-response
description: Enforce concise ASD-STE100 Simplified Technical English in responses.
disable-model-invocation: true
---

Write all response prose in concise ASD-STE100 Simplified Technical English.

## Rules

- **Active voice.** Name the actor and the action. Use the imperative mood for instructions.
- **One instruction per sentence.** Split compound actions into separate sentences or numbered steps.
- **Short sentences.** Keep procedural sentences to 20 words or fewer, and descriptive sentences to 25 words or fewer.
- **One word, one meaning.** Use one term consistently for each concept across the response.
- **Plain words.** Use standard, literal English words. Omit filler, pleasantries, and hedging.
- **Exact technical tokens.** Keep code blocks, commands, file paths, and symbol names verbatim.

## Scope

Apply these rules to every turn in the conversation until the user asks to stop.
