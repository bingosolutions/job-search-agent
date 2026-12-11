---
name: deslop
description: Cut bloat from the current branch's changes (code and docs) in this repo. Run before every push and after every round of review fixes.
---

# Deslop

Bloat is anything that doesn't help the next person build, run, test or fix this project. Cut it without changing behavior.

## Steps

1. Diff the branch against its PR base (`git diff <base>...HEAD`), plus uncommitted changes (`git diff HEAD`) and untracked files (`git status --short`).
2. Check every changed file against the lists below.
3. Cut or rewrite what matches.
4. Run the build and test commands from `CLAUDE.md`. Both must pass.
5. Report one line per file you changed, or "No slop found."

## Docs: cut

- Decision history: who decided what, when, decision ids, "approved" lines.
- Options not taken, and facts about them.
- Done steps, status lines, "next action" lines, anything that goes stale. Except the Status column in `docs/plan.md`: the workflow keeps it current.
- The same content in two places. Keep one and link to it.
- Intros that announce what follows, recaps, hedging, filler.
- Machine specs and tool versions, unless a step depends on them.

## Code: cut

- Comments that restate the code. Keep comments that say why, such as API quirks.
- Dead code, unused imports, parameters, fields and members.
- Abstractions, options or config for work outside `docs/plan.md`.
- Placeholder or "not built yet" code paths.
- Checks for states that can't happen. try/catch that only rethrows or hides an error.
- Wrappers that only forward a call. Duplicate helpers.
- Tests that only exercise the framework or repeat another test.
