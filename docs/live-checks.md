# Live checks

What the code assumes that only a real run can confirm. Delete each line once a real run confirms it.

## Morning routine
- A local scheduled task in the Claude desktop app runs the rendered prompt with Claude in Chrome available.
- Greenhouse, Ashby and LinkedIn Easy Apply forms still behave as the tips in step 7 describe.
- Gmail compose in Chrome: To, Subject and Body read back correctly with JavaScript before Send.
- The LinkedIn jobs tracker still offers Saved, "...", Change stage, Applied.

## Funnel and strategy
- Morning-run tracker notes start with "Applied", "Interview:", "Replied:" and "Rejected", and the channel and cover_letter columns get filled, so `jsa funnel` counts them.
- A local `weekly-strategy` task writes `reports/<date>-strategy.md` and leaves `profile.yaml` unchanged.

## Tools
- `tools/email_check.py`: `dig` is installed and returns MX records.
- `tools/make_pdfs.py`: Chrome prints the PDFs headless at `CHROME_PATH` or the default macOS path.
