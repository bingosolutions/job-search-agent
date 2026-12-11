# Workflow: resume and cover-letter tailoring

**The one rule:** every claim must trace back to the profile. Verified facts (`background.facts` with `verified: true`) and the listed positions, education and credentials are the only raw material. Tailoring changes **selection, order, emphasis and wording**. It never changes the facts.

## Resume tailoring
1. **Read the inputs:** `application.resume` (master file, format, tailoring level, page limit, style notes) and the target posting.
2. **Extract the posting's top requirements and keywords** with `jsa keywords --job-file <job.json>`. It lists the terms the profile backs (with the fact, position, credential or skill behind each) and the gaps. Work in backed terms where they are true; never add a gap term. A gap only means no exact match, so check the verified facts before calling it a real gap.
3. **Map each requirement** to the profile facts and positions that support it. Note any requirement with no support. That's a gap; tell the user, and never fill it.
4. **Apply the tailoring level:**
   - **none:** recommend which existing resume version to send. No edits.
   - **light:** reorder bullets and skills, adjust the summary line, mirror the posting's terminology where it's truthfully equivalent.
   - **moderate:** rewrite the summary and up to ~8 bullets using verified facts, and swap in more relevant facts.
   - **full:** a new version built for this job, still only from verified facts.
5. **Lead with the headline facts** (`background.facts` with `headline: true` and `verified: true`): the strongest numbers a recruiter would notice. Never round them up.
6. **Products and tools.** Before saying the user has or hasn't used a product, run `jsa products check "<product>"`: `yes` may be said as recorded, `no` is left out or answered No, `ask` is never claimed or denied until the user answers.
7. **Wording rules.** No inflated verbs: "led" only if the fact says led. Keep numbers exactly as recorded. Don't turn "contributed to" into "owned". Follow `application.writing_style`.
8. **Output:**
   - Write to `<data>/materials/<company>-<role>/resume.<ext>`. Use the docx skill if available and the format is docx; otherwise write markdown.
   - Never overwrite the master resume.
9. **Run `jsa draft-check <file> --job-file <job.json> --kind resume`** (leave out `--kind resume` for cover letters, and use `--kind answer` for form answers). Fix every flagged item, or explain it to the user, before presenting the draft. Then run `jsa keywords --job-file <job.json> --draft <file>`: `add_to_draft` lists backed terms the draft leaves out, `unbacked_in_draft` lists gap terms it uses.
10. **PDFs:** run the engine's `tools/make_pdfs.py` (the SKILL.md gives the engine path) on the folder that holds one `<Company> - <Role>` subfolder per application: `python3 <engine>/tools/make_pdfs.py <folder> --name "<name>" --template <application.resume.template or classic> --max-pages <application.resume.max_pages or 1>`. It warns when a resume runs over the page limit.
11. **Present the result:** a short list of what changed and why, the gaps you could not address, and the file path.

## Cover letter
- Write one when `application.cover_letter.when` says to: `always`, `strong_matches` for strong verdicts, or `when_required` if the posting asks.
- Default structure, within `length_words`:
  1. why this role and company (specific to them, from your research)
  2. two pieces of evidence from verified facts, headline facts first
  3. a brief close with availability, in `application.form_answers.start_date.letter_phrasing` word for word if set
- Follow `writing_style`. Never mention `private_topics`. No generic praise of the company.
- Same output location and the same `draft-check` step as the resume. Its `warnings` say when the letter uses no headline fact.

## Application question answers
- Use `application.standard_answers` for the common questions.
- For essay questions, draft answers from verified facts and mark them **DRAFT, needs the user's review**.
- Never answer a question with a claim that isn't supported by the profile. Flag it instead.
