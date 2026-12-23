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
`jsa nudges` lists people in `outreach.csv` contacted on LinkedIn or by email `followup.nudge_interval_days`+ days ago (counted from the last send; default `days_after_apply`, else 7) with no answer, one entry per person, each with its `channel` (`linkedin` or `email`) and its nudge number up to `followup.max_nudges` (default `max_followups`, else 2), counted across every channel, also one the row names differently.
- LinkedIn is the channel whenever the person was reached there. The morning routine sends at most 20 LinkedIn follow-ups a run, and one that is more than 21 days overdue is dropped.
- Email is used only when the address is verified: an `outreach.csv` row for it has `verified` set to `published` (found on the company site, the posting or the person's own public page) or `wrote first` (the person emailed first). A guessed or pattern-built address has a blank `verified` and is never nudged.
- No one is nudged unless the role's tracker row is `applied`. When the outreach row spells the role differently, an `applied` row at the company still counts if no role there has moved on, and the entry says `"matched": "company"`. Nobody at the company gets one once anyone there replied or said no, and none follows a row whose status or date can't be read. A bounced address gets no email nudge.

Statuses in `outreach.csv`: `sent`, `nudge`, `held`, `bounced`, `replied`, `no`. With the `linkedin_outreach` standing approval the morning routine sends each LinkedIn nudge as a message in the existing thread once the invite is accepted (a pending invite gets nothing, never InMail). With `follow_up_email` it sends each email nudge, a reply in the existing thread where there is one. Otherwise it drafts each one once. Each nudge is logged as a new row with status `nudge` and "follow-up 1 of 2" in its notes. After sending a drafted nudge yourself, add that row yourself.

## Thank-you queue
Write thank-you notes ahead, and the morning routine sends them under `rejection_thank_you`:
- `jsa thanks add --person "<Name>" --company "<Company>" --channel email|linkedin --to <address or profile link> --text-file note.txt`
- `jsa thanks list` shows each row as needs approval, ready or sent.
- `jsa thanks approve <id>` is the user's yes. Editing the text, channel or address afterwards undoes it.
- The routine sends ready rows exactly as written and runs `jsa thanks mark-sent <id>`, which refuses a second send.

## Referrals
Before applying, the morning routine looks for 1st-degree LinkedIn connections at the company and records them with `jsa referrals add`. With the `referral_ask` standing approval it sends a short ask; otherwise it drafts it under "Needs you". `jsa referrals list [--company <name>]` shows who was found and asked; `referrals add --status sent` refuses anyone already asked.
