# Live checks

What the code assumes that only a real run can confirm. Delete each line once a real run confirms it.

## Morning routine
- A local scheduled task in the Claude desktop app runs the rendered prompt with Claude in Chrome available.
- Greenhouse, Ashby and LinkedIn Easy Apply forms still behave as the tips in step 7 describe.
- Gmail compose in Chrome: To, Subject and Body read back correctly with JavaScript before Send.
- The LinkedIn jobs tracker still offers Saved, "...", Change stage, Applied.

## Tools
- `tools/email_check.py`: `dig` is installed and returns MX records.
- `tools/make_pdfs.py`: Chrome prints the PDFs headless at `CHROME_PATH` or the default macOS path.

## Group C: application quality
- `tools/make_pdfs.py --template modern` and `--template compact` print as intended in Chrome, and a long resume gets the page WARNING when pypdf is installed for the `python3` the routine runs (otherwise it reports the check as skipped).
- In a real morning run, a product on neither `products_used` list ends up under "Questions for you" and its application is held, not submitted.
