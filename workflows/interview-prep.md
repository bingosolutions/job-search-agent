# Workflow: company research and interview prep

Set depth with `application.interview_prep.depth`: brief is about 1 page, standard about 2, deep about 4. Start the brief with `jsa prep scaffold <tracker id>`: it writes `<data>/reports/prep/<company>-<role>.md` with the role, the posting, the matching verified facts, the pay band and any cached pay range filled in, and a "To research" line for everything left. Fill each one, then delete the marker. It never overwrites a brief you have filled in (`--force` does).

## Research (cite sources)
- **The company in one sentence,** in plain words the user can say out loud.
- **The story that matters now:** recent funding, launches, contracts, leadership changes, layoffs, pivots, lawsuits. Use the last 12 months; prefer primary sources.
- **Business model:** customers, competitors, size, ownership.
- **The role:** the posting's duties and requirements, and who it likely reports to.
- **The people:** interviewers, if known (title and background only; nothing personal).
- **Watch-outs:** controversies, short-seller reports, high turnover signals. Note them neutrally so the user isn't surprised.
- **Logistics:** where the job is based (onsite/hybrid/remote; check the posting carefully), travel, and pay range if posted.

## Prep content
1. **Why you fit, lead with these.** 3–4 points, each tied to a verified fact or position.
2. **Likely questions,** each with an answer outline drawn from verified facts in STAR form (Situation, Task, Action, Result):
   - role-specific questions
   - behavioral questions
   - "tell me about yourself"
   - "why are you leaving"
3. **Gaps and how to address them honestly.** From the evaluation's ❌/⚠️ items.
4. **Smart questions to ask them.** 4–6, specific to the company's current story.
5. **Compensation.**
   - The profile's floor and target, adjusted for the job's location if there's an override.
   - The market range for the role and place, with sources (see "Pay questions" below).
   - A suggested range to give if asked.
   - Whether to defer ("I'd like to learn more about the role first").
6. **Extras the profile asks for,** such as a cost-of-living comparison or commute time.
7. **Reminders:** never mention `private_topics`, and keep it short and concrete.

## Interview times
Offer times only from `user.availability.windows`: `jsa slots [--days 5] [--count 3] [--length 30]` prints the next free ones (business days, at least `--notice-hours` from now, spread across days). Draft the reply with those times; the user sends it. Never read or write a calendar. With no windows set, draft a reply asking for their times.

### Self-booking (morning routine, `interview_booking: auto`)
With `automation.morning_routine.interview_booking: auto`, the morning routine books an interview itself when the company's own email in a tracked role's thread has a self-scheduling link (Phenom, Microsoft Bookings, Ashby, Lever, GoodTime, Calendly, Rippling and the like). Live sessions and dry runs still draft and ask.
1. Skip a round already booked (tracker note, calendar event, the scheduler's confirmation email, the run log, or the page itself): the same email turns up on later runs. A paused run books nothing.
2. Open the link, read the offered times and the page's time zone, and read every calendar in `user.availability.calendars` for those days. Save the busy events as JSON: `{"start", "end", "kind"}` with ISO times and offsets, kind `work` for each event on a `kind: work` calendar, `interview` for other job interviews, else `other`; `{"date", "kind"}` for an all-day event that means the user is away, with `"last_date"` when it covers more than one day; `[]` when every calendar is free.
3. `jsa slot-check --busy <file> --length <minutes> --offered <ISO time> ...` prints the earliest offered time inside `windows`, not on a `blocked_dates` day, with no overlap and `buffer_minutes.interviews` / `buffer_minutes.work` clear (default 30 each). Book exactly that time with only the user's name, email and phone, logged in the run log under its own item `"<tracker id> book <round>"` (the role's own item is already submitted): `started`, `filled` before the final click, `submitted` after the confirmation.
4. After the confirmation, add an event to the one `write: true` calendar: "<Round>: <Role>, <Company>", alerts 30 and 10 minutes before, and notes with the role, round, interviewer name, title and contact, join link with meeting ID and passcode, reschedule link, anything to have ready, and the prep brief's path. Log it with `jsa track update <id> --status interviewing --note 'Interview booked: ...'`.
5. A deadline that is not a call (a recorded video screen, an assessment): `jsa slot-check --busy <file> --length 30 --before <deadline>` gives a 30-minute block to put on the calendar, plus an all-day event on the deadline's day, unless that all-day event is already there.
6. An expired link, a listed calendar that can't be read, a `slot-check` error, no passing time, unreadable times, or a page that wants a sign-in, an account, a captcha or more than name, email and phone: book nothing and list it for the user. Never guess.

Work calendars are read only; nothing is written to any calendar but the `write: true` one.

## Pay questions
Before answering any pay question, run `jsa salary get --title "<role>" --location "<place>"`. If nothing is cached or it is stale (over 90 days), web search for the range, use two or more sources, and save it with `jsa salary set --title ... --location ... --low <n> --high <n> --source <url> --source <url>`. The answer to give is the `answer` it prints: an approved standard answer about pay, else the profile's target, never below the floor. The range goes in the report and the prep brief, not in the form.

## Offers
Record each offer with `jsa offers add --company ... --role ... --base <n> [--bonus <n or 10%>] [--equity ...] [--benefits ...] [--location ...] [--arrangement remote|hybrid|onsite] [--commute <minutes>] [--start YYYY-MM-DD] [--deadline YYYY-MM-DD] [--notes ...]`; adding the same company and role again updates it. `jsa offers compare` shows them side by side, soonest deadline first, against the pay floor and target, location priorities, commute limits, arrangements and dealbreakers. Base and bonus are in the profile's pay period. The agent never accepts, declines or negotiates an offer: that is the user's decision and message.

## After the interview
- Ask how it went, then run `jsa track update <id> --status interviewing --note "<stage>: <how it went>; next: <step>"`.
- **Thank-you note:** draft one if the user wants it. They send it.
- **Next action:** set `next_action_date` to `followup.days_after_interview` from today.
