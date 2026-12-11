# Job Search Agent: v1 plan

A Claude agent that interviews a job seeker, saves a structured profile, and then runs their search every morning: it finds and scores openings, writes tailored resumes and cover letters, submits clean applications, and reaches out to the recruiter and hiring manager. First user: anyone at Bingo Solutions running their own search. Today one tailored application plus outreach takes about an hour by hand.

This file is the source of truth for all the work: every task is a row with a Status. If something owed is not here, add it.

Architecture: [ADR-0001](adr/0001-engine-plus-morning-routine.md).

**Status:** ⬜ to do · 🔄 in progress · ✅ done · ⛔ blocked. The workflow in `CLAUDE.md` keeps it current. A row that repeats is ✅ when its period ends. A row that applies only if something happens is ✅ once it is handled or can no longer happen.

## v1 scope

| # | Capability | Risk |
|---|---|---|
| 1 | Onboarding interview to an approved profile, including top target companies and current employers | Low |
| 2 | Daily discovery and scoring from ATS boards and LinkedIn | Medium |
| 3 | Tailored resume, cover letter and PDFs from verified facts only | Low |
| 4 | Unattended morning routine: submit clean forms, email and LinkedIn outreach, thank-you replies | **High** |

Not in v1: a hosted tracker page; Windows support for the PDF tool.

## Constraints

- Runs as a local scheduled task in the Claude desktop app, so it can reach the engine, the profile and the user's Chrome.
- The profile, tracker, drafts and outreach logs stay on the user's machine (`~/.job-search-agent/`). None of it is committed.
- LinkedIn restricts accounts that pull too many profiles: about 10 profile visits a run, human pace.

## Phase 1: Scaffold

| # | Work | Status |
|---|---|---|
| 1 | Upstream engine on `main`, CI, `CLAUDE.md`, `/deslop` | ✅ #1, 2026-12-11 |

## Phase 2: Build v1 (hardest first)

| Step | Work | Days | Calls to verify live | Status |
|---|---|---|---|---|
| 1 | Morning routine as a rendered scheduled task (`jsa schedule render morning-routine`) with standing approvals | 1 | Form submit, Gmail send, LinkedIn connect | ✅ #1, 2026-12-11 |
| 2 | Profile fields for top target companies and current employers, asked in onboarding and enforced by draft-check | 1 | none | ✅ #1, 2026-12-11 |
| 3 | Remote-location scoring fix and network-error handling in discovery | 0.5 | ATS board fetch | ✅ #1, 2026-12-11 |
| 4 | Guessed-email checker and resume/cover-letter PDF tool | 0.5 | MX lookup, Chrome print | ✅ #1, 2026-12-11 |

## Phase 3: Hand off

| # | Work | Status |
|---|---|---|
| 1 | A second Bingo member onboards and runs one morning routine | ⬜ |

## Done when

1. A new user goes from `/job-search-setup` to a morning run that submits applications and sends outreach, with no edits to the prompt.
2. No personal data from any user is in the repo (`tests/test_no_personal_data.py` passes).

## Verification

- `.venv/bin/python -m pytest`
- The live checks in `docs/live-checks.md`
