# Live checks

What the code assumes that only a real run can confirm. Delete each line once a real run confirms it.

## Morning routine
- A local scheduled task in the Claude desktop app runs the rendered prompt with Claude in Chrome available.
- Greenhouse, Ashby and LinkedIn Easy Apply forms still behave as the tips in step 7 describe.
- Gmail compose in Chrome: To, Subject and Body read back correctly with JavaScript before Send.
- The LinkedIn jobs tracker still offers Saved, "...", Change stage, Applied.

## Group A: safety and reliability
- A resumed item at `started` or `filled`: the role's confirmation page or email, or Gmail Sent, shows whether the crashed run already submitted or sent it.
- The Gmail bounce search about 10 minutes after sending catches bounces well enough that "no bounce" means delivered, for `mailbox.csv` counts and for saving a format.
- A paused run reads `PAUSED` and sends nothing; a dry run leaves the run log, `mailbox.csv` and `email-formats.csv` unchanged.

## Tools
- `tools/email_check.py`: `dig` is installed and returns MX records.
- `tools/make_pdfs.py`: Chrome prints the PDFs headless at `CHROME_PATH` or the default macOS path.
