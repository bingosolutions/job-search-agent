# Live checks

What the code assumes that only a real run can confirm. Delete each line once a real run confirms it.

## Morning routine
- A local scheduled task in the Claude desktop app runs the rendered prompt with Claude in Chrome available.
- Greenhouse, Ashby and LinkedIn Easy Apply forms still behave as the tips in step 7 describe.
- Gmail compose in Chrome: To, Subject and Body read back correctly with JavaScript before Send.
- The LinkedIn jobs tracker still offers Saved, "...", Change stage, Applied.

## Interview self-booking (J6)
- The calendar connector lists every calendar in `user.availability.calendars` by name, and returns each event's start and end with a UTC offset, so the busy JSON for `jsa slot-check` is exact.
- Scheduling pages (Phenom, Microsoft Bookings, Ashby, Lever, GoodTime, Calendly, Rippling) show their time zone and book with name, email and phone only, without a sign-in.
- A created event keeps both alerts (30 and 10 minutes) and its full notes on the write calendar.

## Outreach (Group D)
- Gmail: a nudge sent as a reply lands in the original outreach thread.
- LinkedIn people search: the Connections (1st) and Current company filters narrow results to 1st-degree connections who work there.
- LinkedIn message to a 1st-degree connection sends from their profile's Message button (referral asks, LinkedIn thank-you rows).

## Find the hiring team (Group I)
- The web search returns enough `linkedin.com/in` results with a visible job and company to fill `people add`; a search tool may title profiles with the name only, or return job postings.
- A LinkedIn profile visit shows the current position's company, so `people confirm` and `mark-left` are decided from it.

## Funnel and strategy
- Morning-run tracker notes start with "Applied", "Interview:", "Replied:" and "Rejected", and the channel and cover_letter columns get filled, so `jsa funnel` counts them.
- A local `weekly-strategy` task writes `reports/<date>-strategy.md` and leaves `profile.yaml` unchanged.

## Visibility (Group F)
- The scheduled run has a notification tool (such as a push notification) and sends the `jsa summary --short` line.
- The morning report uses the "## " section headings, so the page and summary find "Needs your reply" and "Needs you first".
- `questions.html` opened as a file:// page downloads the answers JSON in Chrome and Safari (checked only when served from localhost).

## Group A: safety and reliability
- A resumed item at `started` or `filled`: the role's confirmation page or email, or Gmail Sent, shows whether the crashed run already submitted or sent it.
- The Gmail bounce search about 10 minutes after sending catches bounces well enough that "no bounce" means delivered, for `mailbox.csv` counts and for saving a format.
- A paused run reads `PAUSED` and sends nothing; a dry run leaves the run log, `mailbox.csv` and `email-formats.csv` unchanged.

## Tools
- `tools/email_check.py`: `dig` is installed and returns MX records.
- `tools/make_pdfs.py`: Chrome prints the PDFs headless at `CHROME_PATH` or the default macOS path.

## Group C: application quality
- `tools/make_pdfs.py --template modern` and `--template compact` print as intended in Chrome, and a long resume gets the page WARNING when pypdf is installed for the `python3` the routine runs (otherwise it reports the check as skipped).
- In a real morning run, a product on neither `products_used` list ends up under "Questions for you" and its application is held, not submitted.
- With `unknown_product: omit`, a form that asks whether the user has used an unknown product holds that one application, and the others are submitted.

## Interviews and offers
- Web search in a morning run returns pay ranges with source URLs for `jsa salary set`.
- The morning run writes a prep brief and a drafted reply with `jsa slots` times for a real yes, and sends nothing.

## Operations
- `jsa live-checks render`: a supervised Claude session with Claude in Chrome follows the prompt, stops before every Submit and Send, and writes the results file.

## Morning routine options
- With `applications_per_day` above 10, a run cut off between batches leaves a report with every finished batch and a run log the next run resumes from.
- With `keep_going_until_target: true`, a run whose first picks run out widens its search in order, and its report says which sources ran and what stopped it.
- With `approved_terms_platforms` set, the run accepts the terms on that platform's own page only, and an employer's arbitration agreement still stops the form.
- With `cold_email: false`, a rejection thank-you goes out as a reply in the thread while `jsa mailbox limit` shows 0 left.
- With `outreach_contacts: recruiter_first`, Connect and Add a note work from the people-search row and the posting's hiring-team card without opening the profile.
- A LinkedIn follow-up from `jsa nudges` goes out as a message in the existing thread to an accepted connection, and a pending invite is left alone without an InMail prompt.
- With `skip_video_applications: true`, a form that asks for a video mid-way is stopped, the role ends up `skipped` in the tracker, and the report lists it under "Not prepared and why".
