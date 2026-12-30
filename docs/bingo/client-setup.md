# Setting up the job-search agent for a client

How Bingo Solutions installs and hands over the agent for one person. Everything runs on the client's own computer; their profile, tracker, drafts and outreach logs stay there.

## 1. Install
- On the client's Mac, with them present: follow [installation.md](../installation.md) steps 1 to 3.
- Install the Claude desktop app and Claude in Chrome. The client signs in to Claude, LinkedIn and the personal mailbox outreach will come from. Bingo never types their passwords.
- If they already ran a search by hand in a folder of notes and spreadsheets, preview it: `python jsa.py import --from-dir <old folder> --out <preview folder>`. It only reads the old folder and writes the preview folder. Go through `import-report.md` and `profile-additions.yaml` together, and copy over only what the client confirms.

## 2. Onboarding interview
- The client runs `/job-search-setup` and answers in their own words; Bingo sits in. Attach the resume.
- Make sure the interview covers:
  - top target companies
  - every current employer, including side jobs
  - pay floor and places
  - private topics
  - writing voice
- Every accomplishment that will go in a letter is a fact with `verified: true`. If the client can't back a number, it stays out.
- The client reads the profile summary and approves it. Nobody approves for them.

## 3. Standing approvals conversation
The morning routine acts only on what the client pre-approves. Go through each one, say what it does in plain words, and record only the ones they say yes to:
- `submit_clean_applications`: submit a form when every required field is answered from their profile.
- `email_outreach`: email the recruiter and hiring manager for each submitted role, from their own mailbox.
- `linkedin_outreach`: connection requests and messages, follow-up messages to people who accepted included, about 10 profile visits a run.
- `rejection_thank_you`: a fixed, polite reply to each clear no.

Also agree on the daily limits in `automation.morning_routine` (applications, emails, LinkedIn visits, bounce stop). Start lower than the defaults. Explain what it never does, whatever they approve: captchas, accounts, passwords, arbitration (unless they approve a platform's own terms by name, after reading them), fees, current employers, invented facts ([safety.md](../safety.md)).

## 4. First week: dry run
- Render the routine (`python jsa.py --user <id> schedule render morning-routine --out morning-routine.txt`) and set it up as a local scheduled task, with no standing approvals yet. Every step drafts and lists its work under "Needs you".
- Each morning, read `reports/<date>-morning.md` with the client: are the roles right, are the letters honest and in their voice, are the right people picked for outreach?
- Fix the profile where it is wrong; the client re-approves after each change.
- Run `python jsa.py live-checks render` once in a supervised session to confirm the forms, Gmail and LinkedIn still behave as the routine expects.
- Turn on standing approvals one at a time, only after the client has seen a few days of drafts for that step.

## 5. Handing over
- The client knows how to:
  - read the morning report
  - answer "Questions for you"
  - pause by removing a standing approval
  - change a limit
  - re-approve the profile
- They know where their data lives (`~/.job-search-agent/users/<id>/`) and that it is theirs to delete.
- Agree how they reach Bingo when something looks wrong, and how updates to the agent are installed.
- Bingo keeps no copy of the client's profile, tracker or outreach.

When Bingo runs the agent for several people on one machine, `python jsa.py users` shows each profile's status and schedules, and `python jsa.py schedule render morning-routine --all --out-dir <folder>` renders one routine per approved profile.
