# Workflow: pipeline review and follow-ups

## Pipeline review
- **`jsa report`:** status counts, response rate, the best unapplied matches, and follow-ups due. Add `--save` to write it to `reports/`.
- **Add judgement on top:**
  - Is the pipeline thin? (Fewer than 5 open applications usually means: search more.)
  - Is the response rate low? (After about 20 submissions with no responses, revisit targeting or materials.)
  - Are strong matches sitting unapplied?
- **Recommend 3–5 concrete actions for this week.**

## Follow-ups
`jsa followups` lists:
- applications with no update after `followup.days_after_apply` days
- interviews with no news after `followup.days_after_interview` days
- rows whose `next_action_date` is within 2 days or past
- application deadlines within 3 days

For each item:
1. **Count earlier follow-ups** (in the row's notes). Respect `followup.max_followups`. Past the limit, suggest moving on, i.e. status `on-hold` or `closed`.
2. **Draft a short note** (2–4 sentences, in the user's voice): a reference to the role, one new piece of value or a brief restatement of interest, and the ask. Never mention `private_topics`.
3. **Leave the sending to the user.** After they confirm they sent it: `jsa track update <id> --note "follow-up #n sent" --set next_action_date=<+N days>`.

## Status vocabulary
| Status | Meaning |
|---|---|
| `new` | found, not yet acted on |
| `drafted` | materials prepared |
| `ready-to-submit` | form prefilled; the user needs to submit |
| `needs-user` | blocked on the user (account wall, missing info) |
| `applied` | submitted |
| `interviewing` | any active process step (screen, assessment, interviews) |
| `offer` | offer received |
| `accepted` | offer accepted |
| `closed` | rejected, filled or removed |
| `withdrawn` | the user withdrew |
| `on-hold` | paused |
| `skipped` | decided not to apply |

The `status` field holds only the status word. Its date goes in `status_date`, and all details go in `notes`.

## Outreach nudges
`jsa nudges` lists people in `outreach.csv` emailed `followup.days_after_apply`+ days ago (counted from the last send) with no answer, each with its nudge number up to `followup.max_followups`. A thread never gets a nudge once anyone there replied or said no, an email bounced, the tracker row moved past `applied`, or a row's status or date can't be read. Statuses in `outreach.csv`: `sent`, `nudge`, `held`, `bounced`, `replied`, `no`. With the `follow_up_email` standing approval the morning routine sends each nudge as a reply in the same thread; otherwise it drafts each one once. After sending a drafted nudge yourself, add a row for it to `outreach.csv` with status `nudge`.

## Thank-you queue
Write thank-you notes ahead, and the morning routine sends them under `rejection_thank_you`:
- `jsa thanks add --person "<Name>" --company "<Company>" --channel email|linkedin --to <address or profile link> --text-file note.txt`
- `jsa thanks list` shows each row as needs approval, ready or sent.
- `jsa thanks approve <id>` is the user's yes. Editing the text, channel or address afterwards undoes it.
- The routine sends ready rows exactly as written and runs `jsa thanks mark-sent <id>`, which refuses a second send.

## Referrals
Before applying, the morning routine looks for 1st-degree LinkedIn connections at the company and records them with `jsa referrals add`. With the `referral_ask` standing approval it sends a short ask; otherwise it drafts it under "Needs you". `jsa referrals list [--company <name>]` shows who was found and asked; `referrals add --status sent` refuses anyone already asked.
