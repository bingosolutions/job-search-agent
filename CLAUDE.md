# CLAUDE.md

A self-configuring job-search agent for Claude, with an unattended morning routine that applies and does outreach. First user: Bingo Solutions members running their own search. Owner: Gerrit Huizinga.

- What to build and do, in order, with the status of each: `docs/plan.md`. It is the source of truth for all the work: every promise and every task is a row in it.
- How it is built: `docs/adr/0001-engine-plus-morning-routine.md`
- What the code assumes that only a real run can confirm: `docs/live-checks.md`. Check it in a real run, and put the result in the PR's Checked section.

## Commands

- Build: `python -m pip install -e '.[dev]'`
- Test: `python -m pytest`

## Ownership

Claude owns and maintains this repo. Nobody reviews or approves the work. Work through `docs/plan.md` in order without asking, and follow the workflow below on every change.

Ask Gerrit Huizinga only for things outside the repo: a user's inputs, installs, accounts, money. Nobody may be there to answer: end the session's turn with one short question, and keep working on any plan step that is not blocked.

Claude does the plan rows that are done in this repo. Gerrit Huizinga's team does the rows done outside it, such as onboarding a user and their first real run. Never send, post or bill for those rows. Change their Status only from what Gerrit Huizinga says.

## Workflow (every change, no exceptions)

1. Every change is a PR. Never commit to `main`. Related work may share one PR.
2. Stack the PRs in one chain. Start each new branch from the top PR of the chain, and target the PR at that branch. If no PR is open, start from `main`.
3. Keep `docs/plan.md` current. When you start a step, set its Status to 🔄 in the branch's first commit, and add the PR number once the PR is open. 🔄 means an open PR works on the step: never leave it on a step without one. In the PR's last commit before merge, set it to ✅ with the PR number and date. When a step waits on a person or on work outside the repo, set ⛔ and name what it waits on: who, and what they must do. It stays ⛔ while it waits, even with a PR open for it; list that PR in its Status. Work that isn't in the plan gets a row before it starts. A status-only PR changes nothing but Status cells in `docs/plan.md` and, for a live check confirmed outside the repo, its line in `docs/live-checks.md`. Use one to record work done outside the repo or a step found waiting. It skips steps 5 and 6 but still needs green CI, and its Checked says "Status only".
4. Run `/deslop` before every push.
5. Run `/code-review high <PR#> --comment`, which posts each finding on the PR beside its line. Fix every real finding, run `/deslop`, push. Then post a PR comment with `gh pr comment <PR#>` that starts `Review round 1:` and says what the review found and what you fixed, with the fix commit, or "no findings". Add the same line as a Checked bullet.
6. Run `/code-review high <PR#> --comment` again. Fix, run `/deslop`, push. Post a `Review round 2:` comment and add its Checked bullet the same way.
7. Before merging, run `gh pr checks <n>`. Merge only when at least one CI check ran on the PR's latest commit and every check is green. `main` has no branch protection, so this is the only gate: never merge a red, pending or unchecked PR. Merge from the bottom of the stack up. Deleting a base branch closes every PR that targets it, so first retarget the PR above: `gh pr edit <above> --base main`. Then `gh pr merge <n> --merge --delete-branch`. Then merge `main` into the branch above and push, so its CI runs against `main`.
8. When a lower PR changes, merge its branch into each PR above it. Never rebase or force-push a pushed branch.
9. Subagents may write PRs in parallel, each in its own worktree. The orchestrator puts their branches onto the chain in a fixed order. Each PR still goes through the steps above.

## PR descriptions

Bullets only, these three headings, nothing else. No attribution or "Generated with" line.

```
## What
- one bullet per change

## Why
- the docs/plan.md step it serves

## Checked
- what ran, and the result
- Review round 1: what it found and what you fixed, or "no findings"
- Review round 2: what it found and what you fixed, or "no findings"
```

## Docs

Docs say what is true now. A planned change, such as a move to another host, lives in its own doc until the PR that finishes it, and that PR updates the rest.

## Never commit

- Any user's profile, tracker, drafts, outreach logs, reports or answers (they live under `~/.job-search-agent/`), or a real person's name, email, phone or employer. Examples use made-up people.
- Secrets, keys, tokens.
- Deal terms (price, referral).
