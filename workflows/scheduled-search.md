# Workflow: scheduled runs

Scheduled runs are unattended, so they can't ask for approval. They may also run with fewer tools and different permissions than an interactive session, and may not load personal skills. So:

1. **Generate a self-contained prompt.** Run `jsa schedule render <task> [--out file]`. It includes the engine path, the user id, the exact commands, the safety rules and the notification policy.
2. **Create the scheduled task** in the user's Claude environment with that prompt:
   - **Claude desktop app (Cowork / Code tab):** ask Claude to "create a scheduled task" with the prompt and a time, or use the app's Scheduled tasks UI. These run on the user's computer, so they can reach the local engine and data.
   - **Claude Code CLI:** `/schedule` creates cloud routines. Cloud runs **cannot** see local files, so the local tracker and profile aren't available. Use the desktop app's local scheduled tasks, or keep your data in a synced repository and point `--home` at it.
3. **Confirm the run's prerequisites:**
   - Python and the engine path exist on the machine that runs it.
   - Web search is available for `daily-search` and `career-page-watch`. Without it, only ATS sources run.
   - An email connector is authorized for `inbox-check`.
   - Notifications are enabled if the user wants alerts.

## Supported tasks
| Task | Needs | What it does |
|---|---|---|
| `daily-search` | Engine; web search optional | `discover --add` plus up to 5 web searches; writes `reports/<date>-daily-search.md` |
| `career-page-watch` | Engine; web fetch/browser for non-ATS pages | Checks configured boards and career pages for new postings |
| `followup-check` | Engine | Lists follow-ups due, with drafted notes for the user to send |
| `deadline-check` | Engine | Flags tracked postings with deadlines in the next 3 days |
| `inbox-check` | Email connector (read-only) | Updates tracker statuses from recruiter and ATS emails |
| `weekly-report` | Engine | Saves the pipeline report with a recommended focus |
| `weekly-strategy` | Engine | Runs `funnel --save`, compares groups, writes `reports/<date>-strategy.md` with proposed profile changes; never edits the profile |
| `morning-routine` | Engine, Claude in Chrome, the personal mailbox signed in | Picks the day's roles, applies, does LinkedIn and email outreach to the recruiter and hiring manager, records answers; acts only on `permissions.standing_approvals` |

## Daily target and fit limits (morning routine)
The user sets these in the profile; the rendered prompt carries them, so never hand-edit an installed task.
- **Target.** `automation.morning_routine.applications_per_day` is the number of submitted applications to aim for. With `keep_going_until_target: true` the run does not stop short of it while an eligible posting is left. Before it stops it widens the search, in this order: tracker rows still new and every `discover` row, every target, competitor and configured careers page, web searches of public ATS boards by title and query, other names for the same work, then a week of LinkedIn searches. LinkedIn limits stay the same, and the count is never padded.
- **Eligible.** The posting is new, needs no account sign-in, `jsa evaluate` does not exclude it, and its `over_limits` is empty: top posted pay reaches `objectives.compensation.base_min`, and the years asked are within `objectives.seniority.max_years_required` plus `stretch_years`. Missing pay or years never counts against a posting. To take a looser fit, change those two values.
- **Commission-only pay.** `commission_only: w2_only` allows it on a W-2 only; `never` drops it.
- **Platform terms.** `approved_terms_platforms` names the application platforms whose own terms, arbitration included, the user has read and approved. Any other arbitration agreement still stops the form. See [safety.md](../docs/safety.md#standing-approvals-morning-routine-only).

Options and defaults: [scheduled-tasks.md](../docs/scheduled-tasks.md#morning-routine-options).

## Not supported unattended
Without a standing approval for the morning routine, these always need the user present:
- submitting applications
- sending follow-ups (`follow_up_email` covers nudges to outreach emails)
- filling forms
- anything that needs a login

Scheduled tasks prepare these and put them under "Needs you" in the report.
