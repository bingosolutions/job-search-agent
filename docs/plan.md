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

**Needs:** steps whose code this one builds on. **Touches:** files or folders it changes; a bare `.py` name is under `src/jobsearch_agent/`, other paths are from the repo root. **Lane:** steps in one lane stack; lanes run at the same time.

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| 1 | Morning routine as a rendered scheduled task (`jsa schedule render morning-routine`) with standing approvals | — | `schedule.py` | v1 | 1 | Form submit, Gmail send, LinkedIn connect | ✅ #1, 2026-12-11 |
| 2 | Profile fields for top target companies and current employers, asked in onboarding and enforced by draft-check | — | `profile.py`, schema, `onboarding/` | v1 | 1 | none | ✅ #1, 2026-12-11 |
| 3 | Remote-location scoring fix and network-error handling in discovery | — | `discover.py` | v1 | 0.5 | ATS board fetch | ✅ #1, 2026-12-11 |
| 4 | Guessed-email checker and resume/cover-letter PDF tool | — | `tools/` | v1 | 0.5 | MX lookup, Chrome print | ✅ #1, 2026-12-11 |

## Phase 3: v2 improvements

Each group is one lane. A group's logic lives in its own module; shared files (schema, `profile.py`, `schedule.py`, `cli.py`) only get small additions, so sharing only those files does not put two steps in one lane: a new step joins the lane of its own module.

### Group A: safety and reliability

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| A1 | Dry-run mode: the whole morning routine without submitting or sending (idea 24) | 1–4 | `safety.py`, `paths.py`, `cli.py`, `schedule.py` | A | 0.5 | none | ✅ #6, 2026-12-11 |
| A2 | Pause switch: one file outside the profile stops all sending at once (idea 25) | 1–4 | `safety.py`, `paths.py`, `cli.py`, `schedule.py` | A | 0.5 | none | ✅ #6, 2026-12-11 |
| A3 | Run log and recovery: the next run resumes unfinished forms and emails (idea 26) | 1–4 | `safety.py`, `paths.py`, `cli.py`, `schedule.py` | A | 1 | none | ✅ #6, 2026-12-11 |
| A4 | Mailbox health: bounce rate over time lowers the daily email limit (idea 15) | 1–4 | `safety.py`, `paths.py`, `cli.py`, `schedule.py` | A | 0.5 | Gmail bounce search | ✅ #6, 2026-12-11 |
| A5 | Email-format cache per company domain (idea 16) | 1–4 | `safety.py`, `paths.py`, `cli.py`, `schedule.py` | A | 0.5 | none | ✅ #6, 2026-12-11 |

### Group B: funnel and strategy

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| B1 | Funnel report: applied, replied, interviewed by role type, company group, channel, cover letter, contact (idea 1) | 1–4 | `funnel.py`, `evaluate.py`, `profile.py`, schema, `schedule.py` | B | 1 | none | ✅ #8, 2026-12-11 |
| B2 | Weekly strategy review task that proposes profile changes for approval (idea 2) | 1–4 | `funnel.py`, `evaluate.py`, `profile.py`, schema, `schedule.py` | B | 0.5 | none | ✅ #8, 2026-12-11 |
| B3 | Variant testing for cover-letter openings and outreach styles (idea 3) | 1–4 | `funnel.py`, `evaluate.py`, `profile.py`, schema, `schedule.py` | B | 0.5 | none | ✅ #8, 2026-12-11 |
| B4 | Fit-first ranking from reply rates (idea 4) | 1–4 | `funnel.py`, `evaluate.py`, `profile.py`, schema, `schedule.py` | B | 0.5 | none | ✅ #8, 2026-12-11 |
| B5 | No-interview check: flag a group after N applications with no replies (idea 5) | 1–4 | `funnel.py`, `evaluate.py`, `profile.py`, schema, `schedule.py` | B | 0.5 | none | ✅ #8, 2026-12-11 |

