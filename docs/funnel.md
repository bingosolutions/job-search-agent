# Funnel and strategy

`jsa funnel` shows what happened to every application, split by the choices that went into it, so you can see what gets replies.

```bash
python jsa.py --user <id> funnel           # markdown
python jsa.py --user <id> funnel --save    # also writes reports/<date>-funnel.md
python jsa.py --user <id> funnel --json
```

## What it counts
It reads `tracker.csv` and `outreach.csv`.
- **Applied:** status `applied`, `interviewing`, `offer` or `accepted`, or a note that starts "Applied", "Confirmed by email" or "Rejected".
- **Replied:** an interview, an offer, a note that starts "Replied", or an `outreach.csv` row for the role with status `replied`. Automated rejections are not replies.
- **Interview:** status `interviewing` or later, or a note that starts "Interview".
- **Offer:** status `offer` or `accepted`, or a note that starts "Offer".

Notes keep their history when the status later moves to `closed`, so an interview that ended in a no still counts as an interview.

## Splits
| Split | Where it comes from |
|---|---|
| Role type | `strategy.role_types` keywords first, then the closest of `objectives.target_titles` (half its words or more), else "other" |
| Company group | `objectives.company_groups`, else "other" |
| Channel | The tracker's `channel` column, else "easy_apply" when a note mentions Easy Apply, else "unknown" |
| Cover letter | The tracker's `cover_letter` column (yes or no) |
| Outreach contact | `outreach.csv` rows for the same company and role, not held, bounced or queued: recruiter (title mentions recruiting, talent, people or HR), manager (anyone else), both or none |
| Variant | The tracker's `cover_variant` and `outreach_variant` columns |

## What the morning routine records
The routine records these as it goes, so the funnel has something to split by:
1. Preparing each application: `jsa track update <id> --set channel=<company_site|easy_apply|job_board|referral|email|other> --set cover_letter=<yes|no>`, plus `--set cover_variant=<id>` when variants are set.
2. Submitting: `--status applied --note 'Applied <date> ...'`.
3. Outreach: `--set outreach_variant=<id>` when variants are set, and one `outreach.csv` row per person.
4. Answers: a yes is `--status interviewing --note 'Interview: ...'`, a person writing back is `--note 'Replied: ...'`, a no is `--status closed --note 'Rejected'`. A person who wrote back gets status `replied` in `outreach.csv`.

The four tracker columns are always available; you don't add them to `extra_tracker_fields`.

## Variants
Test cover-letter openings and outreach styles against each other:
```yaml
application:
  variants:
    - {id: warm, kind: cover_opening, text: "I've followed your team since ..."}
    - {id: numbers, kind: cover_opening, text: "Lead with the strongest verified number."}
    - {id: short, kind: outreach_style, text: "Three sentences, one headline number, one ask."}
```
`jsa variant pick --kind cover_opening` returns the least-used variant of that kind, so each gets a fair share. The morning routine picks one per role and records it.

## Change course
When a role type, a company group, or the whole search reaches `strategy.no_reply_after` applications (default 25) with no replies, the funnel puts a "Change course" warning at the top, and the morning report repeats it under "Change course".

## Fit-first ranking
Once a company group or role type has `strategy.fit_first_min_applications` applications (default 10), `jsa evaluate`, `discover` and `track add` move its score by up to `strategy.fit_first_max_points` (default 0.5) each for its reply rate against the overall rate; a gap of 25 points or more gives the full amount. Each change shows in `adjustments_and_caps` with the numbers behind it. Without enough data nothing changes; set `fit_first_max_points: 0` to turn it off.

## Weekly strategy review
The `weekly-strategy` scheduled task runs the funnel, compares the groups, and writes `reports/<date>-strategy.md` with proposed profile changes (search terms, company groups, thresholds, variants) and the numbers behind each. It never edits the profile: you apply what you approve, then `profile touch` and `profile approve`.
