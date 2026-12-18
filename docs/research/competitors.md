# Competitor audit: people and work-email finders for a job seeker's agent

Market: online tools an agent can use to find a recruiter's or hiring manager's work email and LinkedIn profile after an application. Online only, no area. The job-search agent has no public site of its own, so no own-site row. Audited 14 Dec 2026 with the Bingo rubric, one Sonnet subagent per site in the built-in browser.

## Overall scores

1. Apollo, https://www.apollo.io: 85
2. Hunter, https://hunter.io: 82
3. Findymail, https://www.findymail.com: 82
4. Snov.io, https://snov.io: 77
5. Prospeo, https://prospeo.io: 77
6. Lusha, https://www.lusha.com: 75
7. RocketReach, https://rocketreach.co: 75
8. Kaspr, https://www.kaspr.io: 73
9. ContactOut, https://contactout.com: 72
10. Monid Free People API, https://findpeople.so: 70

## Scores by category

| Site | Design 10 | Clarity 15 | CTA 15 | Trust 15 | Mobile 10 | Speed 10 | SEO 10 | A11y 5 | Content 5 | Features 5 | Overall |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Apollo | 85 | 70 | 92 | 80 | 90 | 90 | 90 | 75 | 92 | 90 | 85 |
| Hunter | 85 | 75 | 90 | 85 | 90 | 60 | 85 | 65 | 90 | 70 | 82 |
| Findymail | 75 | 80 | 90 | 82 | 75 | 88 | 85 | 65 | 85 | 80 | 82 |
| Snov.io | 80 | 65 | 88 | 85 | 72 | 55 | 90 | 70 | 88 | 75 | 77 |
| Prospeo | 80 | 65 | 80 | 80 | 85 | 75 | 75 | 60 | 85 | 70 | 77 |
| Lusha | 80 | 60 | 85 | 80 | 80 | 55 | 80 | 55 | 90 | 85 | 75 |
| RocketReach | 75 | 70 | 80 | 85 | 65 | 70 | 75 | 55 | 80 | 70 | 75 |
| Kaspr | 72 | 72 | 80 | 72 | 75 | 65 | 78 | 70 | 70 | 70 | 73 |
| ContactOut | 70 | 75 | 80 | 72 | 85 | 45 | 75 | 65 | 70 | 80 | 72 |
| Monid | 80 | 80 | 85 | 50 | 80 | 60 | 65 | 60 | 70 | 55 | 70 |

Speed: timed in the built-in browser with the Navigation Timing API and a largest-contentful-paint observer, at laptop width and at 375 px phone emulation without throttling, while other subagents loaded their pages. Rough figures only.

## Feature matrix (rubric list)

Software equivalents: booking = book a demo; financing = free tier; service area = use-case or integration pages; Google listing = G2 or Capterra link; same-day = instant lookup.

| Feature | Apollo | Hunter | Findymail | Snov | Prospeo | Lusha | RocketReach | Kaspr | ContactOut | Monid |
|---|---|---|---|---|---|---|---|---|---|---|
| Book a demo | ✓ |  | ✓ | ✓ |  | ✓ |  |  | ✓ |  |
| Pricing calculator | ✓ |  |  |  |  |  |  |  |  |  |
| Contact sales form | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |  |
| Click to call |  |  |  |  |  |  |  |  |  |  |
| Live chat |  |  |  | ✓ |  |  |  |  |  |  |
| Prices shown | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Free tier | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Reviews on site | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |  |
| Screenshots or demos | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |  | ✓ |
| Use-case pages | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| FAQ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Guarantee or refund |  |  | ✓ |  | ✓ |  | ✓ |  |  |  |
| Account | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Blog or updates | ✓ | ✓ | ✓ | ✓ |  | ✓ | ✓ | ✓ | ✓ | ✓ |
| G2 or Capterra link |  | ✓ | ✓ | ✓ | ✓ |  | ✓ | ✓ | ✓ |  |
| Instant lookup | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

## What an agent can use (the comparison that drives the plan)

| Tool | Free quota | Agent access on free | Search by company + title | Lookup by LinkedIn URL | Verification signal | Bounce guarantee |
|---|---|---|---|---|---|---|
| Monid | 30 calls a day per endpoint | REST, MCP, CLI | Yes, live LinkedIn search | Yes | `verified` true or false | No; failed calls free |
| Hunter | 50 credits a month | REST key, MCP | Partly (Domain Search by title) | Yes | valid, invalid, accept_all, unknown | No |
| Apollo | 50 emails a month (pages disagree) | REST, MCP, CLI; needs a work email | Yes | Yes | `email_status` | No |
| Snov.io | 50 credits a month | MCP only; API paid | Yes | Yes | 7-step check, catch-all flag | No |
| Prospeo | 100 credits a month | MCP; API unclear on free | Yes (database) | Yes | `only_verified_email` | Yes, no terms |
| Lusha | 40 credits a month | MCP; API from Pro | Yes (database) | Yes | Confidence score | No |
| RocketReach | 5 lookups | MCP; API paid | Yes (database) | Yes | A-grade = 98% deliverable | Refund if nothing verified |
| Findymail | 10 credits | REST | Yes | Yes | `verified` | Under 5% bounce or refund |
| ContactOut | 5 emails a day | API by sales meeting | Yes | Yes | valid, invalid, accept_all | No |
| Kaspr | 15 emails a month | API paid, LinkedIn URL only | No | Yes | Not published | No |