### Group C: application quality

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| C1 | Headline facts in the profile, led with in every draft (idea 6) | 1–4 | `quality.py`, `links.py`, `profile.py`, schema | C | 0.5 | none | ✅ #4, 2026-12-11 |
| C2 | Products used: yes, no and ask lists; ask blocks submit (idea 7) | 1–4 | `quality.py`, `links.py`, `profile.py`, schema | C | 0.5 | none | ✅ #4, 2026-12-11 |
| C3 | Saved form answers: employer addresses, name pronunciation, start date (idea 8) | 1–4 | `quality.py`, `links.py`, `profile.py`, schema | C | 0.5 | none | ✅ #4, 2026-12-11 |
| C4 | Resume templates and a one-page check (idea 9) | 1–4 | `quality.py`, `links.py`, `profile.py`, schema | C | 0.5 | Chrome print | ✅ #4, 2026-12-11 |
| C5 | Posting keyword match check from verified facts only (idea 10) | 1–4 | `quality.py`, `links.py`, `profile.py`, schema | C | 0.5 | none | ✅ #4, 2026-12-11 |
| C6 | Portfolio links per role type (idea 11) | 1–4 | `quality.py`, `links.py`, `profile.py`, schema | C | 0.25 | none | ✅ #4, 2026-12-11 |

### Group D: outreach

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| D1 | Follow-up timing: a nudge after N days, then stop (idea 12) | 1–4 | `outreach.py`, `profile.py`, schema, `schedule.py` | D | 0.5 | none | ✅ #5, 2026-12-11 |
| D2 | Pre-approved thank-you queue (idea 13) | 1–4 | `outreach.py`, `profile.py`, schema, `schedule.py` | D | 0.5 | LinkedIn message | ✅ #5, 2026-12-11 |
| D3 | Referral finder: 1st-degree connections at the company, referral ask drafted (idea 14) | 1–4 | `outreach.py`, `profile.py`, schema, `schedule.py` | D | 0.5 | LinkedIn connections | ✅ #5, 2026-12-11 |

### Group E: interviews and offers

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| E1 | Interview prep brief when a yes arrives (idea 17) | 1–4 | `interviews.py`, schema, `schedule.py` | E | 0.5 | none | ✅ #7, 2026-12-11 |
| E2 | Scheduling helper: time offers from availability windows in the profile, no calendar connector (idea 18) | 1–4 | `interviews.py`, schema, `schedule.py` | E | 0.5 | none | ✅ #7, 2026-12-11 |
| E3 | Offer comparison (idea 19) | 1–4 | `interviews.py`, schema, `schedule.py` | E | 0.5 | none | ✅ #7, 2026-12-11 |
| E4 | Salary research per role for pay questions (idea 20) | 1–4 | `interviews.py`, schema, `schedule.py` | E | 0.5 | Web search | ✅ #7, 2026-12-11 |

### Group F: visibility

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| F1 | Private pipeline page as a local HTML file (idea 21) | 1–4 | `pages.py`, `schedule.py` | F | 0.5 | Browser render | ✅ #3, 2026-12-11 |
| F2 | Phone summary: short morning notification (idea 22) | 1–4 | `pages.py`, `schedule.py` | F | 0.25 | Notification | ✅ #3, 2026-12-11 |
| F3 | Answer-everything page: all open questions in one form, imported to the answers file (idea 23) | 1–4 | `pages.py`, `schedule.py` | F | 0.5 | Browser render | ✅ #3, 2026-12-11 |

