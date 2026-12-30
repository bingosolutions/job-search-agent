# Job Search Agent

A self-configuring job-search agent for Claude. It interviews you like a career strategist, saves what it learns as a structured profile, and installs a personal `/job-search` skill. From then on, it can do all of the following without you repeating your background:
- find and score openings
- evaluate any posting
- tailor resumes and cover letters from your real experience
- prep interviews
- track applications and follow-ups

It works for any career: software engineers, new graduates, nurses moving into administration, construction managers, electricians, executives, and so on. Nothing in the engine assumes an industry, title, place or salary. All of that lives in your profile.

**In live sessions it prepares; you act.** It never submits, sends, contacts anyone, shares your data or accepts anything without your yes. It never invents experience. The optional **morning routine** runs unattended and acts on what you pre-approve during setup: it submits clean applications, emails and messages the recruiter and hiring manager for each one, and thanks every company that says no. See [docs/safety.md](docs/safety.md).

This is Bingo Solutions' copy of the MIT-licensed [job-search-agent](https://github.com/Rlizeify/job-search-agent), with the morning routine, current-employer and top-target-company handling, and the tools in `tools/` added.

## Morning routine
After setup, render your routine and paste it into a new local scheduled task in the Claude desktop app (daily, early morning):
```bash
python jsa.py --user <id> schedule render morning-routine --out morning-routine.txt
```
It needs Claude in Chrome, with you signed in to LinkedIn and to the personal mailbox it sends from. Every morning it writes `reports/<date>-morning.md`: who answered, questions for you, what was submitted, what needs you, and the outreach sent, held and bounced. Limits live in `automation.morning_routine` in your profile. It also follows up on unanswered outreach, asks 1st-degree connections for referrals, looks up each role's recruiter and hiring manager with `jsa people` (web search and the posting, no paid finder), and sends the thank-you notes you wrote and approved with `jsa thanks` ([workflows/follow-ups.md](workflows/follow-ups.md)).