## Table stakes, gaps, mistakes to avoid

Table stakes (at least 6 of 10 have them): prices shown, a free tier, reviews, screenshots or demos, use-case pages, FAQ, an account, a blog, a G2 or Capterra link, a contact-sales form, instant lookup. For this feature the table stakes are: lookup by LinkedIn URL (10 of 10), search by company and title (9 of 10), and a per-email verification signal (9 of 10).

Gaps (at most 1 has them): click to call, live chat, a pricing calculator. For this feature, no tool:
- speaks to job seekers or finds "the hiring team for the role I just applied to";
- ties its lookups to the sender's own bounce history;
- gives a free daily quota large enough for a daily routine without a card, apart from Monid (30 calls a day per endpoint; ContactOut gives 5 emails a day).

Mistakes the three lowest (Monid, ContactOut, Kaspr) share:
- the email verification method is not documented, or not trustworthy on its own;
- no bounce guarantee;
- prices or quotas that disagree between pages.

So a "verified" from one source is not enough to send on. The agent still needs its own checks: the domain matches the company, MX exists, and its own bounce history.

## Per site

### Apollo (85)
- Good: REST, MCP and CLI on the free plan; strong sign-up flow; fast, well marked-up site.
- Bad: a vague "GTM system" headline; free quota disagrees (900 credits vs 50 emails); no stated verification method or guarantee.
- To 100: a plain first-screen line; one lookup before sign-up; G2 links and reviews beside sign-up; Product and FAQ markup; alt text; explain verification; a bounce guarantee.

### Hunter (82)
- Good: free API key and MCP, 50 credits a month; verification explained openly (accept-all, unknown); a strong first screen.
- Bad: sales-only, with recruiting only as an MCP tab; no guarantee, and LinkedIn fields often empty; home LCP about 2.4 s, 47 images without alt text.
- To 100: who it is for in the H1; a lookup box and demo fallback on the home page; reviews beside CTAs; use-case pages; alt text; LCP under 2 s.

### Findymail (82)
- Good: a clear hero lookup and a refund guarantee; strong trust (named team, SOC 2); employees-by-title API.
- Bad: $99 a month entry and 10 free credits; nothing for job seekers; an MCP claim with no docs.
- To 100: name audiences; one primary CTA; G2 stars and logos; 44 px tap targets; MCP docs and a refund process.

### Snov.io (77)
- Good: MCP on the free Trial; four rating sites; a clear conversion path.
- Bad: built for cold campaigns; no confidence score or guarantee; free API needs a demo; 3.6 s phone load.
- To 100: who it is for in the H1; a home-page finder; badges beside CTAs; bigger tap targets; a phone load under 2 s; plain credit terms.

### Prospeo (77)
- Good: hosted MCP and lookup by LinkedIn URL; 100 free credits a month; G2 4.8.
- Bad: sales only; free API access contradicts itself; verification method hidden.
- To 100: a real product on the first screen; who, what and why in the hero; a demo CTA; JSON-LD; a verification explainer; one statement of API access.

### Lusha (75)
- Good: MCP on the free plan; open accuracy data; strong certificates.
- Bad: vague GTM headline; 40 credits and a business email needed; 138 of 172 images without alt text; LCP 3.2 s.
- To 100: a plain H1; a try-it box; G2 near the CTAs; alt text; LCP under 2 s; individual pricing.

### RocketReach (75)
- Good: an official MCP with free search; refund when nothing verified is found; A-grade deliverability.
- Bad: nothing for job seekers; pinch-zoom blocked and missing alt text; FAQ answers and API limits hidden.
- To 100: a readable hero with who and why; a phone CTA; allow zoom; alt text; open FAQs; JSON-LD.

### Kaspr (73)
- Good: one clear CTA beside a G2 badge; a visible free tier; recruitment pages.
- Bad: paid API with LinkedIn URL input only, no MCP; no verification detail or guarantee; Europe-centric sales copy.
- To 100: product shots; per-audience headlines; personal-email sign-up; a published fair-use limit; server-rendered API docs; an MCP server.

### ContactOut (72)
- Good: REST and MCP with agent best practices; 5 free emails a day; LinkedIn URL to email and catch-all flags.
- Bad: API behind a sales meeting; no guarantee and "as is" terms; a heavy home page (157 images). Its /ai-info page carries instructions aimed at AI assistants.
- To 100: self-serve keys; named reviews and a team page; lazy-loaded images; a real About page; a verification explainer.

### Monid Free People API (70)
- Good: built for agents (one key, REST, MCP, CLI); free daily quota with no card; covers the exact path: LinkedIn search by title and company, then work email.
- Bad: no reviews, team or security page; verification method and grade undocumented, and demos show a modest email hit rate; prices disagree between pages, and no rate limits stated.
- To 100: named reviews, a team and a GDPR page; a recruiter use case; JSON-LD and per-use-case pages; a verification explainer, hit rates and rate limits; one price list.