### Group G: operations

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| G1 | Live-check runner for `docs/live-checks.md` (idea 27) | 1–4 | `livechecks.py` | G | 0.5 | Forms, Gmail, LinkedIn | ✅ #9, 2026-12-11 |
| G2 | Importer from an existing setup, run only as a dry run into a preview folder (idea 28) | 1–4 | `importer.py` | G | 1 | none | ✅ #9, 2026-12-11 |
| G3 | Multi-user: list users, render every user's routine (idea 29) | 1–4 | `cli.py` | G | 0.25 | none | ✅ #9, 2026-12-11 |
| G4 | Bingo product docs: client setup guide and offer one-pager, no pricing (idea 30) | 1–4 | `docs/bingo/` | G | 0.25 | none | ✅ #9, 2026-12-11 |
| G5 | Importer writes Group C's field names (`form_answers.employer_addresses`, `background.products_used`) | 1–4 | `importer.py` | G | 0.25 | none | ✅ #10, 2026-12-11 |
| G6 | The morning routine proposes new competitors in its report instead of editing the profile | 1–4 | `schedule.py` | G | 0.1 | none | ✅ #11, 2026-12-11 |
| G7 | Importer translates old outreach statuses, email channels and sent follow-ups so `jsa nudges` can read them | 1–4 | `importer.py` | G | 0.25 | none | ✅ #13, 2026-12-11 |
| G8 | Account-walled portals: the morning routine preps them and lists one sign-in batch; a live session signs in with Google on the user's yes; playbooks for iCIMS, Workday, UKG, Breezy and Easy Apply | 1–4 | `schedule.py`, `workflows/` | G | 0.25 | Forms | ✅ #14, 2026-12-14 |

### Group H: Bingo process

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| H1 | Lanes in `CLAUDE.md` and the plan's Needs, Touches and Lane columns | — | `CLAUDE.md`, `docs/plan.md` | H | 0.1 | none | ✅ #15, 2026-12-14 |

### Group I: find the hiring team

The routine finds the recruiter and hiring manager with its own web search (`site:linkedin.com/in` queries), so no outside people API or key is needed. Research: [competitors](research/competitors.md), [owned approach](research/owned-approach.md).

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| I1 | `jsa people`: search queries per company and team, parse result titles into name, title and company, keep only same-company recruiters and managers, drop anyone off limits, cache in `people.csv` so found people are reused before searching again | — | `people.py`, `cli.py` | I | 0.5 | Web search result titles | ✅ #16, 2026-12-14 |
| I2 | Morning routine: find the two people with `jsa people` before any LinkedIn search, reuse their links for connect requests, count a person fresh for email only once their profile shows the company (`people confirm`), mark bounced addresses so they are never retried | I1 | `schedule.py`, `safety.py`, `workflows/`, `docs/safety.md` | I | 0.5 | Web search, LinkedIn profile | ✅ #16, 2026-12-14 |
| I3 | Job-change check: before a nudge, open the person's saved profile and skip the nudge if they have left the company | I1 | `outreach.py`, `cli.py` | I | 0.25 | LinkedIn profile | ✅ #16, 2026-12-14 |
| I4 | Who gets the outreach, as a profile option (`outreach_contacts`): two people, or one person per role picked for the best chance of a reply (recruiter first), connected with from the search result or posting where possible. A cap on connection requests a run (`linkedin_invites_per_run`); roles it leaves out wait in `jsa to-send` for the next run | I2 | `people.py`, `outreach.py`, `schedule.py`, `profile.py`, schema, `cli.py` | I | 0.5 | LinkedIn connect from a search result | ✅ #17, 2026-12-18 |

Not in v1: an SMTP mailbox check (needs a self-hosted server with port 25 open, such as Reacher on a VPS); outside email finders (Hunter, Monid).

### Group J: the installed task matches the engine

A user's installed morning task must be what `jsa schedule render` gives from their profile ([scheduled-tasks.md](scheduled-tasks.md#keeping-an-installed-task-aligned)). Each step ports a rule that was hand-added to an installed task as a generic profile option. Lane I, because they change the outreach and safety text that I2 and I3 changed.