### Follow-ups
Every run follows up with people who got outreach for a role you applied to and have not answered. `jsa nudges` lists them from `outreach.csv`, one entry per person, each marked `"channel": "linkedin"` or `"channel": "email"` with its count (`"nudge": "1 of 2"`):
- **LinkedIn first.** Anyone reached on LinkedIn (status `sent`) gets a short message in the existing thread once they have accepted. A pending invite gets nothing, never InMail. At most 20 go out a run, and one more than 21 days overdue is dropped.
- **Email only to verified addresses.** An email follow-up goes only to an address whose `outreach.csv` row has `verified` set to `published` (found on the company site, the posting or the person's own page) or `wrote first` (the person emailed first). A guessed or pattern-built address is never followed up, and neither is a row from before the column existed.
- **When.** The role's tracker row must still be `applied`, nobody at the company may have replied or said no, and the last contact must be `followup.nudge_interval_days` (default 7) or more days ago. After `followup.max_nudges` (default 2) follow-ups, counted across both channels, the person is never contacted again.

```yaml
application:
  followup: {nudge_interval_days: 7, max_nudges: 2}   # each falls back to days_after_apply / max_followups
```
LinkedIn follow-ups go out under the `linkedin_outreach` standing approval and email ones under `follow_up_email`; without them the run drafts each one once. With `cold_email: false` the email ones still go to verified addresses.

### Daily target and fit limits
```yaml
automation:
  morning_routine:
    applications_per_day: 25
    keep_going_until_target: true    # widen the search before stopping short; default false
    commission_only: w2_only         # filters (default) | w2_only | never
    approved_terms_platforms: []     # platforms whose own terms you have read and approved
```
The pay floor is `objectives.compensation.base_min`; the most years a posting may ask is `objectives.seniority.max_years_required` plus `stretch_years`. The run never fills its target with a posting past either one. Details: [docs/scheduled-tasks.md](docs/scheduled-tasks.md#morning-routine-options).

### Video applications
Set `automation.morning_routine.skip_video_applications: true` (default `false`) to drop every role whose application needs a video of you: a recorded introduction, a one-way video interview, a link to a short video. `jsa evaluate` excludes a posting whose JSON has `"video_required": true` or whose description asks for one, and a form that turns out to ask for a video is stopped, set to tracker status `skipped`, and listed under "Not prepared and why" in the report. It never shows up as something you need to do and never counts toward the day's target.

`jsa funnel` shows which role types, company groups, channels and outreach get replies, and warns when one gets none; the `weekly-strategy` task turns it into proposed profile changes. See [docs/funnel.md](docs/funnel.md).

Each run also refreshes a private local page, `pipeline.html` in your data folder (`jsa page`), with every role by status, its outreach and replies, and what needs you. It ends with one short phone notification from `jsa summary --short`, following `automation.notify`. Form questions it could not answer collect in one form: `jsa questions page` writes `questions.html`; fill it in, download the answers, and run `jsa questions import <file>` to add them to `answers.md` for the next run.

## Operations
- `jsa users`: every user in the data folder, with profile status and scheduled tasks.
- `jsa schedule render morning-routine --all --out-dir <folder>`: one routine per approved user.
- `jsa live-checks render --out <file>`: a prompt for a supervised, read-only session that walks through [docs/live-checks.md](docs/live-checks.md) and records pass or fail per check.
- `jsa import --from-dir <old folder> --out <preview folder>`: reads an older setup and writes the new-format files and an import report into the preview folder only.
- Setting it up for a client: [docs/bingo/client-setup.md](docs/bingo/client-setup.md). The one-page offer: [docs/bingo/offer.md](docs/bingo/offer.md).

## How it works
```
/job-search-setup  ──interview──▶  profile.yaml  ──jsa skill install──▶  /job-search
 (onboarding skill)               (your config)                         (your personal skill)
                                                                              │
                                     jsa engine (discover · evaluate · track · report · schedule)
```
- **Layer 1, core engine:** a small Python CLI (`jsa`) plus workflow playbooks. It handles discovery from public ATS boards (Greenhouse, Lever, Ashby, SmartRecruiters), explainable scoring, deduplicated tracking, follow-ups, reports, a check for invented claims in drafts, a posting keyword match backed only by verified facts (`jsa keywords`), products-used and per-role link lookups (`jsa products check`, `jsa links-for`), interview prep briefs, interview times from your availability windows, offer comparison, a pay-range cache, and scheduled-task prompts.
- **Layer 2, user configuration:** one schema-validated YAML profile per user. It's created by the onboarding interview, editable by hand, and versioned with a changelog and a re-approval step.
- **Layer 3, execution:** a personal skill generated from a generic template. It contains *paths only* and reads your live profile on every run, so on-demand use and scheduled runs share the same engine and data.

Full design: [docs/architecture.md](docs/architecture.md).

## Quick start
```bash
git clone https://github.com/bingosolutions/job-search-agent.git
cd job-search-agent
python -m pip install -e .          # or: pip install -r requirements.txt
python jsa.py skill install-onboarding
```
Then, in Claude Code (CLI, desktop app or IDE), type **`/job-search-setup`**. The interview takes 15–25 minutes; attach your resume to make it faster. At the end you approve your profile and it installs **`/job-search`**.

Afterwards:
```
/job-search find new jobs posted in the last 3 days
/job-search evaluate this posting: https://...
/job-search tailor my resume for the Acme role
/job-search prep me for my interview with Acme on Thursday
/job-search review my pipeline
/job-search I got an interview with Acme, update the tracker
/job-search update my profile: I'm open to Denver now
```
You can also just talk about your job search; the skill triggers on its own.

Details: [docs/installation.md](docs/installation.md) · [docs/configuration.md](docs/configuration.md) · [docs/scheduled-tasks.md](docs/scheduled-tasks.md) · [docs/integrations.md](docs/integrations.md) · [docs/testing.md](docs/testing.md)

## Repository layout
```
jsa.py                    run the engine without installing (skills call this)
src/jobsearch_agent/      core engine: profile, jobs, evaluate, discover, tracker, report,
                          draftcheck, quality, links, extract, skillgen, schedule, pages, cli,
                          funnel, interviews, livechecks, importer
schemas/                  user-profile, job and tracker-row JSON Schemas
onboarding/               the onboarding skill: SKILL.md, interview framework, profile mapping
skills/job-search/        generic personal-skill template (SKILL.md.tmpl)
workflows/                playbooks: discovery, evaluation, resume tailoring, applications,
                          interview prep, follow-ups, scheduled runs, profile updates
core/                     capability map and ATS form-filling playbooks
tools/                    guessed-email checker (email_check.py) and resume/letter PDFs (make_pdfs.py)
configuration/            annotated example profile and integrations config
examples/                 six hypothetical users across very different careers
tests/                    onboarding, profile validation, industry-agnostic, engine, privacy
docs/                     architecture, installation, configuration, scheduling, integrations,
                          safety, testing; bingo/ for client setup and the offer
```

## Requirements
- **Python 3.10+**, with PyYAML and jsonschema.
- **Claude Code**, or the Claude desktop app with skills.
- **Optional:**
  - `pypdf`, to extract PDF resumes (Claude can also read PDFs directly)
  - web search and browser tools, for open-web discovery and form prefill
  - an email connector, for inbox status checks
  - a scheduled-tasks-capable Claude app, for unattended runs

## Versioning
[Semantic versioning](https://semver.org).
- **Profile format:** `schema_version` in each profile marks it. A schema change that breaks old profiles bumps the major version and ships a migration note in [CHANGELOG.md](CHANGELOG.md).
- **Generated skills:** each records the engine version that built it. Regenerate with `jsa skill install --force` after upgrading.

## License
MIT. See [LICENSE](LICENSE).

## Build and test
```bash
python -m pip install -e '.[dev]'
python -m pytest
```
Plan and architecture: [docs/plan.md](docs/plan.md), [docs/adr/0001-engine-plus-morning-routine.md](docs/adr/0001-engine-plus-morning-routine.md). What only a real run can confirm: [docs/live-checks.md](docs/live-checks.md).
