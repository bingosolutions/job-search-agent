# Workflow: preparing applications

The agent **prepares** applications and the user **submits** them. This boundary is fixed. See `safety.md`.

## Prepare an application package
1. **Confirm the posting is live.** Open the URL. If it's gone, mark the row `closed` with the note "posting removed".
2. **Materials:** a tailored resume and a cover letter if needed, per `resume-tailoring.md`, plus a draft-check.
3. **Answers:** pull from `application.standard_answers` and `application.form_answers` (past employers' addresses, name pronunciation, start date). Draft any custom questions and mark them for review. For a links field, use `jsa links-for --job-file <job.json>`. For "have you used <product>?", run `jsa products check "<product>"` and ask the user on `ask`.
4. **Write `<data>/materials/<company>-<role>/application.md`** with:
   - the apply link
   - which files to attach
   - every form answer, in order
   - anything the user must supply themselves (account creation, passwords, assessments, references, salary questions not covered by standard answers)
5. **Update the tracker:** `jsa track update <id> --status drafted --note "package ready"`.

## Prefilling the form in the browser
Do this only if `permissions.may_fill_forms` is true and a browser tool with file upload is available.
- **Work in the user's browser.** Fill every field you have an approved answer for. Attach files.
- **Default answers:**
  - **Privacy and data-processing acknowledgments:** tick them only if the profile has a standard answer approving this. Otherwise leave them for the user.
  - **Demographic / EEO / veteran / disability:** follow `application.demographic_questions` (default: decline to answer).
  - **Marketing and SMS opt-ins:** No.
- **Don't do these:**
  - Never press Submit, Apply or Send, or anything that finalizes.
  - Never create an account or enter a password, except the live-session Google sign-in below.
  - Never solve a CAPTCHA.
  - Never enter government IDs, date of birth or bank details.
- **Account-walled portals** (Workday, iCIMS, UKG, Taleo, SuccessFactors and similar, when they require sign-in): prepare the PDFs and every answer, then stop at the sign-in step. Set status `needs-user` with the note "sign-in: google" if the page offers Sign in with Google, else "sign-in: password". The report lists these roles together as one sign-in batch.
- **Clearing the sign-in batch (live session only):** with the user's yes in the conversation, use the portal's Google button. If the page has no Google option, the user types the password and creates the account; then the agent continues. Some Google buttons open a popup the browser tools can't reach (iCIMS "Connect your account"); ask the user to click it. Ask every unclear form box in one pop-up question and act on the answer. When the user says the answer stands for every application (for example a consent or signature box), save it to the answers file as a standard answer. This covers form answers only, never the approval-gated actions in `docs/safety.md`.
- **Before calling a form ready,** sweep it for empty fields, required or optional. List anything you couldn't answer.
- **Hand it over:** set the status to `ready-to-submit` and tell the user which tab is ready and what to check.
- **Common ATS quirks** are in `ats-playbooks.md`.
- **Many tabs:** browsers may discard background tabs and lose form state. Work in batches of about 10, and have the user submit as you go.

## After the user submits
They tell you, or a confirmation email arrives (inbox check). Then run `jsa track update <id> --status applied --set next_action="follow up" --set next_action_date=<today + followup.days_after_apply>`.

## Outreach (recruiters and hiring managers)
- **Find them:** `jsa people queries --company X --team Y` gives the web searches; pass the results to `jsa people add --company X`, which keeps only recruiters and managers at that exact company and caches them in `people.csv`. Confirm one on their profile with `jsa people confirm <link>` before guessing an email: a search result has no date, so it never counts as a fresh source.
- **Still there?** Before a nudge, `jsa people check --company X --person "Name"` with a search for their name marks them left if they moved, and `jsa nudges` skips them.
- **Draft only.** The user sends it.
- **Keep it short:** who they are, what they want, one specific reason (one headline fact), the ask.
- **Off-limits:** never draft to anyone in `application.people_to_avoid`, and never mention `private_topics`.
- **Track it:** log who was drafted to, and when, in the tracker's `contact` and `notes` fields.
