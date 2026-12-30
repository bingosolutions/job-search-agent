# Scheduled tasks

The agent can run unattended searches and checks when your Claude environment supports scheduled tasks.

## Supported tasks
| Task | What it does | Needs |
|---|---|---|
| `daily-search` | Pulls ATS sources, runs up to 5 web searches, scores, adds matches to the tracker, writes a report | Engine. Web search for open-web results. |
| `career-page-watch` | Checks configured company boards and career pages for new postings | Engine. Web fetch or browser for non-ATS pages. |
| `followup-check` | Lists follow-ups due, with drafted notes for you to send | Engine |
| `deadline-check` | Flags tracked postings with deadlines in the next 3 days | Engine |
| `inbox-check` | Reads job email **read-only** and updates tracker statuses (interview, rejection, confirmation) | An email connector (e.g. Gmail) authorized in your Claude app |
| `weekly-report` | Saves a pipeline report with a recommended focus | Engine |
| `weekly-strategy` | Compares reply rates across the funnel and proposes profile changes for you to approve; see [funnel.md](funnel.md) | Engine |

Task names describe the job, not the cadence. Any task can be scheduled at any interval; for example, `daily-search` can run weekly.

## Setting one up
1. Generate the prompt:
   ```bash
   python jsa.py --user <id> schedule render daily-search --out daily-search.txt
   ```
   The prompt is self-contained: the engine path, your user id, the exact commands, the safety rules and the notification policy. It doesn't depend on your personal skill being loaded, because scheduled runs may not load it.
2. Create the scheduled task in your Claude app:
   - **Claude desktop app:** open Scheduled tasks, or ask Claude to "create a scheduled task that runs every weekday at 8am with this prompt". Local scheduled tasks run on your computer, so they can reach the engine and your data folder.
   - **Claude Code CLI `/schedule`:** this creates **cloud** routines. They run on remote infrastructure that can't see your local files, so the tracker and profile aren't available. Use local scheduled tasks instead. If you must use cloud routines, keep `JSA_HOME` in a private git repository the routine clones, and expect to commit tracker changes back. This setup isn't tested.
3. Record the schedule in your profile (`automation.schedules`) so the agent knows what's running.

## Morning routine safety
- `jsa schedule render morning-routine --dry-run` renders a practice run that submits and sends nothing and writes a report titled "DRY RUN". Use it for the first week.
- `jsa pause` and `jsa resume` turn sending off and on without editing (and un-approving) the profile. A paused run still searches, fills and drafts.
- Each run first resumes the items the last run left unfinished (`jsa runlog unfinished`), uses `jsa mailbox limit` as the day's email cap, and checks the email-format cache. Details: [safety.md](safety.md).

## Morning routine options
`automation.morning_routine` in the profile sets how the morning routine runs. Leave an option out to keep its default.