| Step | Work | Needs | Touches | Lane | Days | Calls to verify live | Status |
|---|---|---|---|---|---|---|---|
| J1 | The alignment rule in the docs: a hand-added rule in an installed task is drift, ported here as an option | — | `docs/`, `onboarding/` | I | 0.1 | none | ✅ #17, 2026-12-18 |
| J2 | Daily target up to 50 applications. Above 10 the routine works in batches of 10 and appends each to the report, prefers forms that need no account, lists account-only sites instead of preparing them (top targets aside), keeps a base resume per role family, reports submitted roles as table rows, and says what stopped it when it misses the target | 1, G8 | `schedule.py`, `profile.py`, schema | I | 0.5 | A run cut off between batches | ✅ #17, 2026-12-18 |
| J3 | Cold email switch (`cold_email`): off means LinkedIn-only outreach, no nudges, no address research or email queue; email only as in-thread replies, which the bounce-rate limit does not hold back | A4, D1, I2 | `schedule.py`, `safety.py`, `outreach.py`, `profile.py`, schema | I | 0.5 | Gmail in-thread reply | ✅ #17, 2026-12-18 |
| J4 | Unknown products (`unknown_product`): hold the application, or leave the product out and submit, holding only when the form asks about it | C2 | `quality.py`, `schedule.py`, `profile.py`, schema | I | 0.25 | A form that asks about a product | ✅ #17, 2026-12-18 |
| J5 | Questions wait for the end: the run sets a blocked role aside, finishes everything else, then lists every question and open tab once at the top of the report | 1 | `schedule.py` | I | 0.1 | none | ✅ #17, 2026-12-18 |
| J6 | Interview self-booking (`interview_booking: auto`): a yes with a self-scheduling link is booked at the earliest offered time that passes `jsa slot-check` (availability windows, blocked dates, no overlap with the configured calendars, buffers around other interviews and work appointments), then added to the one write calendar with full details and alerts, logged and prepped; non-call deadlines get a 30-minute block and an all-day event; an expired link or no passing time goes to the user. Default `ask` keeps today's drafted reply | E1, E2, J5 | `interviews.py`, `schedule.py`, `profile.py`, schema, `cli.py`, `workflows/`, `docs/`, `onboarding/` | I | 0.5 | Booking on a scheduling page, calendar connector read and write | ✅ #18, 2026-12-23 |
| J7 | Video applications (`skip_video_applications`): search and drafting drop a role whose application needs a video of the user; `evaluate` excludes it from `video_required` or the description, and a form that asks for one is set to skipped and listed under "Not prepared and why" | 1 | `evaluate.py`, `schedule.py`, `profile.py`, schemas | I | 0.25 | A form that asks for a video mid-way | ✅ #19, 2026-12-23 |
| J8 | Daily follow-ups: `jsa nudges` lists LinkedIn contacts as well as email, one entry per person with its channel, only while the role is applied; email only to an address flagged verified (published, or the person wrote first); `followup.nudge_interval_days` and `followup.max_nudges`; step 10b runs every run, also with `cold_email: false` | D1, J3 | `outreach.py`, `schedule.py`, `safety.py`, `profile.py`, `importer.py`, schema | I | 0.5 | A LinkedIn message to an accepted invite; nothing to a pending one | ✅ #19, 2026-12-23 |
| J9 | Daily target up to 100 applications (`applications_per_day` maximum 100); the LinkedIn visit and invite limits stay unchanged | J2 | schema, docs | I | 0.1 | A 100-target run: batches, report and run log | ✅ #19, 2026-12-23 |
| J10 | Keep going to the target (`keep_going_until_target`): the run does not stop short of `applications_per_day` while an eligible posting is left; it replaces roles that didn't go in, widens its search sources in a set order, and reports what stopped it | J2, J9 | `schedule.py`, `profile.py`, schema, `workflows/`, `docs/`, `onboarding/` | I | 0.25 | A run whose first picks run out | 🔄 #20 |
| J11 | Fit limits: `evaluate` and `discover` list postings past the pay floor or years cap under `over_limits`, and the target is never filled with them; commission-only jobs by worker type (`commission_only`); platforms whose own terms the user approved (`approved_terms_platforms`) | J2 | `evaluate.py`, `schedule.py`, `profile.py`, `cli.py`, schemas, `docs/`, `onboarding/` | I | 0.5 | A form on an approved platform | 🔄 #20 |

## Phase 4: Hand off

| # | Work | Status |
|---|---|---|
| 1 | A second Bingo member onboards and runs one morning routine | ⬜ |

## Done when

1. A new user goes from `/job-search-setup` to a morning run that submits applications and sends outreach, with no edits to the prompt.
2. No personal data from any user is in the repo (`tests/test_no_personal_data.py` passes).

## Verification

- `.venv/bin/python -m pytest`
- The live checks in `docs/live-checks.md`
