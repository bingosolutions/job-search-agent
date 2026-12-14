# ATS form-filling playbooks

These are field notes for prefilling applications in a browser. They apply only when `permissions.may_fill_forms` is true and a browser tool is available. The agent presses the final Submit only under the morning routine's `submit_clean_applications` standing approval or the user's yes in a live session.

ATS front-ends change often. Treat these as hints, and confirm by looking at the page.

## General
- **Attach the resume first.** Resume parsers often overwrite or clear fields like location, and sometimes create bogus education or employment entries. After the upload finishes, review what the parser added and fix or delete any junk entries.
- **Upload with a real file tool.** Use the browser tool's file-upload capability. Some built-in browser panes cannot attach files; use a full browser extension for those.
- **Custom dropdowns** (React and similar) often ignore programmatic value changes. Open them with a real click, then pick the option by clicking it, or with keyboard navigation (type to filter, then Enter).
- **Work in small batches.** Browsers discard background tabs to save memory, which wipes form state. Keep about 10 tabs at a time and have the user submit as you go.
- **Final sweep.** Before you say a form is ready, check every field, required or optional, and list anything left blank and why.

## Greenhouse
- **Single-selects** are react-select comboboxes. Click the control, then choose from the listbox it opens. If the option isn't found, the menu stays open, so press Escape before moving on.
- **Multi-selects** (e.g. "which of these apply") stay open after each pick. Close them before answering the next question.
- **EEO fields** sit in a separate section at the bottom.

## Lever
- **Attach the resume before setting "Current location".** The resume parse clears it.
- **The location field** is an autocomplete. Type, wait for suggestions, then click one.

## Ashby
- **The file input is hidden.** Find the input inside the specific "Resume" field container, not the first or last file input on the page. Portfolio and cover-letter inputs look identical.
- **Yes/No questions** are button pairs. Click the button itself.

## Workable
- **Expect a cookie banner.** Decline non-essential cookies.
- **Education and experience** are added with "+ Add" followed by an inline "Save/Update" button. Unsaved entries are lost.
- **Date pickers** may block future dates. Enter an expected graduation date as text if the field allows, or note it for the user.

## JazzHR (applytojob.com)
- Standard HTML fields with predictable ids. Usually easy.

## Breezy
- **The resume parser** creates experience and education entries automatically. Review them and delete the duplicates or nonsense entries. Its Delete links may need a real click.
- **No account is needed.** A hidden honeypot text field (named like `hp_...`) must stay empty.
- **Tool questions** that say "check all that apply" may be single radio buttons. Pick the one that is true.

## LinkedIn Easy Apply
- **Resume upload:** the file input is created only when "Upload resume" is clicked. Capture it by wrapping `HTMLInputElement.prototype.click` before the click, then attach the file to the captured input.
- **Long answers:** typing can drop characters. Set the value with the native value setter, fire an `input` event, and read it back.

## Rippling
- **Radio buttons** may only respond to real clicks on their visible labels.
- **The SMS / text-message consent radio** should be "No" unless the user approved it.

## Paylocity
- **Dropdowns** are custom elements. Use keyboard selection (focus, Home/End/arrow keys, Enter).
- **The State field** can silently reset. Re-check it, along with Address line 1, before handing off. Pressing Escape on an address autocomplete can clear neighboring fields.
- **EEO lists:** select "I do not wish to answer" (or similar) explicitly, per the profile's demographic setting.

## Paycom, ADP Workforce Now, UKG, Dayforce, iCIMS, Workday, Taleo, SuccessFactors
- These usually need an account, an emailed one-time code, or both. Scheduled runs stop at sign-in and add the role to the sign-in batch (`workflows/applications.md`). Only a live session with the user's yes may sign in, and only with Google; the user types every password and code.
- **Once signed in,** the agent may prefill the remaining fields if permitted. ADP uses shadow DOM, so coordinate-based clicks may be needed.

## iCIMS
- **The form sits in a same-origin iframe** that page-search tools can't see. Work through `document.querySelector('iframe').contentDocument`.
- **Google "Connect your account"** opens a popup the browser tools can't reach. The user clicks it; the agent continues afterwards.
- **Resume upload:** move the iframe's file input into the top document, attach the file there, move it back, then fire `change`.
- **Country, state, school, degree and major** are typeahead dropdowns that load options as you type. Click the box, type, then click the option. A school not in the list: pick "Other" and type the name in the "Other School" field.
- **EEO fields can be required** even with no asterisk; the step fails with "Invalid Data Error". Answer from the profile's demographic setting.
- **Veteran and disability self-ID forms** load in a cross-origin frame and end with a signature checkbox. Tick it only with the user's approval.
- **An optional date with only the year filled** fails the step. Fill month and day too, or leave the date empty.

## Workday
- **Sign in with Google** works as a full-page redirect when the browser is signed in to the user's Google account.
- **Dropdowns** are buttons with `aria-haspopup`. Match them by the start of `aria-label`: a loose match such as "State" also hits "Country: United States of America".
- **Month/year dates:** click the month segment and type the digits (`042025`). Setting the value from script doesn't stick.
- **Field of Study** is a typeahead: type, press Enter, then close the list.
- **The degree list may lack "Coursework Towards Degree".** If the only choices would claim a degree the user didn't finish, leave education out when it is optional, and let the resume say it.

## UKG (UltiPro)
- **"Continue with Google"** creates the account with no password.
- **The resume parser** mangles entries: fix or delete each one before continuing.
- **Submit** asks whether to save document changes to the user's profile. Answer No unless the user asked.
- **The start date** is a date picker that defaults to today.

## Regional / employer portals
- Some large employers run their own portals with selectize or similar widgets. Look for the widget's own API on the element (e.g. a `.selectize` handle) rather than setting the raw input value.