| Option | Default | What it does |
|---|---|---|
| `applications_per_day` | 10 | Submitted applications to aim for, up to 100. The LinkedIn limits below stay as they are at any target, so a high target leans on forms that need no account. Above 10 the run works in batches of 10 (search, draft, submit, log, then the next batch), appends each batch to the report so a cut-off run still leaves a true report, prefers forms that need no account, lists account-only sites under "Sign in to apply" (top target companies are still prepared), keeps a base resume per role family, and says at the top of the report what stopped it short of the target. |
| `keep_going_until_target` | `false` | `true`: the run does not stop short of `applications_per_day` while an eligible posting is left. It replaces roles that end needs-user, failed or skipped, and widens its search sources in a set order, each once a run, before it stops ([order](../workflows/scheduled-search.md#daily-target-and-fit-limits-morning-routine)). The report says what stopped it and which sources it widened to. A run that can't submit counts forms filled up to Submit. |
| `commission_only` | `filters` | Jobs that pay commission only. `filters`: `evaluation.hard_filters` decide. `w2_only`: allowed on a W-2, excluded on a 1099; when the posting says neither, `jsa evaluate` lists it under `unknowns` and the run applies only once the full posting or form says W-2. `never`: excluded. A hard filter on commission-only phrases would cancel `w2_only`, so `profile validate` rejects the pair. |
| `approved_terms_platforms` | `[]` | Application platforms, by name, whose own terms the user has read and approved, arbitration clause included. The run may accept them on that platform only, and only with `submit_clean_applications`. Any other arbitration agreement stops the form. |
| `emails_per_day`, `bounce_stop_percent` | 35, 10 | Outreach email limits; see [safety.md](safety.md). |
| `linkedin_profile_visits` | 10 | Profile visits a run. |
| `linkedin_invites_per_run` | 20 | Connection requests a run. Roles past the cap get their person and note drafted and logged as held; `jsa to-send` lists them, oldest first, for the next run, and drops each after 14 days, a sent note or an answer from the company. |
| `outreach_contacts` | `manager_and_recruiter` | `recruiter_first`: one person per role, the one most likely to reply: the job poster or hiring-team contact, then a recruiter, then at a small company the direct manager; never a senior executive at a larger company. The run connects from the posting or search result without opening the profile where it can. |
| `cold_email` | `true` | `false`: LinkedIn-only outreach. No outreach email, address or format research, or email queue, even with `email_outreach` approved. Follow-ups go by LinkedIn, or by email only to an address `jsa nudges` lists as verified. Other email is only a reply inside an existing thread (a rejection thank-you, a thank-you queue row); the daily email limit does not hold those back, but the pause switch and any mail-provider warning do. |
| `skip_video_applications` | `false` | `true`: search and drafting drop any role whose application needs a video of the user. `jsa evaluate` excludes postings with `"video_required": true` or a description that asks for one; a form that asks for one is stopped, set to `skipped` and listed under "Not prepared and why", never under "Needs you", and never counts toward the target. |
| `interview_booking` | `ask` | `auto`: when a company's email has a self-scheduling link, the run books the earliest offered time that clears the user's calendars (`jsa slot-check`), adds the event to the one `write: true` calendar, and logs it; anything it can't book goes to the user. Needs a calendar connector; a dry run never books. Settings and steps: [interview-prep.md](../workflows/interview-prep.md#self-booking-morning-routine-interview_booking-auto). |
| `unknown_product` | `hold` | A product on neither `products_used` list. `hold`: ask, and hold the application. `omit`: the resume, letter and outreach say nothing about it and the application is submitted; it is held only when the form asks. Either way the product is never claimed or denied. |

Two fit limits come from `objectives`: the pay floor (`compensation.base_min`) and the most years asked (`seniority.max_years_required` plus `stretch_years`). `jsa evaluate` and `jsa discover` list a posting past either one under `over_limits`, and the run never fills its target with it.

Every run also follows up (step 10b) with the people `jsa nudges` lists: LinkedIn first, email only to a verified address, at most `followup.max_nudges` times, `followup.nudge_interval_days` apart. See [follow-ups.md](../workflows/follow-ups.md#outreach-nudges).

Every run also keeps going past a question: a role that needs an answer is set aside as needs-user and recorded with `jsa questions add`, everything else is finished, and the report lists every question and every tab left open for the user at the top.

## Keeping an installed task aligned
A user's installed morning task must be exactly what `jsa schedule render morning-routine` prints from their profile. A rule added by hand to an installed task file is drift: the next render drops it, and other users never get it. Port each one to the engine as a generic profile option (with a default that keeps today's behaviour), then set the option in that user's profile, re-approve it and re-render the task.

## Limits
- **Different permissions.** Scheduled runs may have fewer tools or different permission settings than interactive sessions. If a tool is missing, the run says so in its report instead of pretending.
- **Prepare-only, except the morning routine.** A scheduled run can't ask for approval, so it never submits, sends, fills forms or contacts anyone. Those items go under "Needs you" in the report. `morning-routine` acts only on the profile's `permissions.standing_approvals`; see [safety.md](safety.md).
- **The computer must be on** for local tasks. The Claude app must be running and the computer awake.
- **Rate limits.** Keep the open-web part small (5 searches per run is the default).
- **Draft profiles block scheduled runs.** If you edited your profile and didn't re-approve it, `schedule render` and `discover` refuse to run.

## What's tested
- Prompt generation for every task is unit-tested: each prompt is self-contained, carries the safety rules, and is refused for a draft profile.
- The commands the prompts call (`discover`, `followups`, `report`, `track update`) are tested end to end against mock data.
- Creating a live scheduled task in a Claude app isn't covered by automated tests, because that needs the app's own scheduler. See [testing.md](testing.md).
